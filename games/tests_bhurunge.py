import json
import time

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .bhurunge_views import BHURUNGE_STATE_KEY
from .engines.bhurunge import (
    LAUNCH_COUNTDOWN_SECONDS,
    SELECTION_SECONDS,
    finalize_selections,
    direction_angle,
    longest_spin_winner,
    new_bhurunge_state,
    selections_complete,
    spin_duration,
    valid_player_direction,
)
from .models import MatchRecord


class BhurungeGameTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(
            username='bhurunge-player',
            password='test-password',
        )
        self.client.force_login(user)

    def _create_match(self):
        response = self.client.post(
            reverse('games:bhurunge_mode_selection'),
            {'mode': 'pvp'},
        )
        self.assertRedirects(response, reverse('games:bhurunge_versus'))
        response = self.client.get(reverse('games:bhurunge_versus'))
        self.assertEqual(response.status_code, 200)
        return response

    def _post_action(self, payload):
        return self.client.post(
            reverse('games:bhurunge_start_game'),
            data=json.dumps(payload),
            content_type='application/json',
        )

    def test_selection_page_shows_both_players_and_arena(self):
        response = self._create_match()
        self.assertContains(response, 'Clockwise')
        self.assertContains(response, 'Anticlockwise')
        self.assertContains(response, '15')
        self.assertContains(response, 'LEFT')
        self.assertContains(response, 'STRAIGHT')
        self.assertContains(response, 'RIGHT')
        self.assertContains(response, 'ONE SHARED RECTANGULAR ARENA')
        self.assertContains(response, 'PLAYER 1 · X')
        self.assertContains(response, 'PLAYER 2 · O')
        self.assertEqual(response.content.decode().count('data-direction="X"'), 3)
        self.assertEqual(response.content.decode().count('data-direction="O"'), 3)

    def test_both_players_select_and_confirm_then_launch_together(self):
        self._create_match()

        for player, multiplier, rotation, direction in (
            ('X', 2, 'clockwise', 'left'),
            ('O', 5, 'anticlockwise', 'right'),
        ):
            for field, value in (
                ('multiplier', multiplier),
                ('rotation', rotation),
                ('direction', direction),
            ):
                response = self._post_action({
                    'kind': 'update',
                    'player': player,
                    'field': field,
                    'value': value,
                })
                self.assertEqual(response.status_code, 200, response.content)
            response = self._post_action({'kind': 'confirm', 'player': player})
            self.assertEqual(response.status_code, 200, response.content)

        state = self.client.session[BHURUNGE_STATE_KEY]
        self.assertEqual(state['phase'], 'launch_countdown')
        self.assertTrue(selections_complete(state['selections']))
        self.assertEqual(state['selections']['X']['angle'], 315)
        self.assertEqual(state['selections']['O']['angle'], 225)

        state['launch_countdown_started_at'] = time.time() - LAUNCH_COUNTDOWN_SECONDS - 1
        session = self.client.session
        session[BHURUNGE_STATE_KEY] = state
        session.save()
        response = self._post_action({'kind': 'launch'})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['state']['phase'], 'battle')
        self.assertEqual(response.json()['state']['spin_durations'], {
            'X': spin_duration(2),
            'O': spin_duration(5),
        })

        state = response.json()['state']
        state['battle_started_at'] = time.time() - max(state['spin_durations'].values()) - 1
        session = self.client.session
        session[BHURUNGE_STATE_KEY] = state
        session.save()
        response = self._post_action({'kind': 'finish'})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['state']['phase'], 'complete')
        self.assertEqual(response.json()['state']['winner'], 'O')
        self.assertFalse(response.json()['state']['is_draw'])
        record = MatchRecord.objects.get(game_slug=MatchRecord.Game.BHURUNGE)
        self.assertEqual(record.result, MatchRecord.Result.LOSS)
        self.assertEqual(record.player_score, spin_duration(2))
        self.assertEqual(record.opponent_score, spin_duration(5))

    def test_equal_spin_times_draw_and_result_page_supports_replay(self):
        self._create_match()
        for player in ('X', 'O'):
            for field, value in (
                ('multiplier', 3),
                ('rotation', 'clockwise'),
                ('direction', 'straight'),
            ):
                self.assertEqual(
                    self._post_action({
                        'kind': 'update',
                        'player': player,
                        'field': field,
                        'value': value,
                    }).status_code,
                    200,
                )
            self.assertEqual(
                self._post_action({'kind': 'confirm', 'player': player}).status_code,
                200,
            )
        state = self.client.session[BHURUNGE_STATE_KEY]
        state['launch_countdown_started_at'] = time.time() - LAUNCH_COUNTDOWN_SECONDS - 1
        session = self.client.session
        session[BHURUNGE_STATE_KEY] = state
        session.save()
        self.assertEqual(self._post_action({'kind': 'launch'}).status_code, 200)
        state = self.client.session[BHURUNGE_STATE_KEY]
        state['battle_started_at'] = time.time() - max(state['spin_durations'].values()) - 1
        session = self.client.session
        session[BHURUNGE_STATE_KEY] = state
        session.save()
        response = self._post_action({'kind': 'finish'})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()['state']['winner'])
        self.assertTrue(response.json()['state']['is_draw'])
        result = self.client.get(reverse('games:bhurunge_result'))
        self.assertContains(result, 'DRAW · IT’S A TIE!')
        self.assertEqual(
            MatchRecord.objects.get(game_slug=MatchRecord.Game.BHURUNGE).result,
            MatchRecord.Result.DRAW,
        )
        replay = self.client.post(reverse('games:bhurunge_play_again'))
        self.assertRedirects(replay, reverse('games:bhurunge_versus'))
        self.assertEqual(self.client.session[BHURUNGE_STATE_KEY]['phase'], 'selection')

    def test_timeout_preserves_choices_and_fills_missing_defaults(self):
        self._create_match()
        state = self.client.session[BHURUNGE_STATE_KEY]
        state['selection_started_at'] = time.time() - SELECTION_SECONDS - 1
        state['selections']['X'].update({
            'multiplier': 4,
            'rotation': 'clockwise',
            'direction': 'right',
        })
        session = self.client.session
        session[BHURUNGE_STATE_KEY] = state
        session.save()

        response = self._post_action({'kind': 'timeout'})
        self.assertEqual(response.status_code, 200, response.content)
        selections = response.json()['state']['selections']
        self.assertEqual(selections['X']['multiplier'], 4)
        self.assertEqual(selections['X']['rotation'], 'clockwise')
        self.assertEqual(selections['X']['direction'], 'right')
        self.assertEqual(selections['X']['angle'], 45)
        self.assertEqual(selections['O']['multiplier'], 1)
        self.assertIn(selections['O']['direction'], ('left', 'straight', 'right'))
        self.assertEqual(
            selections['O']['angle'],
            direction_angle('O', selections['O']['direction']),
        )
        self.assertEqual(response.json()['state']['phase'], 'launch_countdown')

    def test_selection_cannot_be_changed_after_confirmation(self):
        self._create_match()
        for field, value in (
            ('multiplier', 2),
            ('rotation', 'clockwise'),
            ('direction', 'straight'),
        ):
            self.assertEqual(
                self._post_action({
                    'kind': 'update',
                    'player': 'X',
                    'field': field,
                    'value': value,
                }).status_code,
                200,
            )
        self.assertEqual(
            self._post_action({'kind': 'confirm', 'player': 'X'}).status_code,
            200,
        )
        response = self._post_action({
            'kind': 'update',
            'player': 'X',
            'field': 'multiplier',
            'value': 5,
        })
        self.assertEqual(response.status_code, 409)

    def test_timeout_is_rejected_before_deadline(self):
        self._create_match()
        response = self._post_action({'kind': 'timeout'})
        self.assertEqual(response.status_code, 400)

    def test_legacy_character_endpoint_does_not_change_match_avatar(self):
        self._create_match()
        original_state = self.client.session[BHURUNGE_STATE_KEY]
        original_setup = self.client.session['playroom.tictactoe.setup']
        response = self.client.get(
            reverse('games:bhurunge_character_selection'),
            {'edit': '1'},
        )
        self.assertRedirects(response, reverse('games:bhurunge_versus'))
        response = self.client.post(
            reverse('games:bhurunge_character_selection'),
            {'player_slot': 'player2', 'character_id': 'yeti'},
        )
        self.assertRedirects(response, reverse('games:bhurunge_versus'))
        self.assertEqual(
            self.client.session['playroom.tictactoe.setup'],
            original_setup,
        )
        response = self.client.get(reverse('games:bhurunge_versus'))
        self.assertEqual(response.status_code, 200)
        refreshed_state = self.client.session[BHURUNGE_STATE_KEY]
        self.assertEqual(refreshed_state['phase'], 'selection')
        self.assertEqual(refreshed_state, original_state)

    def test_ai_mode_is_not_offered_or_accepted(self):
        response = self.client.post(
            reverse('games:bhurunge_mode_selection'),
            {'mode': 'pvai'},
        )
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'AI play is not enabled.', status_code=400)

    def test_timeout_defaults_keep_existing_values(self):
        finalized = finalize_selections({
            'X': {
                'multiplier': 3,
                'rotation': 'anticlockwise',
                'direction': 'left',
                'confirmed': False,
            },
            'O': {
                'multiplier': None,
                'rotation': None,
                'direction': None,
                'confirmed': False,
            },
        })
        self.assertEqual(finalized['X']['multiplier'], 3)
        self.assertEqual(finalized['X']['rotation'], 'anticlockwise')
        self.assertEqual(finalized['X']['direction'], 'left')
        self.assertEqual(finalized['X']['angle'], 315)
        self.assertEqual(finalized['O']['multiplier'], 1)
        self.assertTrue(valid_player_direction('O', finalized['O']['direction']))

    def test_directions_are_mirrored_toward_the_opponent(self):
        self.assertEqual(
            [direction_angle('X', direction) for direction in ('left', 'straight', 'right')],
            [315, 0, 45],
        )
        self.assertEqual(
            [direction_angle('O', direction) for direction in ('left', 'straight', 'right')],
            [135, 180, 225],
        )
        self.assertTrue(valid_player_direction('X', 'left'))
        self.assertTrue(valid_player_direction('O', 'right'))
        self.assertFalse(valid_player_direction('X', '360'))
        self.assertFalse(valid_player_direction('O', 'up'))

    def test_server_rejects_freeform_aim_angles(self):
        self._create_match()
        for field, value in (('direction', 'up'), ('angle', 180)):
            response = self._post_action({
                'kind': 'update',
                'player': 'X',
                'field': field,
                'value': value,
            })
            self.assertEqual(response.status_code, 400)

    def test_new_state_starts_in_selection_phase(self):
        state = new_bhurunge_state()
        self.assertEqual(state['phase'], 'selection')
        self.assertFalse(selections_complete(state['selections']))

    def test_longest_spin_rule_validates_durations_and_resolves_ties(self):
        self.assertEqual(spin_duration(1), 9)
        self.assertEqual(spin_duration(5), 25)
        self.assertEqual(longest_spin_winner({'X': 10, 'O': 20}), 'O')
        self.assertIsNone(longest_spin_winner({'X': 20, 'O': 20}))
        with self.assertRaises(ValueError):
            spin_duration(True)
        with self.assertRaises(ValueError):
            longest_spin_winner({'X': 10, 'O': 0})
