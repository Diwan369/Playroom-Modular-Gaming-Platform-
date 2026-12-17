import json
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import PlayerProfile
from wallet.models import WalletTransaction
from wallet.services import get_or_create_wallet

from .engines.bagh_chal import (
    GOAT,
    TIGER,
    InvalidMove,
    apply_move,
    easy_move,
    hard_move,
    legal_goat_moves,
    legal_tiger_moves,
    medium_move,
    new_game,
    validate_state,
)
from .models import MatchRecord
from .bagh_chal_views import BAGH_GAME_KEY, BAGH_MATCH_ID_KEY
from .views import (
    BAGH_HUMAN_SIDE_KEY,
    GAME_STARTED_KEY,
    SETUP_KEY,
)


class BaghChalEngineTests(TestCase):
    def test_initial_board_has_four_tigers_twenty_goats_available_and_goat_turn(self):
        state = new_game()
        self.assertTrue(validate_state(state))
        self.assertEqual(state['board'].count(TIGER), 4)
        self.assertEqual(state['goats_placed'], 0)
        self.assertEqual(state['board'].count(GOAT), 0)
        self.assertEqual(state['turn'], GOAT)
        self.assertEqual(state['phase'], 'placement')
        self.assertFalse(state['winner'])

    def test_goat_cannot_move_during_placement(self):
        state = new_game()
        with self.assertRaises(InvalidMove):
            apply_move(state, {'kind': 'move', 'from': 0, 'to': 1})

    def test_valid_goat_placement_and_turn_switch(self):
        state = new_game()
        moved = apply_move(state, {'kind': 'place', 'to': 12})
        self.assertEqual(moved['board'][12], GOAT)
        self.assertEqual(moved['goats_placed'], 1)
        self.assertEqual(moved['turn'], TIGER)

    def test_goat_must_move_only_along_board_connections_after_placement(self):
        state = new_game()
        state['goats_placed'] = 20
        state['phase'] = 'movement'
        state['board'] = [None] * 25
        for position in (0, 4, 20, 24):
            state['board'][position] = TIGER
        goat_positions = [12] + [
            position
            for position in range(25)
            if position not in (0, 4, 11, 12, 20, 24)
        ][:19]
        for position in goat_positions:
            state['board'][position] = GOAT
        state['turn'] = GOAT
        self.assertTrue(validate_state(state))
        moves = legal_goat_moves(state)
        self.assertIn({'kind': 'move', 'from': 12, 'to': 11}, moves)
        self.assertNotIn({'kind': 'move', 'from': 12, 'to': 0}, moves)
        with self.assertRaises(InvalidMove):
            apply_move(state, {'kind': 'move', 'from': 12, 'to': 0})

    def test_tiger_can_make_one_step_on_connected_empty_intersection(self):
        state = new_game()
        state['turn'] = TIGER
        move = {'kind': 'move', 'from': 0, 'to': 1}
        moved = apply_move(state, move)
        self.assertEqual(moved['board'][0], None)
        self.assertEqual(moved['board'][1], TIGER)
        self.assertEqual(moved['turn'], GOAT)

    def test_tiger_capture_jumps_over_goat_to_empty_intersection(self):
        state = new_game()
        state['turn'] = TIGER
        state['board'][1] = GOAT
        state['goats_placed'] = 1
        moved = apply_move(state, {'kind': 'capture', 'from': 0, 'to': 2})
        self.assertEqual(moved['board'][0], None)
        self.assertEqual(moved['board'][1], None)
        self.assertEqual(moved['board'][2], TIGER)
        self.assertEqual(moved['goats_captured'], 1)

    def test_illegal_tiger_capture_is_rejected(self):
        state = new_game()
        state['turn'] = TIGER
        state['board'][1] = TIGER
        with self.assertRaises(InvalidMove):
            apply_move(state, {'kind': 'capture', 'from': 0, 'to': 2})

    def test_goat_capture_or_jump_is_not_allowed(self):
        state = new_game()
        state['turn'] = GOAT
        state['goats_placed'] = 20
        state['phase'] = 'movement'
        state['board'][12] = GOAT
        with self.assertRaises(InvalidMove):
            apply_move(state, {'kind': 'move', 'from': 12, 'to': 14})

    def test_fifth_goat_capture_makes_tigers_win(self):
        state = new_game()
        state['turn'] = TIGER
        state['board'][1] = GOAT
        state['goats_placed'] = 5
        state['goats_captured'] = 4
        moved = apply_move(state, {'kind': 'capture', 'from': 0, 'to': 2})
        self.assertEqual(moved['winner'], TIGER)
        self.assertEqual(moved['goats_captured'], 5)

    def test_goat_victory_when_tigers_have_no_legal_moves(self):
        state = new_game()
        state['phase'] = 'movement'
        state['goats_placed'] = 20
        state['turn'] = GOAT
        for position in range(25):
            if state['board'][position] != TIGER:
                state['board'][position] = GOAT
        state['board'][12] = None
        moved = apply_move(state, {'kind': 'move', 'from': 7, 'to': 12})
        self.assertEqual(moved['winner'], GOAT)

    def test_turn_switches_after_each_legal_move(self):
        placement = apply_move(new_game(), {'kind': 'place', 'to': 12})
        self.assertEqual(placement['turn'], TIGER)
        tiger_move = apply_move(
            {**placement, 'turn': TIGER},
            {'kind': 'move', 'from': 0, 'to': 1},
        )
        self.assertEqual(tiger_move['turn'], GOAT)

    def test_all_ai_difficulties_return_only_legal_moves(self):
        state = new_game()
        state['turn'] = GOAT
        for chooser in (easy_move, medium_move, hard_move):
            move = chooser(state)
            if move is not None:
                self.assertIn(move, legal_goat_moves(state))


class BaghChalFlowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='bagh-player',
            password='test-password-91',
        )
        PlayerProfile.objects.create(user=self.user, selected_character='lakhey')
        get_or_create_wallet(self.user)
        self.client.force_login(self.user)

    def _start_pvp(self):
        self.client.get(reverse('games:bagh_mode_selection') + '?new=1')
        response = self.client.post(
            reverse('games:bagh_mode_selection'),
            {'mode': 'pvp'},
        )
        self.assertRedirects(response, reverse('games:bagh_versus'))
        versus = self.client.get(reverse('games:bagh_versus'))
        self.assertEqual(versus.status_code, 200)
        session = self.client.session
        session[GAME_STARTED_KEY] = 0
        session.save()
        with patch('games.views.time.time', return_value=100):
            session = self.client.session
            session['playroom.tictactoe.countdown_started_at'] = 0
            session.save()

    def test_library_card_and_pvp_mode_route(self):
        library = self.client.get(reverse('games:library'))
        self.assertContains(library, 'Bagh-Chal')
        page = self.client.get(reverse('games:bagh_mode_selection'))
        self.assertContains(page, 'PLAYER VS PLAYER')
        self.assertContains(page, 'PLAYER VS AI')
        self.assertContains(page, 'Tigers')
        self.assertContains(page, 'Goats')

    def test_pvai_choice_difficulty_and_automatically_selected_characters(self):
        self.client.get(reverse('games:bagh_mode_selection') + '?new=1')
        response = self.client.post(
            reverse('games:bagh_mode_selection'),
            {'mode': 'pvai', 'human_side': 'T'},
        )
        self.assertRedirects(response, reverse('games:bagh_difficulty_selection'))
        difficulty = self.client.post(
            reverse('games:bagh_difficulty_selection'),
            {'difficulty': 'easy'},
        )
        self.assertRedirects(difficulty, reverse('games:bagh_versus'))
        self.assertEqual(self.client.session[BAGH_HUMAN_SIDE_KEY], TIGER)
        setup = self.client.session[SETUP_KEY]
        self.assertEqual(setup['difficulty'], 'easy')
        self.assertTrue(setup['player1']['confirmed'])
        self.assertTrue(setup['player2']['confirmed'])

    def test_backend_rejects_illegal_move_and_accepts_goat_placement(self):
        self._start_pvp()
        session = self.client.session
        from .engines.bagh_chal import new_game
        session[BAGH_GAME_KEY] = new_game()
        session[BAGH_MATCH_ID_KEY] = '00000000-0000-0000-0000-000000000001'
        session[GAME_STARTED_KEY] = 1
        session.save()
        illegal = self.client.post(
            reverse('games:bagh_move'),
            data=json.dumps({'kind': 'move', 'from': 0, 'to': 12}),
            content_type='application/json',
        )
        self.assertEqual(illegal.status_code, 400)
        valid = self.client.post(
            reverse('games:bagh_move'),
            data=json.dumps({'kind': 'place', 'to': 12}),
            content_type='application/json',
        )
        self.assertEqual(valid.status_code, 200)
        self.assertEqual(valid.json()['state']['board'][12], GOAT)

    def test_completed_match_reward_is_idempotent(self):
        self._start_pvp()
        session = self.client.session
        state = new_game()
        state['winner'] = TIGER
        state['goats_captured'] = 5
        session[BAGH_GAME_KEY] = state
        session[BAGH_MATCH_ID_KEY] = '00000000-0000-0000-0000-000000000002'
        session[GAME_STARTED_KEY] = 1
        session.save()
        setup = self.client.session[SETUP_KEY]

        from .bagh_chal_views import _record_bagh_match
        request = type('Request', (), {'session': self.client.session, 'user': self.user})()
        _record_bagh_match(request, setup, state)
        _record_bagh_match(request, setup, state)
        record = MatchRecord.objects.get(match_id='00000000-0000-0000-0000-000000000002')
        self.assertEqual(record.game_slug, MatchRecord.Game.BAGH_CHAL)
        self.assertEqual(record.result, MatchRecord.Result.WIN)
        wallet = get_or_create_wallet(self.user)
        self.assertEqual(
            wallet.transactions.filter(reference='bagh-chal:00000000-0000-0000-0000-000000000002:1:reward').count(),
            1,
        )

    def test_completed_match_uses_premium_result_layout(self):
        self._start_pvp()
        state = new_game()
        state['winner'] = TIGER
        state['goats_placed'] = 5
        state['goats_captured'] = 5
        session = self.client.session
        session[BAGH_GAME_KEY] = state
        session[BAGH_MATCH_ID_KEY] = str(uuid.uuid4())
        session[GAME_STARTED_KEY] = 1
        session.save()

        response = self.client.get(reverse('games:bagh_result'))

        self.assertContains(response, 'celebration-page--win')
        self.assertContains(response, 'PLAYER VICTORIOUS')
        self.assertEqual(
            MatchRecord.objects.get(game_slug=MatchRecord.Game.BAGH_CHAL).result,
            MatchRecord.Result.WIN,
        )

    def test_ai_tiger_victory_is_a_loss_for_a_human_playing_goats(self):
        self.client.get(reverse('games:bagh_mode_selection') + '?new=1')
        self.client.post(
            reverse('games:bagh_mode_selection'),
            {'mode': 'pvai', 'human_side': GOAT},
        )
        self.client.post(
            reverse('games:bagh_difficulty_selection'),
            {'difficulty': 'easy'},
        )

        wallet = get_or_create_wallet(self.user)
        wallet.balance = 2
        wallet.save(update_fields=('balance',))
        state = new_game()
        state.update({
            'winner': TIGER,
            'goats_placed': 5,
            'goats_captured': 5,
        })
        session = self.client.session
        session[BAGH_GAME_KEY] = state
        session[BAGH_MATCH_ID_KEY] = str(uuid.uuid4())
        session[GAME_STARTED_KEY] = 1
        session.save()

        response = self.client.get(reverse('games:bagh_result'))

        self.assertContains(response, 'celebration-page--loss')
        self.assertContains(response, 'AI VICTORIOUS')
        self.assertEqual(
            MatchRecord.objects.get(game_slug=MatchRecord.Game.BAGH_CHAL).result,
            MatchRecord.Result.LOSS,
        )
