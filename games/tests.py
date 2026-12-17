from io import BytesIO
import random
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import Avatar, PlayerProfile
from wallet.models import WalletTransaction
from wallet.services import get_or_create_wallet

from .celebration import CHARACTER_VICTORIES, DEFEATED_MESSAGE, DRAW_MESSAGE
from .engines.tictactoe import InvalidMove, choose_move, new_game, play_move
from .models import (
    MatchRecord,
    PublicGame,
    Tournament,
    TournamentEntry,
    TournamentMatch,
)
from .snapshots import render_match_snapshot
from .tournament_services import record_tournament_game, start_tournament_bracket
from .engines.rock_paper_scissors import (
    CHOICES,
    InvalidChoice,
    lock_choice,
    new_match,
    next_round,
    resolve_round,
)
from .engines.math_battle import (
    InvalidMathState,
    lock_answer,
    new_match as new_math_match,
    next_question as next_math_question,
    resolve_if_ready,
)
from .views import (
    COUNTDOWN_KEY,
    COUNTDOWN_SECONDS,
    GAME_TYPE_KEY,
    GAME_KEY,
    GAME_STARTED_KEY,
    MATCH_ID_KEY,
    MODE_KEY,
    SCORES_KEY,
    SETUP_KEY,
    RPS_GAME_KEY,
    RPS_MATCH_ID_KEY,
    RPS_SETTLED_KEY,
    MATH_GAME_KEY,
    MATH_MATCH_ID_KEY,
    MATH_SETTLED_KEY,
    TOURNAMENT_MATCH_KEY,
    TOURNAMENT_EVENT_KEY,
    _record_completed_match,
    _record_math_match,
    _record_rps_match,
)


class MatchSnapshotRenderingTests(TestCase):
    def test_completed_games_render_png_snapshots(self):
        tic_tac_toe = new_game()
        for cell in (0, 3, 1, 4, 2):
            tic_tac_toe = play_move(tic_tac_toe, cell)

        snapshots = (
            (MatchRecord.Game.TIC_TAC_TOE, tic_tac_toe),
            (
                MatchRecord.Game.ROCK_PAPER_SCISSORS,
                {
                    'winner': 'X',
                    'is_draw': False,
                    'scores': {'X': 2, 'O': 0},
                    'rounds': [{'choices': {'X': 'rock', 'O': 'scissors'}}],
                },
            ),
            (
                MatchRecord.Game.MATH_BATTLE,
                {
                    'winner': 'X',
                    'is_draw': False,
                    'scores': {'X': 10, 'O': 3},
                    'rounds': [{
                        'question': {
                            'prompt': 'What comes next: 1, 5, 9, 13, ...?',
                        },
                        'correct_answer': '17',
                    }],
                },
            ),
        )

        for game_slug, game in snapshots:
            with self.subTest(game=game_slug):
                snapshot_bytes = render_match_snapshot(
                    game_slug,
                    game,
                    'Diwan',
                    'AI',
                )
                with Image.open(BytesIO(snapshot_bytes)) as snapshot:
                    self.assertEqual(snapshot.format, 'PNG')
                    self.assertEqual(snapshot.size, (1200, 900))
                    if game_slug == MatchRecord.Game.TIC_TAC_TOE:
                        without_names = render_match_snapshot(
                            game_slug,
                            game,
                            'Player X',
                            'Player O',
                        )
                        self.assertNotEqual(snapshot_bytes, without_names)
                    if game_slug == MatchRecord.Game.MATH_BATTLE:
                        score_area = snapshot.convert('RGB').crop((200, 560, 1000, 620))
                        cyan_pixels = sum(
                            red < 150 and green > 180 and blue > 180
                            for red, green, blue in score_area.getdata()
                        )
                        self.assertGreater(cyan_pixels, 0)


class MatchSnapshotPersistenceTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username='snapshot-player',
            password='test-password-91',
        )

    def test_rps_completion_saves_final_round_image(self):
        setup = {
            'mode': 'pvp',
            'difficulty': None,
            'player1': {
                'name': 'Player One',
                'character_id': 'lakhey',
                'is_ai': False,
                'account_id': self.user.pk,
            },
            'player2': {
                'name': 'Player Two',
                'character_id': 'yeti',
                'is_ai': False,
                'account_id': None,
            },
        }
        game = {
            'winner': 'X',
            'is_draw': False,
            'scores': {'X': 2, 'O': 1},
            'rounds': [{'choices': {'X': 'paper', 'O': 'rock'}}],
        }
        request = SimpleNamespace(
            user=self.user,
            session={RPS_MATCH_ID_KEY: str(uuid.uuid4())},
        )

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                record = _record_rps_match(request, setup, game)[0]
                with Image.open(record.snapshot_image.path) as snapshot:
                    self.assertEqual(snapshot.format, 'PNG')
                    self.assertEqual(snapshot.size, (1200, 900))


    def test_math_completion_saves_final_question_image(self):
        setup = {
            'mode': 'pvai',
            'difficulty': 'easy',
            'player1': {
                'name': 'Player One',
                'character_id': 'lakhey',
                'is_ai': False,
                'account_id': self.user.pk,
            },
            'player2': {
                'name': 'AI',
                'character_id': 'yeti',
                'is_ai': True,
                'account_id': None,
            },
        }
        game = {
            'winner': 'X',
            'is_draw': False,
            'scores': {'X': 10, 'O': 3},
            'rounds': [{
                'question': {'prompt': '12 + 9 = ?'},
                'correct_answer': '21',
            }],
        }
        request = SimpleNamespace(
            user=self.user,
            session={MATH_MATCH_ID_KEY: str(uuid.uuid4())},
        )

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                record = _record_math_match(request, setup, game)[0]
                with Image.open(record.snapshot_image.path) as snapshot:
                    self.assertEqual(snapshot.format, 'PNG')
                    self.assertEqual(snapshot.size, (1200, 900))


class TournamentPageTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username='tournament-player',
            password='test-password-91',
        )
        self.client.force_login(self.user)

    def _enable_bracket(self, tournament):
        tournament.status = Tournament.Status.LIVE
        tournament.play_format = Tournament.PlayFormat.BRACKET
        tournament.save(update_fields=('status', 'play_format'))

    def test_seeded_database_tournaments_are_rendered(self):
        response = self.client.get(reverse('games:tournaments'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['tournaments']), 4)
        statuses = {
            tournament.slug: tournament.status
            for tournament in response.context['tournaments']
        }
        self.assertEqual(
            statuses,
            {
                'tic-tac-toe-crown-clash': Tournament.Status.LIVE,
                'math-battle-blitz': Tournament.Status.UPCOMING,
                'rock-paper-scissors-rumble': Tournament.Status.UPCOMING,
                'sudoku-speedrun-open': Tournament.Status.UPCOMING,
            },
        )
        tic_tac_toe_tournament = next(
            tournament
            for tournament in response.context['tournaments']
            if tournament.slug == 'tic-tac-toe-crown-clash'
        )
        self.assertEqual(tic_tac_toe_tournament.status, Tournament.Status.LIVE)
        self.assertEqual(
            tic_tac_toe_tournament.play_format,
            Tournament.PlayFormat.SOLO_AI,
        )
        self.assertContains(response, 'Tic-Tac-Toe Crown Clash')
        self.assertContains(response, 'Math Battle Blitz')
        self.assertContains(response, 'Rock Paper Scissors Rumble')
        self.assertContains(response, 'Live now')
        self.assertContains(response, 'Solo vs AI · Wins, draws and losses')
        self.assertContains(response, 'Prize pool')

    def test_player_can_register_and_see_entry_status(self):
        tournament = Tournament.objects.get(slug='tic-tac-toe-crown-clash')

        response = self.client.post(
            reverse('games:tournament_register', args=(tournament.slug,)),
        )

        self.assertRedirects(response, reverse('games:tournaments'))
        self.assertEqual(
            TournamentEntry.objects.filter(
                tournament=tournament,
                user=self.user,
            ).count(),
            1,
        )
        response = self.client.get(reverse('games:tournaments'))
        self.assertContains(response, 'Play event match')
        self.assertContains(response, 'Entrants')
        self.assertNotContains(
            response,
            reverse('games:tournament_register', args=(tournament.slug,)),
        )

    def test_upcoming_event_does_not_offer_play_to_existing_entrant(self):
        tournament = Tournament.objects.get(slug='sudoku-speedrun-open')
        TournamentEntry.objects.create(
            tournament=tournament,
            user=self.user,
            seed=1,
        )

        response = self.client.get(reverse('games:tournaments'))

        self.assertContains(response, 'You’re registered. This event has not started yet.')
        self.assertNotContains(
            response,
            f"{reverse('games:sudoku_start')}?tournament={tournament.pk}",
        )

    def test_tic_tac_toe_mode_offers_registered_event_play(self):
        tournament = Tournament.objects.get(slug='tic-tac-toe-crown-clash')
        mode_url = reverse('games:mode_selection')
        registration_url = reverse(
            'games:tournament_register',
            args=(tournament.slug,),
        )

        response = self.client.get(mode_url, {'new': '1'})

        self.assertContains(response, tournament.name)
        self.assertContains(response, 'Register for event')
        self.assertNotContains(response, 'PLAY EVENT MATCH')

        response = self.client.post(registration_url, {'from_game': '1'})

        self.assertRedirects(response, mode_url)
        response = self.client.get(mode_url)
        self.assertContains(response, 'Play event match')
        self.assertContains(
            response,
            reverse(
                'games:tournament_event_play',
                kwargs={'slug': tournament.slug},
            ),
        )

    def test_tic_tac_toe_event_play_records_ai_results(self):
        tournament = Tournament.objects.get(slug='tic-tac-toe-crown-clash')
        TournamentEntry.objects.create(
            tournament=tournament,
            user=self.user,
            seed=1,
        )

        response = self.client.get(
            reverse(
                'games:tournament_event_play',
                kwargs={'slug': tournament.slug},
            )
        )

        self.assertRedirects(response, reverse('games:difficulty_selection'))
        self.assertEqual(
            self.client.session[TOURNAMENT_EVENT_KEY],
            tournament.pk,
        )
        response = self.client.post(
            reverse('games:difficulty_selection'),
            {'difficulty': 'easy'},
        )
        self.assertRedirects(response, reverse('games:versus'))
        setup = self.client.session[SETUP_KEY]
        self.assertEqual(setup['mode'], 'pvai')
        self.assertEqual(setup['tournament_event_id'], tournament.pk)

        game = new_game()
        for cell in (0, 3, 1, 4, 2):
            game = play_move(game, cell)
        request = SimpleNamespace(
            user=self.user,
            session={TOURNAMENT_EVENT_KEY: tournament.pk},
        )
        with patch('games.views._save_match_snapshot'):
            _record_completed_match(
                request,
                {
                    'player1': {'character_id': 'garuda'},
                    'player2': {
                        'name': 'AI',
                        'character_id': 'lakhey',
                    },
                },
                game,
            )

        record = MatchRecord.objects.get(user=self.user, tournament=tournament)
        self.assertEqual(record.result, MatchRecord.Result.WIN)
        standings = self.client.get(reverse('games:tournaments'))
        self.assertContains(standings, '1 wins · 0 draws · 0 losses')

    def test_best_of_three_winner_advances_and_completes_final(self):
        tournament = Tournament.objects.get(slug='tic-tac-toe-crown-clash')
        self._enable_bracket(tournament)
        opponent = get_user_model().objects.create_user(
            username='tournament-opponent',
            password='test-password-91',
        )
        entry_a = TournamentEntry.objects.create(
            tournament=tournament,
            user=self.user,
            seed=1,
        )
        TournamentEntry.objects.create(
            tournament=tournament,
            user=opponent,
            seed=2,
        )
        start_tournament_bracket(tournament.pk)
        tournament_match = TournamentMatch.objects.get(
            tournament=tournament,
            round_number=1,
        )

        record_tournament_game(
            tournament_match.pk,
            self.user.pk,
            MatchRecord.Game.TIC_TAC_TOE,
            MatchRecord.Result.WIN,
        )
        tournament_match.refresh_from_db()
        self.assertEqual((tournament_match.score_a, tournament_match.score_b), (1, 0))
        self.assertEqual(tournament_match.status, TournamentMatch.Status.READY)

        record_tournament_game(
            tournament_match.pk,
            self.user.pk,
            MatchRecord.Game.TIC_TAC_TOE,
            MatchRecord.Result.WIN,
        )
        tournament_match.refresh_from_db()
        tournament.refresh_from_db()
        self.assertEqual(tournament_match.status, TournamentMatch.Status.COMPLETED)
        self.assertEqual(tournament_match.winner_id, entry_a.pk)
        self.assertEqual(tournament.champion_id, entry_a.pk)
        self.assertEqual(tournament.status, Tournament.Status.COMPLETED)

    def test_registered_player_can_launch_their_assigned_match(self):
        tournament = Tournament.objects.get(slug='tic-tac-toe-crown-clash')
        self._enable_bracket(tournament)
        opponent = get_user_model().objects.create_user(
            username='tournament-opponent',
            password='test-password-91',
        )
        TournamentEntry.objects.create(
            tournament=tournament,
            user=self.user,
            seed=1,
        )
        TournamentEntry.objects.create(
            tournament=tournament,
            user=opponent,
            seed=2,
        )
        start_tournament_bracket(tournament.pk)
        tournament_match = TournamentMatch.objects.get(tournament=tournament)
        bracket_page = self.client.get(reverse('games:tournaments'))
        self.assertContains(bracket_page, 'Play event match')
        self.assertContains(
            bracket_page,
            reverse(
                'games:tournament_match_play',
                kwargs={
                    'tournament_slug': tournament.slug,
                    'match_id': tournament_match.pk,
                },
            ),
        )

        response = self.client.get(
            reverse(
                'games:tournament_match_play',
                kwargs={
                    'tournament_slug': tournament.slug,
                    'match_id': tournament_match.pk,
                },
            )
        )

        self.assertRedirects(response, reverse('games:versus'))
        setup = self.client.session['playroom.tictactoe.setup']
        self.assertEqual(
            setup['player2']['account_id'],
            opponent.pk,
        )
        self.assertEqual(
            self.client.session['playroom.tournament.match_id'],
            tournament_match.pk,
        )
        versus = self.client.get(reverse('games:versus'))
        self.assertContains(versus, 'tournament-opponent')
        self.assertNotContains(versus, 'Change opponent character')

    def test_navbar_game_modes_offer_matching_registered_event_fixtures(self):
        events = (
            ('tic-tac-toe-crown-clash', 'tic-tac-toe', 'mode_selection'),
            ('rock-paper-scissors-rumble', 'rock-paper-scissors', 'rps_mode_selection'),
            ('math-battle-blitz', 'math-battle', 'math_mode_selection'),
        )
        for event_slug, game_slug, route_name in events:
            with self.subTest(game=game_slug):
                tournament = Tournament.objects.get(slug=event_slug)
                self._enable_bracket(tournament)
                opponent = get_user_model().objects.create_user(
                    username=f'opponent-{game_slug[:8]}',
                    password='test-password-91',
                )
                TournamentEntry.objects.create(
                    tournament=tournament,
                    user=self.user,
                    seed=1,
                )
                TournamentEntry.objects.create(
                    tournament=tournament,
                    user=opponent,
                    seed=2,
                )
                start_tournament_bracket(tournament.pk)

                response = self.client.get(
                    reverse(f'games:{route_name}'),
                    {'new': '1'},
                )

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'LIVE TOURNAMENTS')
                self.assertContains(response, tournament.name)
                self.assertContains(response, 'PLAY EVENT MATCH')

    def test_math_and_rps_results_from_navbar_event_fixtures_update_bracket(self):
        cases = (
            (
                'math-battle-blitz',
                MatchRecord.Game.MATH_BATTLE,
                MATH_MATCH_ID_KEY,
                _record_math_match,
                {
                    'is_draw': False,
                    'winner': 'X',
                    'scores': {'X': 10, 'O': 8},
                },
            ),
            (
                'rock-paper-scissors-rumble',
                MatchRecord.Game.ROCK_PAPER_SCISSORS,
                RPS_MATCH_ID_KEY,
                _record_rps_match,
                {
                    'is_draw': False,
                    'winner': 'X',
                    'scores': {'X': 2, 'O': 0},
                    'rounds': [],
                },
            ),
        )
        for index, (event_slug, game_slug, match_key, record_func, game) in enumerate(cases):
            with self.subTest(game=game_slug):
                tournament = Tournament.objects.get(slug=event_slug)
                self._enable_bracket(tournament)
                opponent = get_user_model().objects.create_user(
                    username=f'game-opponent-{index}',
                    password='test-password-91',
                )
                TournamentEntry.objects.create(
                    tournament=tournament,
                    user=self.user,
                    seed=1,
                )
                TournamentEntry.objects.create(
                    tournament=tournament,
                    user=opponent,
                    seed=2,
                )
                start_tournament_bracket(tournament.pk)
                tournament_match = TournamentMatch.objects.get(
                    tournament=tournament,
                )
                session = self.client.session
                session[TOURNAMENT_MATCH_KEY] = tournament_match.pk
                session[match_key] = str(uuid.uuid4())
                session.save()
                request = SimpleNamespace(user=self.user, session=session)
                setup = {
                    'mode': 'pvp',
                    'difficulty': 'easy' if game_slug == MatchRecord.Game.MATH_BATTLE else None,
                    'player1': {
                        'name': self.user.username,
                        'character_id': 'lakhey',
                        'confirmed': True,
                        'is_ai': False,
                        'account_id': self.user.pk,
                    },
                    'player2': {
                        'name': opponent.username,
                        'character_id': 'yeti',
                        'confirmed': True,
                        'is_ai': False,
                        'account_id': opponent.pk,
                    },
                }

                with patch('games.views._save_match_snapshot'):
                    records = record_func(request, setup, game)

                tournament_match.refresh_from_db()
                self.assertEqual(tournament_match.score_a, 1)
                self.assertEqual(records[0].tournament_match_id, tournament_match.pk)

    def test_completed_tournament_games_advance_best_of_three_bracket(self):
        tournament = Tournament.objects.get(slug='tic-tac-toe-crown-clash')
        self._enable_bracket(tournament)
        opponent = get_user_model().objects.create_user(
            username='tournament-opponent',
            password='test-password-91',
        )
        entry = TournamentEntry.objects.create(
            tournament=tournament,
            user=self.user,
            seed=1,
        )
        TournamentEntry.objects.create(
            tournament=tournament,
            user=opponent,
            seed=2,
        )
        start_tournament_bracket(tournament.pk)
        tournament_match = TournamentMatch.objects.get(tournament=tournament)
        self.client.get(
            reverse(
                'games:tournament_match_play',
                kwargs={
                    'tournament_slug': tournament.slug,
                    'match_id': tournament_match.pk,
                },
            )
        )
        with patch('games.views._save_match_snapshot'):
            for game_number in range(2):
                self.client.get(reverse('games:versus'))
                countdown_started_at = self.client.session[COUNTDOWN_KEY]
                with patch(
                    'games.views.time.time',
                    return_value=countdown_started_at + COUNTDOWN_SECONDS,
                ):
                    self.client.post(reverse('games:start_game'))
                for cell in (0, 3, 1, 4, 2):
                    response = self.client.post(
                        reverse('games:make_move'),
                        {'cell': cell},
                    )
                self.assertRedirects(response, reverse('games:result'))
                if game_number == 0:
                    tournament_match.refresh_from_db()
                    self.assertEqual(tournament_match.score_a, 1)
                    self.client.post(reverse('games:play_again'))

        tournament_match.refresh_from_db()
        tournament.refresh_from_db()
        self.assertEqual(tournament_match.score_a, 2)
        self.assertEqual(tournament_match.status, TournamentMatch.Status.COMPLETED)
        self.assertEqual(tournament.champion_id, entry.pk)
        self.assertEqual(tournament.status, Tournament.Status.COMPLETED)
        self.assertEqual(
            MatchRecord.objects.filter(tournament_match=tournament_match).count(),
            2,
        )
        response = self.client.get(reverse('games:result'))
        self.assertContains(response, 'RETURN TO TOURNAMENT')
        self.assertNotContains(response, 'tournament-result-series')
        bracket_page = self.client.get(reverse('games:tournaments'))
        self.assertContains(bracket_page, 'Champion · tournament-player')


