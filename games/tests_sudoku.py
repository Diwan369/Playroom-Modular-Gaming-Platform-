import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .engines.sudoku import (
    FALLBACK_PUZZLE,
    InvalidPuzzle,
    conflicting_cells,
    count_solutions,
    generate_puzzle,
)
from .models import SudokuCompletion, Tournament, TournamentEntry
from .sudoku_views import SUDOKU_STATE_KEY


class SudokuEngineTests(TestCase):
    def test_every_difficulty_generates_a_unique_board_in_its_target_range(self):
        ranges = {'easy': range(35, 41), 'medium': range(28, 35), 'hard': range(22, 29)}
        for difficulty, allowed_clues in ranges.items():
            with self.subTest(difficulty=difficulty):
                puzzle, solution = generate_puzzle(difficulty)
                self.assertIn(sum(value != 0 for value in puzzle), allowed_clues)
                self.assertEqual(count_solutions(puzzle, limit=2), 1)
                self.assertEqual(count_solutions(solution, limit=2), 1)
                self.assertTrue(all(
                    not clue or clue == solution[index]
                    for index, clue in enumerate(puzzle)
                ))

    def test_known_fallback_puzzle_is_valid_and_unique(self):
        self.assertEqual(len(FALLBACK_PUZZLE), 81)
        self.assertEqual(count_solutions(FALLBACK_PUZZLE, limit=2), 1)

    def test_rejects_unknown_difficulty_and_invalid_cell_values(self):
        with self.assertRaises(InvalidPuzzle):
            generate_puzzle('impossible')
        with self.assertRaises(InvalidPuzzle):
            count_solutions([10] + [0] * 80)

    def test_detects_row_column_and_box_conflicts(self):
        board = [0] * 81
        board[0] = 4
        board[4] = 4
        board[36] = 4
        board[20] = 4
        self.assertEqual(conflicting_cells(board, 8, 4), [0, 4])
        self.assertEqual(conflicting_cells(board, 72, 4), [0, 36])
        self.assertEqual(conflicting_cells(board, 1, 4), [0, 4, 20])


class SudokuFlowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='sudoku-player',
            password='test-password-91',
        )
        self.client.force_login(self.user)
        self.puzzle, self.solution = generate_puzzle('easy')

    def _start(self, difficulty='easy'):
        with patch(
            'games.sudoku_views.generate_puzzle',
            return_value=(self.puzzle, self.solution),
        ):
            return self.client.post(
                reverse('games:sudoku_start'),
                {'difficulty': difficulty},
            )

    def _action(self, payload):
        return self.client.post(
            reverse('games:sudoku_action'),
            data=json.dumps(payload),
            content_type='application/json',
        )

    def test_authentication_dashboard_navigation_and_difficulty_selection(self):
        self.client.logout()
        response = self.client.get(reverse('games:sudoku_start'))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('games:sudoku_start')}",
            fetch_redirect_response=False,
        )
        self.client.force_login(self.user)

        library = self.client.get(reverse('games:library'))
        self.assertContains(library, 'Sudoku')
        self.assertContains(library, 'Challenge your logic. Complete the grid. Master the numbers.')
        self.assertContains(library, 'LOGIC PUZZLE')

        options = self.client.get(reverse('games:sudoku_start'))
        self.assertContains(options, 'SINGLE PLAYER')
        self.assertNotContains(options, 'PLAYER VS AI')
        self.assertContains(options, 'name="difficulty"')
        self.assertRedirects(self._start(), reverse('games:sudoku_play'))

        game = self.client.get(reverse('games:sudoku_play'))
        self.assertEqual(game.status_code, 200)
        self.assertContains(game, 'role="gridcell"', count=81)
        self.assertNotContains(game, str(self.solution))
        self.assertEqual(game.context['state']['filled'], sum(value != 0 for value in self.puzzle))

    def test_registered_sudoku_event_records_completion_and_standing(self):
        tournament = Tournament.objects.get(slug='sudoku-speedrun-open')
        tournament.status = Tournament.Status.LIVE
        tournament.save(update_fields=('status',))
        TournamentEntry.objects.create(
            tournament=tournament,
            user=self.user,
            seed=1,
        )
        response = self.client.get(
            reverse('games:sudoku_start'),
            {'tournament': tournament.pk},
        )
        self.assertContains(response, tournament.name)

        with patch(
            'games.sudoku_views.generate_puzzle',
            return_value=(self.puzzle, self.solution),
        ):
            response = self.client.post(
                reverse('games:sudoku_start'),
                {
                    'difficulty': 'easy',
                    'tournament': str(tournament.pk),
                },
            )
        self.assertRedirects(response, reverse('games:sudoku_play'))

        state = self.client.session[SUDOKU_STATE_KEY]
        self.assertEqual(state['tournament_id'], tournament.pk)
        for index, value in enumerate(self.solution):
            if not self.puzzle[index]:
                response = self._action({
                    'action': 'move',
                    'index': index,
                    'value': value,
                })
        self.assertTrue(response.json()['completed'])
        completion = SudokuCompletion.objects.get(
            completion_id=state['completion_id'],
        )
        self.assertEqual(completion.tournament_id, tournament.pk)

        result = self.client.get(reverse('games:sudoku_result'))
        self.assertEqual(result.context['result_outcome'], 'win')
        self.assertContains(result, 'PUZZLE SOLVED')
        self.assertContains(result, 'VIEW EVENT STANDINGS')
        self.assertContains(result, 'PLAY ANOTHER EVENT PUZZLE')

        self.assertRedirects(
            self.client.get(reverse('games:sudoku_play')),
            reverse('games:sudoku_result'),
        )

        standings = self.client.get(reverse('games:tournaments'))
        self.assertContains(standings, 'sudoku-player')
        self.assertContains(standings, 'Fastest event solves')

    def test_sudoku_completion_uses_shared_game_result_screen(self):
        self._start()
        for index, value in enumerate(self.solution):
            if not self.puzzle[index]:
                response = self._action({
                    'action': 'move',
                    'index': index,
                    'value': value,
                })

        self.assertTrue(response.json()['completed'])
        result = self.client.get(reverse('games:sudoku_result'))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.context['result_outcome'], 'win')
        self.assertEqual(result.context['sudoku_stats']['difficulty'], 'Easy')
        self.assertEqual(result.context['sudoku_stats']['mistakes'], 0)
        self.assertEqual(result.context['sudoku_stats']['hints'], 0)
        self.assertRegex(result.context['sudoku_stats']['duration'], r'^\d+:\d{2}$')
        self.assertContains(result, 'sudoku-player')
        self.assertContains(result, 'SOLVE ANOTHER PUZZLE')

    def test_clues_moves_erase_mistake_checking_and_hints(self):
        self._start()
        clue_index = next(index for index, value in enumerate(self.puzzle) if value)
        open_index = next(index for index, value in enumerate(self.puzzle) if not value)

        locked = self._action({'action': 'move', 'index': clue_index, 'value': 1})
        self.assertEqual(locked.status_code, 400)
        valid = self._action({
            'action': 'move',
            'index': open_index,
            'value': self.solution[open_index],
        })
        self.assertEqual(valid.status_code, 200)
        self.assertEqual(valid.json()['cells'][open_index], self.solution[open_index])
        self.assertEqual(valid.json()['mistakes'], 0)

        erased = self._action({'action': 'move', 'index': open_index, 'value': None})
        self.assertEqual(erased.json()['cells'][open_index], 0)
        self.assertEqual(erased.status_code, 200)

        self._action({'action': 'mistake_checking', 'enabled': True})
        wrong_value = next(number for number in range(1, 10) if number != self.solution[open_index])
        wrong = self._action({'action': 'move', 'index': open_index, 'value': wrong_value})
        self.assertEqual(wrong.json()['mistakes'], 1)
        self.assertEqual(wrong.json()['cells'][open_index], 0)

        hinted = self._action({'action': 'hint'})
        hinted_state = self.client.session[SUDOKU_STATE_KEY]
        hinted_index = next(
            index for index, value in enumerate(hinted_state['values'])
            if value and not hinted_state['clues'][index]
        )
        self.assertEqual(hinted.status_code, 200)
        self.assertEqual(hinted.json()['hints'], 1)
        self.assertEqual(hinted_state['values'][hinted_index], self.solution[hinted_index])

    def test_rules_allow_non_solution_entries_but_report_duplicate_values(self):
        self._start()
        state = self.client.session[SUDOKU_STATE_KEY]
        empty_index = next(index for index, clue in enumerate(state['clues']) if not clue)
        row_peers = range((empty_index // 9) * 9, (empty_index // 9 + 1) * 9)
        used = {state['values'][index] for index in row_peers if state['values'][index]}
        duplicate = next((value for value in used if value != state['solution'][empty_index]), None)
        if duplicate is None:
            self.skipTest('Generated row has no non-solution duplicate available.')

        response = self._action({'action': 'move', 'index': empty_index, 'value': duplicate})
        self.assertEqual(response.status_code, 200)
        self.assertIn('duplicates', response.json()['message'])
        self.assertEqual(response.json()['mistakes'], 0)

    def test_valid_but_wrong_entry_is_not_a_mistake_unless_requested(self):
        self._start()
        state = self.client.session[SUDOKU_STATE_KEY]
        move = next(
            (
                (index, value)
                for index, cell in enumerate(state['values'])
                if not cell
                for value in range(1, 10)
                if value != self.solution[index]
                and not conflicting_cells(state['values'], index, value)
            ),
            None,
        )
        if move is None:
            self.skipTest('No valid alternative entry is available on this board.')

        index, wrong_value = move
        response = self._action({'action': 'move', 'index': index, 'value': wrong_value})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['cells'][index], wrong_value)
        self.assertEqual(response.json()['mistakes'], 0)

    def test_pause_resume_timer_restart_and_new_game(self):
        self._start()
        state = self.client.session[SUDOKU_STATE_KEY]
        state['started_at'] = 100
        session = self.client.session
        session[SUDOKU_STATE_KEY] = state
        session.save()

        with patch('games.sudoku_views.time.time', return_value=160):
            paused = self._action({'action': 'pause'})
        self.assertEqual(paused.json()['elapsed'], 60)
        self.assertTrue(paused.json()['paused'])

        with patch('games.sudoku_views.time.time', return_value=260):
            resumed = self._action({'action': 'resume'})
        self.assertEqual(resumed.status_code, 200)
        self.assertFalse(resumed.json()['paused'])
        with patch('games.sudoku_views.time.time', return_value=280):
            elapsed = self._action({'action': 'hint'})
        self.assertEqual(elapsed.json()['elapsed'], 80)

        self._action({'action': 'restart'})
        restarted = self.client.session[SUDOKU_STATE_KEY]
        self.assertEqual(restarted['values'], self.puzzle)
        self.assertEqual(restarted['hints'], 0)
        self.assertEqual(restarted['mistakes'], 0)
        self.assertIsNone(restarted['paused_at'])
        self.assertNotEqual(restarted['completion_id'], state['completion_id'])

    def test_only_server_verified_completion_creates_profile_statistics(self):
        self._start()
        state = self.client.session[SUDOKU_STATE_KEY]
        state['values'] = list(self.solution)
        state['clues'] = [index != 0 for index in range(81)]
        state['values'][0] = 0
        state['hints'] = 1
        state['mistakes'] = 2
        state['started_at'] = 100
        session = self.client.session
        session[SUDOKU_STATE_KEY] = state
        session.save()

        with patch('games.sudoku_views.time.time', return_value=142):
            completed = self._action({
                'action': 'move',
                'index': 0,
                'value': self.solution[0],
            })
        self.assertEqual(completed.status_code, 200)
        self.assertTrue(completed.json()['completed'])
        self.assertEqual(SudokuCompletion.objects.filter(user=self.user).count(), 1)
        record = SudokuCompletion.objects.get(user=self.user)
        self.assertEqual(record.hints_used, 1)
        self.assertEqual(record.mistakes_made, 2)

        profile = self.client.get(reverse('accounts:profile'))
        self.assertContains(profile, 'Sudoku Progress')
        self.assertContains(profile, 'Puzzles Completed')
        self.assertContains(profile, '42 sec')