class PublicGameCatalogTests(TestCase):
    def test_active_catalog_contains_the_seven_games(self):
        self.assertEqual(
            list(PublicGame.objects.values_list('slug', flat=True)),
            [
                'tic-tac-toe',
                'rock-paper-scissors',
                'math-battle',
                'sudoku',
                'bagh-chal',
                'dandibiyo',
                'bhurunge',
            ],
        )

    def test_public_games_page_uses_active_database_catalog(self):
        game = PublicGame.objects.get(slug='tic-tac-toe')
        game.name = 'Database-managed game'
        game.description = 'Description loaded from the game catalog.'
        game.save()

        response = self.client.get(reverse('games:public_games'))

        self.assertContains(response, 'Database-managed game')
        self.assertContains(response, 'Description loaded from the game catalog.')
        self.assertContains(
            response,
            f'href="{reverse("accounts:login")}?next='
            f'{reverse("games:mode_selection")}%3Fnew%3D1"',
        )

        PublicGame.objects.filter(slug='tic-tac-toe').update(is_active=False)
        response = self.client.get(reverse('games:public_games'))
        self.assertNotContains(response, 'Database-managed game')


class TicTacToeEngineTests(TestCase):
    def test_new_game_starts_with_empty_board_and_x_turn(self):
        state = new_game()

        self.assertEqual(state['board'], [None] * 9)
        self.assertEqual(state['current_player'], 'X')
        self.assertIsNone(state['winner'])
        self.assertFalse(state['is_draw'])

    def test_valid_move_places_mark_and_switches_turn(self):
        state = play_move(new_game(), 0)

        self.assertEqual(state['board'][0], 'X')
        self.assertEqual(state['current_player'], 'O')

    def test_horizontal_win(self):
        state = self.play_sequence((0, 3, 1, 4, 2))

        self.assertEqual(state['winner'], 'X')
        self.assertEqual(state['winning_line'], [0, 1, 2])

    def test_vertical_win(self):
        state = self.play_sequence((0, 1, 3, 2, 6))

        self.assertEqual(state['winner'], 'X')
        self.assertEqual(state['winning_line'], [0, 3, 6])

    def test_diagonal_win(self):
        state = self.play_sequence((0, 1, 4, 2, 8))

        self.assertEqual(state['winner'], 'X')
        self.assertEqual(state['winning_line'], [0, 4, 8])

    def test_draw(self):
        state = self.play_sequence((0, 1, 2, 4, 3, 5, 7, 6, 8))

        self.assertTrue(state['is_draw'])
        self.assertIsNone(state['winner'])

    def test_occupied_cell_is_rejected(self):
        state = play_move(new_game(), 0)

        with self.assertRaises(InvalidMove):
            play_move(state, 0)

    def test_move_after_game_completion_is_rejected(self):
        state = self.play_sequence((0, 3, 1, 4, 2))

        with self.assertRaises(InvalidMove):
            play_move(state, 8)

    def test_invalid_cell_is_rejected(self):
        with self.assertRaises(InvalidMove):
            play_move(new_game(), 9)

    @staticmethod
    def play_sequence(moves):
        state = new_game()
        for cell in moves:
            state = play_move(state, cell)
        return state


class TicTacToeAITests(TestCase):
    def test_easy_ai_can_miss_an_immediate_block(self):
        state = {
            'board': ['X', 'X', None, 'O', None, None, None, None, None],
            'current_player': 'O',
            'winner': None,
            'is_draw': False,
        }

        move = choose_move(state, 'easy', rng=random.Random(0))

        self.assertNotEqual(move, 2)

    def test_medium_ai_blocks_an_immediate_player_win(self):
        state = {
            'board': ['X', 'X', None, 'O', None, None, None, None, None],
            'current_player': 'O',
            'winner': None,
            'is_draw': False,
        }

        self.assertEqual(choose_move(state, 'medium'), 2)

    def test_medium_ai_takes_an_immediate_win(self):
        state = {
            'board': ['O', 'O', None, 'X', None, 'X', None, None, None],
            'current_player': 'O',
            'winner': None,
            'is_draw': False,
        }

        self.assertEqual(choose_move(state, 'medium'), 2)

    def test_hard_ai_blocks_an_immediate_player_win(self):
        state = {
            'board': ['X', 'X', None, 'O', None, None, None, None, None],
            'current_player': 'O',
            'winner': None,
            'is_draw': False,
        }

        self.assertEqual(choose_move(state, 'hard'), 2)

    def test_hard_ai_never_loses_against_any_player_line(self):
        rng = random.Random(7)

        def explore_player_moves(state):
            if state['winner'] == 'X':
                self.fail('The optimal AI allowed a human win.')
            if state['winner'] == 'O' or state['is_draw']:
                return
            if state['current_player'] == 'X':
                for cell, mark in enumerate(state['board']):
                    if mark is None:
                        explore_player_moves(play_move(state, cell))
                return
            ai_cell = choose_move(state, 'hard', rng=rng)
            explore_player_moves(play_move(state, ai_cell))

        explore_player_moves(new_game())

    def test_invalid_ai_difficulty_is_rejected(self):
        state = {
            'board': [None] * 9,
            'current_player': 'O',
            'winner': None,
            'is_draw': False,
        }

        with self.assertRaises(InvalidMove):
            choose_move(state, 'impossible')


class TicTacToeFlowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username='arcade-player',
            password='test-password-91',
        )
        PlayerProfile.objects.create(
            user=self.user,
            selected_character='yeti',
        )
        self.client.force_login(self.user)

    def test_dashboard_to_result_journey_uses_saved_avatar_automatically(self):
        dashboard = self.client.get(reverse('accounts:dashboard'))
        self.assertContains(dashboard, reverse('games:library'))

        library = self.client.get(reverse('games:library'))
        self.assertContains(library, reverse('games:mode_selection'))
        self.assertContains(library, reverse('games:tournaments'))
        self.assertContains(library, 'Choose your next')
        self.assertContains(library, '<a class="game-library-card', count=7)
        self.assertContains(library, 'Bhurunge')

        mode_page = self.client.get(reverse('games:mode_selection'))
        self.assertContains(mode_page, 'PLAYER VS PLAYER')
        self.assertContains(mode_page, 'PLAYER VS AI')
        mode_response = self.client.post(
            reverse('games:mode_selection'),
            {'mode': 'pvp'},
        )
        self.assertRedirects(mode_response, reverse('games:versus'))

        session_setup = self.client.session[SETUP_KEY]
        self.assertEqual(session_setup['player1']['character_id'], 'yeti')
        self.assertTrue(session_setup['player1']['confirmed'])
        self.assertTrue(session_setup['player2']['confirmed'])
        self.assertTrue(session_setup['player2']['character_id'])
        opponent_character = Avatar.objects.get(
            pk=session_setup['player2']['character_id'],
        )

        versus = self.client.get(reverse('games:versus'))
        self.assertContains(versus, 'YETI')
        self.assertContains(versus, opponent_character.name.upper())
        self.assertContains(versus, 'Player 2')
        self.assertNotContains(versus, 'Change opponent character')
        self.assertNotContains(versus, 'Player 2 character choices')
        self.assertContains(versus, 'data-match-countdown')
        self.assertContains(versus, '5')

        early_move = self.client.post(reverse('games:make_move'), {'cell': 0})
        self.assertRedirects(early_move, reverse('games:versus'))
        self.assertNotIn(GAME_KEY, self.client.session)

        early_start = self.client.post(reverse('games:start_game'))
        self.assertRedirects(early_start, reverse('games:versus'))
        self.assertNotIn(GAME_KEY, self.client.session)

        start = self.start_after_countdown()
        self.assertRedirects(start, reverse('games:play'))
        gameplay = self.client.get(reverse('games:play'))
        self.assertContains(gameplay, 'arcade-player')
        self.assertContains(gameplay, 'Player 2')
        self.assertContains(gameplay, Avatar.objects.get(pk='yeti').image.url)
        self.assertContains(gameplay, opponent_character.image.url)

        for cell in (0, 3, 1, 4, 2):
            response = self.client.post(reverse('games:make_move'), {'cell': cell})

        self.assertRedirects(response, reverse('games:result'))
        result = self.client.get(reverse('games:result'))
        self.assertContains(result, 'विजय!')
        self.assertEqual(result.context['result_outcome'], 'win')
        self.assertContains(result, 'PLAYER VICTORIOUS')
        self.assertContains(result, 'YETI')
        self.assertContains(result, CHARACTER_VICTORIES['yeti']['quote'])
        self.assertContains(result, 'arcade-player')
        self.assertContains(result, opponent_character.name.upper())
        self.assertContains(result, DEFEATED_MESSAGE)
        self.assertEqual(self.client.session['playroom.tictactoe.scores']['X'], 1)

        record = MatchRecord.objects.get(user=self.user)
        self.assertEqual(record.result, MatchRecord.Result.WIN)
        self.assertEqual(record.player_character, 'yeti')
        self.assertEqual(record.opponent_character, opponent_character.slug)
        self.assertEqual(record.opponent_name, 'Player 2')
        wallet = get_or_create_wallet(self.user)
        self.assertEqual(wallet.balance, 0)
        self.assertFalse(
            WalletTransaction.objects.filter(match_record=record).exists()
        )

        self.client.post(reverse('games:make_move'), {'cell': 8})
        self.assertEqual(self.client.session['playroom.tictactoe.scores']['X'], 1)
        self.assertEqual(MatchRecord.objects.filter(user=self.user).count(), 1)

        restart = self.client.post(reverse('games:start_game'))
        self.assertRedirects(restart, reverse('games:result'))
        replay = self.client.post(reverse('games:play_again'))
        self.assertRedirects(replay, reverse('games:versus'))
        self.assertEqual(self.client.session[SCORES_KEY], {'X': 0, 'O': 0, 'draws': 0})
        self.client.get(reverse('games:versus'))
        new_round_response = self.start_after_countdown()
        self.assertRedirects(new_round_response, reverse('games:play'))
        new_round = self.client.get(reverse('games:play'))
        self.assertContains(new_round, 'Restart Match')
        self.assertEqual(self.client.session[GAME_KEY]['board'], [None] * 9)
        self.assertEqual(self.client.session['playroom.tictactoe.scores']['X'], 0)

    def test_all_five_winning_characters_receive_their_own_quote_and_image(self):
        for character_id, victory in CHARACTER_VICTORIES.items():
            with self.subTest(character=character_id):
                self.store_completed_match(
                    player1_character=character_id,
                    player2_character='yeti',
                    moves=(0, 3, 1, 4, 2),
                )
                response = self.client.get(reverse('games:result'))

                self.assertContains(response, victory['quote'])
                self.assertContains(response, victory['nepali_name'])
                self.assertContains(
                    response,
                    Avatar.objects.get(pk=character_id).image.url,
                )
                self.assertContains(response, 'arcade-player')

    def test_player_two_can_win_with_the_correct_character_and_defeated_player(self):
        self.store_completed_match(
            player1_character='yeti',
            player2_character='bir_biraha',
            moves=(0, 2, 1, 4, 3, 6),
        )

        response = self.client.get(reverse('games:result'))

        self.assertContains(response, 'पराजित!')
        self.assertContains(response, 'DEFEATED')
        self.assertContains(response, 'PLAYER 2 VICTORIOUS')
        self.assertEqual(response.context['result_outcome'], 'loss')
        self.assertContains(response, 'BIR / BIRAHA')
        self.assertContains(response, CHARACTER_VICTORIES['bir_biraha']['quote'])
        self.assertContains(response, 'Local Opponent · Player O')
        self.assertContains(response, 'YETI')
        self.assertContains(response, 'arcade-player · Player X')
        self.assertContains(response, DEFEATED_MESSAGE)

    def test_ai_victory_is_a_loss_from_the_player_perspective(self):
        self.store_completed_match(
            player1_character='yeti',
            player2_character='garuda',
            moves=(0, 1, 2, 4, 3, 7),
            mode='pvai',
        )

        response = self.client.get(reverse('games:result'))

        self.assertEqual(response.context['result_outcome'], 'loss')
        self.assertContains(response, 'DEFEATED')
        self.assertContains(response, 'AI VICTORIOUS')
        self.assertContains(response, 'PLAYER VS AI · EASY')

    def test_draw_has_two_equal_characters_and_no_winner_content(self):
        self.store_completed_match(
            player1_character='lakhey',
            player2_character='garuda',
            moves=(0, 1, 2, 4, 3, 5, 7, 6, 8),
        )

        response = self.client.get(reverse('games:result'))

        self.assertContains(response, 'बराबरी!')
        self.assertContains(response, 'DRAW · IT’S A TIE!')
        self.assertEqual(response.context['result_outcome'], 'draw')
        self.assertContains(response, DRAW_MESSAGE)
        self.assertContains(response, Avatar.objects.get(pk='lakhey').image.url)
        self.assertContains(response, Avatar.objects.get(pk='garuda').image.url)
        self.assertNotContains(response, 'विजय!')
        self.assertNotContains(response, DEFEATED_MESSAGE)
        for victory in CHARACTER_VICTORIES.values():
            self.assertNotContains(response, victory['quote'])
        self.assertEqual(response.content.count(b'class="draw-character"'), 2)

    def test_play_again_resets_result_but_keeps_both_players(self):
        self.store_completed_match(
            player1_character='garuda',
            player2_character='lakhey',
            moves=(0, 3, 1, 4, 2),
        )

        response = self.client.post(reverse('games:play_again'))

        self.assertRedirects(response, reverse('games:versus'))
        session = self.client.session
        self.assertNotIn(GAME_KEY, session)
        self.assertEqual(session[SCORES_KEY], {'X': 0, 'O': 0, 'draws': 0})
        self.assertEqual(session[SETUP_KEY]['player1']['character_id'], 'garuda')
        self.assertEqual(session[SETUP_KEY]['player2']['character_id'], 'lakhey')
        self.assertEqual(session[SETUP_KEY]['player2']['name'], 'Local Opponent')
        self.client.get(reverse('games:versus'))
        self.assertRedirects(self.start_after_countdown(), reverse('games:play'))
        self.assertEqual(self.client.session[GAME_KEY], new_game())

    def test_dashboard_action_does_not_restart_the_completed_game(self):
        self.store_completed_match(
            player1_character='garuda',
            player2_character='lakhey',
            moves=(0, 3, 1, 4, 2),
        )

        result_response = self.client.get(reverse('games:result'))
        self.assertContains(result_response, reverse('accounts:dashboard'))
        self.assertEqual(result_response.content.count(b'celebration-button'), 2)

        dashboard = self.client.get(reverse('accounts:dashboard'))

        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(self.client.session[GAME_KEY]['winner'], 'X')

    def test_history_displays_saved_final_board_image(self):
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.store_completed_match(
                    player1_character='garuda',
                    player2_character='lakhey',
                    moves=(0, 3, 1, 4, 2),
                )
                session = self.client.session
                created = _record_completed_match(
                    SimpleNamespace(user=self.user, session=session),
                    session[SETUP_KEY],
                    session[GAME_KEY],
                )
                self.assertTrue(created)

                record = MatchRecord.objects.get(user=self.user)
                with Image.open(record.snapshot_image.path) as snapshot:
                    self.assertEqual(snapshot.format, 'PNG')
                    self.assertEqual(snapshot.size, (1200, 900))
                    board = snapshot.convert('RGB').crop((340, 236, 860, 756))
                    gold_pixels = sum(
                        red > 200 and green > 120 and blue < 100
                        for red, green, blue in board.getdata()
                    )
                    self.assertGreater(gold_pixels, 100)

                history = self.client.get(reverse('accounts:history'))
                self.assertContains(history, 'View final board')
                self.assertContains(history, record.snapshot_image.url)
                self.assertContains(history, 'Final Tic-Tac-Toe board')
                self.assertNotContains(
                    history,
                    'A final-board image was not saved for this older match.',
                )

    def store_completed_match(
        self,
        player1_character,
        player2_character,
        moves,
        mode='pvp',
    ):
        is_ai = mode == 'pvai'
        state = new_game()
        for cell in moves:
            state = play_move(state, cell)
        session = self.client.session
        session[SETUP_KEY] = {
            'owner_id': self.user.pk,
            'game_slug': 'tic-tac-toe',
            'mode': mode,
            'difficulty': 'easy' if is_ai else None,
            'player1': {
                'name': 'arcade-player',
                'character_id': player1_character,
                'confirmed': True,
                'is_ai': False,
                'account_id': self.user.pk,
            },
            'player2': {
                'name': 'AI' if is_ai else 'Local Opponent',
                'character_id': player2_character,
                'confirmed': True,
                'is_ai': is_ai,
                'account_id': None,
            },
        }
        session[MODE_KEY] = mode
        session[GAME_TYPE_KEY] = 'tic-tac-toe'
        session[GAME_KEY] = state
        session[SCORES_KEY] = {'X': 1, 'O': 0, 'draws': 0}
        session[MATCH_ID_KEY] = str(uuid.uuid4())
        session[GAME_STARTED_KEY] = time.time()
        session.save()

    def test_legacy_character_endpoint_cannot_change_match_avatars(self):
        self.client.post(reverse('games:mode_selection'), {'mode': 'pvp'})
        original_setup = self.client.session[SETUP_KEY]
        response = self.client.post(
            reverse('games:character_selection'),
            {'player_slot': 'player2', 'character_id': 'not-a-character'},
        )

        self.assertRedirects(response, reverse('games:versus'))
        self.assertEqual(self.client.session[SETUP_KEY], original_setup)

    def test_pvp_uses_profile_avatar_and_assigns_guest_avatar_automatically(self):
        self.user.playroom_profile.selected_character = 'lakhey'
        self.user.playroom_profile.save()
        response = self.client.post(
            reverse('games:mode_selection'),
            {'mode': 'pvp'},
        )
        self.assertRedirects(response, reverse('games:versus'))

        setup = self.client.session[SETUP_KEY]
        self.assertTrue(setup['player1']['confirmed'])
        self.assertEqual(setup['player1']['character_id'], 'lakhey')
        self.assertTrue(setup['player2']['confirmed'])
        self.assertTrue(setup['player2']['character_id'])
        self.assertNotEqual(
            setup['player2']['character_id'],
            setup['player1']['character_id'],
        )
        self.assertIn(COUNTDOWN_KEY, self.client.session)

    def test_pvai_difficulty_selection_assigns_ai_character_and_starts_game(self):
        for difficulty in ('easy', 'medium', 'hard'):
            with self.subTest(difficulty=difficulty):
                mode_response = self.client.post(
                    reverse('games:mode_selection'),
                    {'mode': 'pvai'},
                )
                self.assertRedirects(
                    mode_response,
                    reverse('games:difficulty_selection'),
                )
                difficulty_page = self.client.get(
                    reverse('games:difficulty_selection')
                )
                for level in ('EASY', 'MEDIUM', 'HARD'):
                    self.assertContains(difficulty_page, level)
                choose_difficulty = self.client.post(
                    reverse('games:difficulty_selection'),
                    {'difficulty': difficulty},
                )
                self.assertRedirects(
                    choose_difficulty,
                    reverse('games:versus'),
                )

                selection_url = reverse('games:character_selection')
                setup = self.client.session[SETUP_KEY]
                self.assertTrue(setup['player1']['confirmed'])
                self.assertEqual(setup['player1']['character_id'], 'yeti')
                self.assertEqual(setup['player2']['name'], 'AI')
                self.assertNotEqual(
                    setup['player2']['character_id'],
                    setup['player1']['character_id'],
                )
                self.assertTrue(setup['player2']['confirmed'])
                self.assertEqual(setup['difficulty'], difficulty)

                invalid_ai_selection = self.client.post(
                    selection_url,
                    {'player_slot': 'player2', 'character_id': 'yeti'},
                )
                self.assertRedirects(
                    invalid_ai_selection,
                    reverse('games:versus'),
                )
                self.assertEqual(
                    self.client.session[SETUP_KEY]['player2']['character_id'],
                    setup['player2']['character_id'],
                )

                versus = self.client.get(reverse('games:versus'))
                self.assertContains(versus, f'AI · {difficulty.upper()}')
                self.assertContains(versus, 'YETI')
                self.assertNotContains(versus, 'Change opponent character')

                start = self.start_after_countdown()
                self.assertRedirects(start, reverse('games:play'))
                repeated_start = self.client.post(reverse('games:start_game'))
                self.assertRedirects(repeated_start, reverse('games:play'))
                self.assertEqual(self.client.session[GAME_KEY], new_game())
                response = self.client.post(
                    reverse('games:make_move'),
                    {'cell': 0},
                )
                self.assertRedirects(response, reverse('games:play'))
                game = self.client.session[GAME_KEY]
                self.assertEqual(game['board'][0], 'X')
                self.assertEqual(sum(mark is not None for mark in game['board']), 2)
                self.assertEqual(game['current_player'], 'X')
                self.assertEqual(self.client.session[SETUP_KEY]['difficulty'], difficulty)

        self.user.playroom_profile.refresh_from_db()
        self.assertEqual(self.user.playroom_profile.selected_character, 'yeti')

    def test_pvai_does_not_accept_a_move_for_the_ai(self):
        self.client.post(reverse('games:mode_selection'), {'mode': 'pvai'})
        self.client.post(
            reverse('games:difficulty_selection'),
            {'difficulty': 'medium'},
        )
        self.client.get(reverse('games:versus'))
        self.start_after_countdown()

        session = self.client.session
        game = session[GAME_KEY]
        game['current_player'] = 'O'
        session[GAME_KEY] = game
        session.save()

        response = self.client.post(
            reverse('games:make_move'),
            {'cell': 0},
        )

        self.assertRedirects(response, reverse('games:play'))
        self.assertEqual(self.client.session[GAME_KEY]['board'], [None] * 9)

    def test_mode_and_difficulty_inputs_are_validated(self):
        invalid_mode = self.client.post(
            reverse('games:mode_selection'),
            {'mode': 'spectator'},
        )
        self.assertEqual(invalid_mode.status_code, 400)

        self.client.post(reverse('games:mode_selection'), {'mode': 'pvai'})
        invalid_difficulty = self.client.post(
            reverse('games:difficulty_selection'),
            {'difficulty': 'impossible'},
        )
        self.assertEqual(invalid_difficulty.status_code, 400)

    def test_setup_belongs_to_the_authenticated_user(self):
        self.client.post(reverse('games:mode_selection'), {'mode': 'pvp'})
        session = self.client.session
        session[SETUP_KEY]['owner_id'] = self.user.pk + 1
        session.save()

        response = self.client.get(reverse('games:character_selection'))

        self.assertRedirects(response, reverse('games:mode_selection'))

    def test_move_requires_csrf_token(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        response = csrf_client.post(
            reverse('games:make_move'),
            {'cell': 0},
        )

        self.assertEqual(response.status_code, 403)

    def start_after_countdown(self):
        countdown_started_at = self.client.session[COUNTDOWN_KEY]
        with patch(
            'games.views.time.time',
            return_value=countdown_started_at + COUNTDOWN_SECONDS,
        ):
            return self.client.post(reverse('games:start_game'))


class RockPaperScissorsEngineTests(TestCase):
    def test_all_winning_combinations(self):
        combinations = (
            ('rock', 'scissors', 'X'),
            ('scissors', 'paper', 'X'),
            ('paper', 'rock', 'X'),
            ('scissors', 'rock', 'O'),
            ('paper', 'scissors', 'O'),
            ('rock', 'paper', 'O'),
        )
        for player_x, player_o, expected in combinations:
            with self.subTest(player_x=player_x, player_o=player_o):
                self.assertEqual(resolve_round(player_x, player_o), expected)

    def test_draw_round_does_not_award_a_round_win(self):
        for choice in CHOICES:
            with self.subTest(choice=choice):
                self.assertIsNone(resolve_round(choice, choice))

    def test_pvp_choices_are_locked_independently_and_hidden_state_is_preserved(self):
        state = new_match('pvp')
        state = lock_choice(state, 'X', 'rock')

        self.assertEqual(state['choices']['X'], 'rock')
        self.assertIsNone(state['choices']['O'])
        self.assertIsNone(state['round_result'])
        with self.assertRaises(InvalidChoice):
            lock_choice(state, 'X', 'paper')

        state = lock_choice(state, 'O', 'scissors')
        self.assertEqual(state['round_result']['winner'], 'X')
        self.assertEqual(state['scores']['X'], 1)
        self.assertEqual(state['round_result']['choices'], {
            'X': 'rock',
            'O': 'scissors',
        })

    def test_first_to_two_round_wins_finishes_match(self):
        state = new_match('pvp')
        state = lock_choice(state, 'X', 'rock')
        state = lock_choice(state, 'O', 'scissors')
        state = next_round(state)
        state = lock_choice(state, 'X', 'paper')
        state = lock_choice(state, 'O', 'rock')

        self.assertEqual(state['winner'], 'X')
        self.assertEqual(state['scores'], {'X': 2, 'O': 0})

    def test_draw_round_does_not_advance_match_score_or_prevent_next_round(self):
        state = new_match('pvp')
        state = lock_choice(state, 'X', 'rock')
        state = lock_choice(state, 'O', 'rock')

        self.assertTrue(state['round_result']['is_draw'])
        self.assertEqual(state['scores'], {'X': 0, 'O': 0})
        state = next_round(state)
        self.assertEqual(state['round_number'], 2)
        self.assertEqual(state['choices'], {'X': None, 'O': None})

    def test_easy_ai_uses_random_available_choice(self):
        import random

        state = new_match('pvai', 'easy', rng=random.Random(3))
        self.assertIn(state['ai_choice'], CHOICES)

    def test_medium_and_hard_ai_adapt_and_never_read_the_current_choice(self):
        import random

        for difficulty in ('medium', 'hard'):
            state = new_match('pvai', difficulty, rng=random.Random(4))
            state = lock_choice(state, 'X', 'rock')
            self.assertIn(state['choices']['O'], CHOICES)
            state = next_round(state, rng=random.Random(7))
            self.assertIn(state['ai_choice'], CHOICES)


class RockPaperScissorsFlowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.player1 = user_model.objects.create_user(
            username='rps-player-one',
            password='test-password-91',
        )
        self.player2 = user_model.objects.create_user(
            username='rps-player-two',
            password='test-password-92',
        )
        PlayerProfile.objects.create(
            user=self.player1,
            selected_character='lakhey',
        )
        PlayerProfile.objects.create(
            user=self.player2,
            selected_character='yeti',
        )
        player1_wallet = get_or_create_wallet(self.player1)
        player1_wallet.balance = 10
        player1_wallet.save(update_fields=['balance'])
        player2_wallet = get_or_create_wallet(self.player2)
        player2_wallet.balance = 10
        player2_wallet.save(update_fields=['balance'])
        self.client.force_login(self.player1)

    def test_rps_library_card_and_mode_selection(self):
        library = self.client.get(reverse('games:library'))
        self.assertContains(library, 'Rock Paper Scissors')

        mode = self.client.post(
            reverse('games:rps_mode_selection'),
            {'mode': 'pvai'},
        )
        self.assertRedirects(mode, reverse('games:rps_difficulty_selection'))

        difficulty = self.client.post(
            reverse('games:rps_difficulty_selection'),
            {'difficulty': 'hard'},
        )
        self.assertRedirects(difficulty, reverse('games:rps_versus'))

    def test_rps_pvp_starts_as_guest_without_credentials(self):
        self.assertGreaterEqual(
            get_or_create_wallet(self.player1).balance,
            2,
        )
        mode = self.client.post(
            reverse('games:rps_mode_selection'),
            {'mode': 'pvp'},
        )
        self.assertRedirects(mode, reverse('games:rps_versus'))
        response = self.client.get(reverse('games:rps_character_selection'))
        self.assertRedirects(response, reverse('games:rps_versus'))
        response = self.client.get(reverse('games:rps_versus'))
        self.assertContains(response, 'Player 2')
        self.assertNotContains(response, 'Username or email')
        self.assertNotContains(response, 'Password')

    def test_rps_guest_match_reward_is_applied_once_to_authenticated_player(self):
        session = self.client.session
        session[GAME_TYPE_KEY] = MatchRecord.Game.ROCK_PAPER_SCISSORS
        session[MODE_KEY] = 'pvp'
        session[SETUP_KEY] = {
            'owner_id': self.player1.pk,
            'game_slug': MatchRecord.Game.ROCK_PAPER_SCISSORS,
            'mode': 'pvp',
            'difficulty': None,
            'player1': {
                'name': 'rps-player-one',
                'character_id': 'lakhey',
                'confirmed': True,
                'is_ai': False,
                'account_id': self.player1.pk,
            },
            'player2': {
                'name': 'Guest Player',
                'character_id': 'yeti',
                'confirmed': True,
                'is_ai': False,
                'account_id': None,
            },
        }
        state = new_match('pvp')
        state = lock_choice(state, 'X', 'rock')
        state = lock_choice(state, 'O', 'scissors')
        state = next_round(state)
        state = lock_choice(state, 'X', 'paper')
        state = lock_choice(state, 'O', 'rock')
        session[RPS_GAME_KEY] = state
        session[RPS_MATCH_ID_KEY] = str(uuid.uuid4())
        session[GAME_STARTED_KEY] = time.time()
        session[RPS_SETTLED_KEY] = False
        session.save()

        response = self.client.get(reverse('games:rps_result'))

        self.assertContains(response, 'विजय!')
        self.assertEqual(response.context['result_outcome'], 'win')
        self.assertContains(response, 'PLAYER VS PLAYER')
        self.assertContains(response, 'LAKHEY')
        self.assertContains(response, 'YETI')
        records = MatchRecord.objects.filter(
            game_slug=MatchRecord.Game.ROCK_PAPER_SCISSORS,
        )
        self.assertEqual(records.count(), 1)
        self.assertTrue(records.filter(user=self.player1, result='win').exists())
        self.assertTrue(records.filter(opponent_name='Guest Player').exists())
        self.assertEqual(
            get_or_create_wallet(self.player1).balance,
            14,
        )
        self.client.get(reverse('games:rps_result'))
        self.assertEqual(records.count(), 1)
        self.assertEqual(
            get_or_create_wallet(self.player1).balance,
            14,
        )


class MathBattleEngineTests(TestCase):
    def test_generated_questions_have_four_distinct_options_and_correct_answer(self):
        import random

        for difficulty in ('easy', 'medium', 'hard'):
            for seed in range(20):
                with self.subTest(difficulty=difficulty, seed=seed):
                    from .engines.math_battle import generate_question

                    question = generate_question(
                        difficulty,
                        rng=random.Random(seed),
                    )
                    self.assertEqual(len(question['options']), 4)
                    self.assertEqual(len(set(question['options'])), 4)
                    self.assertIn(question['correct_index'], range(4))
                    self.assertIsInstance(question['prompt'], str)
                    self.assertTrue(question['prompt'])
                    self.assertTrue(question['explanation'])

    def test_pvp_answers_remain_hidden_until_both_submit(self):
        state = new_math_match('pvp', 'easy')
        correct = state['question']['correct_index']
        state = lock_answer(state, 'X', correct)

        self.assertEqual(state['answers']['X'], correct)
        self.assertIsNone(state['answers']['O'])
        self.assertFalse(state['resolved'])
        state = resolve_if_ready(state, now=state['question_started_at'] + 1)
        self.assertFalse(state['resolved'])

        state = lock_answer(state, 'O', correct)
        state = resolve_if_ready(state, now=state['question_started_at'] + 2)
        self.assertTrue(state['resolved'])
        self.assertEqual(state['scores']['X'], 1)
        self.assertEqual(state['scores']['O'], 1)

    def test_duplicate_answer_is_rejected(self):
        state = new_math_match('pvp', 'medium')
        state = lock_answer(state, 'X', 0)
        with self.assertRaises(InvalidMathState):
            lock_answer(state, 'X', 1)

    def test_timeout_resolves_unanswered_players(self):
        state = new_math_match('pvp', 'hard')
        state = resolve_if_ready(
            state,
            now=state['deadline'] + 1,
        )
        self.assertTrue(state['resolved'])
        self.assertIsNone(state['answers']['X'])
        self.assertIsNone(state['answers']['O'])
        self.assertEqual(state['scores'], {'X': 0, 'O': 0})

    def test_first_to_ten_match_completion(self):
        state = new_math_match('pvp', 'easy')
        state['scores'] = {'X': 9, 'O': 8}
        correct = state['question']['correct_index']
        state = lock_answer(state, 'X', correct)
        state = lock_answer(state, 'O', (correct + 1) % 4)
        state = resolve_if_ready(state, now=state['question_started_at'] + 1)

        self.assertEqual(state['winner'], 'X')
        self.assertEqual(state['scores'], {'X': 10, 'O': 8})

    def test_next_question_resets_answers_and_timer(self):
        state = new_math_match('pvai', 'medium')
        correct = state['question']['correct_index']
        state = lock_answer(state, 'X', correct)
        state = resolve_if_ready(
            state,
            now=max(
                state['question_started_at'] + 1,
                state['ai_answer_at'] + 1,
            ),
        )
        if not state['resolved']:
            state = resolve_if_ready(
                state,
                now=state['deadline'] + 1,
            )
        state = next_math_question(state)
        self.assertEqual(state['question_number'], 2)
        self.assertEqual(state['answers'], {'X': None, 'O': None})
        self.assertFalse(state['resolved'])

    def test_pvai_ai_answer_is_not_the_players_answer(self):
        state = new_math_match('pvai', 'hard')
        human_answer = 0
        state = lock_answer(state, 'X', human_answer)

        self.assertIn(state['ai_answer'], range(4))
        self.assertIsNotNone(state['ai_answer_at'])
        self.assertGreater(state['ai_answer_at'], state['question_started_at'])


class MathBattleFlowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username='math-player',
            password='test-password-93',
        )
        PlayerProfile.objects.create(
            user=self.user,
            selected_character='lakhey',
        )
        wallet = get_or_create_wallet(self.user)
        wallet.balance = 20
        wallet.save(update_fields=['balance'])
        self.client.force_login(self.user)

    def test_library_and_pvp_difficulty_flow(self):
        library = self.client.get(reverse('games:library'))
        self.assertContains(library, 'Math Battle')
        self.assertContains(library, 'MIND & REFLEX')

        mode = self.client.post(
            reverse('games:math_mode_selection'),
            {'mode': 'pvp'},
        )
        self.assertRedirects(
            mode,
            reverse('games:math_difficulty_selection'),
        )
        difficulty = self.client.post(
            reverse('games:math_difficulty_selection'),
            {'difficulty': 'medium'},
        )
        self.assertRedirects(
            difficulty,
            reverse('games:math_versus'),
        )
        selection = self.client.get(
            reverse('games:math_character_selection')
        )
        self.assertRedirects(selection, reverse('games:math_versus'))
        versus = self.client.get(reverse('games:math_versus'))
        self.assertContains(versus, 'math-player')
        self.assertContains(versus, 'Player 2')
        self.assertNotContains(versus, 'Choose a character')

    def test_pvai_difficulty_flow_and_character_selection(self):
        mode = self.client.post(
            reverse('games:math_mode_selection'),
            {'mode': 'pvai'},
        )
        self.assertRedirects(
            mode,
            reverse('games:math_difficulty_selection'),
        )
        for difficulty in ('easy', 'medium', 'hard'):
            difficulty_page = self.client.post(
                reverse('games:math_difficulty_selection'),
                {'difficulty': difficulty},
            )
            self.assertRedirects(
                difficulty_page,
                reverse('games:math_versus'),
            )

    def test_math_match_reward_is_recorded_once_and_guest_has_no_account(self):
        session = self.client.session
        session[GAME_TYPE_KEY] = MatchRecord.Game.MATH_BATTLE
        session[MODE_KEY] = 'pvp'
        session[SETUP_KEY] = {
            'owner_id': self.user.pk,
            'game_slug': MatchRecord.Game.MATH_BATTLE,
            'mode': 'pvp',
            'difficulty': 'easy',
            'player1': {
                'name': 'math-player',
                'character_id': 'lakhey',
                'confirmed': True,
                'is_ai': False,
                'account_id': self.user.pk,
            },
            'player2': {
                'name': 'Guest Player',
                'character_id': 'yeti',
                'confirmed': True,
                'is_ai': False,
                'account_id': None,
            },
        }
        state = new_math_match('pvp', 'easy')
        state['scores'] = {'X': 9, 'O': 8}
        correct = state['question']['correct_index']
        state = lock_answer(state, 'X', correct)
        state = lock_answer(state, 'O', (correct + 1) % 4)
        state = resolve_if_ready(
            state,
            now=state['question_started_at'] + 1,
        )
        session[MATH_GAME_KEY] = state
        session[MATH_MATCH_ID_KEY] = str(uuid.uuid4())
        session[GAME_STARTED_KEY] = time.time()
        session[MATH_SETTLED_KEY] = False
        session.save()

        response = self.client.get(reverse('games:math_result'))

        self.assertContains(response, 'विजय!')
        self.assertEqual(response.context['result_outcome'], 'win')
        self.assertContains(response, 'PLAYER VS PLAYER · EASY')
        records = MatchRecord.objects.filter(
            game_slug=MatchRecord.Game.MATH_BATTLE,
        )
        self.assertEqual(records.count(), 1)
        record = records.get()
        self.assertEqual(record.match_mode, 'pvp')
        self.assertEqual(record.difficulty, 'easy')
        self.assertEqual(record.opponent_name, 'Guest Player')
        self.assertEqual(record.player_score, 10)
        self.assertEqual(record.opponent_score, 8)
        self.assertEqual(record.result, MatchRecord.Result.WIN)
        self.assertEqual(
            get_or_create_wallet(self.user).balance,
            24,
        )

        self.client.get(reverse('games:math_result'))
        self.assertEqual(records.count(), 1)
        self.assertEqual(
            get_or_create_wallet(self.user).balance,
            24,
        )
