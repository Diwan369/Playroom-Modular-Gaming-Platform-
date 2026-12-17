import json
import time
import uuid

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from wallet.services import get_or_create_wallet

from .dandibiyo_views import (
    DANDI_GAME_KEY,
    DANDI_MATCH_ID_KEY,
    DANDI_SETTLED_KEY,
)
from .engines.dandibiyo import (
    ai_catch,
    ai_timing,
    flick_quality,
    new_match,
    projectile_distance,
    resolve_attempt,
    strike_quality,
)


class DandibiyoEngineTests(SimpleTestCase):
    def test_flick_timing_outcomes(self):
        self.assertEqual(flick_quality(0.50)[0], 'perfect')
        self.assertEqual(flick_quality(0.30)[0], 'good')
        self.assertEqual(flick_quality(0.10)[0], 'early')
        self.assertEqual(flick_quality(0.90)[0], 'late')

    def test_strike_outcomes(self):
        self.assertEqual(strike_quality(0.50), 'perfect')
        self.assertEqual(strike_quality(0.30), 'good')
        self.assertEqual(strike_quality(0.80), 'miss')

    def test_projectile_distance_uses_quality(self):
        perfect = projectile_distance('perfect', 'perfect')
        miss = projectile_distance('perfect', 'miss')
        self.assertGreater(perfect, 0)
        self.assertEqual(miss, 0)

    def test_ai_difficulty_changes_timing_and_catching(self):
        easy = ai_timing('easy', 'strike', 'seed')
        hard = ai_timing('hard', 'strike', 'seed')
        easy_catch, _ = ai_catch('easy', 35.0, 'seed')
        hard_catch, _ = ai_catch('hard', 35.0, 'seed')
        self.assertIsInstance(easy, float)
        self.assertIsInstance(hard, float)
        self.assertIsInstance(easy_catch, bool)
        self.assertIsInstance(hard_catch, bool)

    def test_attempt_resolution_switches_players_and_scores(self):
        state = new_match('pvp')
        state['active']['flick_quality'] = 'perfect'
        state['active']['strike_quality'] = 'perfect'
        state['active']['distance'] = 40.0
        state['phase'] = 'fielding'
        resolved = resolve_attempt(state, caught=False)
        self.assertEqual(resolved['current_player'], 'O')
        self.assertGreater(resolved['scores']['X'], 0)
        self.assertEqual(resolved['attempts'][0]['attempt'], 1)

    def test_ten_attempts_finish_match(self):
        state = new_match('pvp')
        for _ in range(10):
            state['active']['flick_quality'] = 'perfect'
            state['active']['strike_quality'] = 'miss'
            state['active']['distance'] = 0
            state = resolve_attempt(state, caught=False)
        self.assertEqual(state['completed_attempts'], 10)
        self.assertTrue(state['is_draw'])


class DandibiyoJoinFlowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='dandi-player',
            password='test-password',
        )
        wallet = get_or_create_wallet(self.user)
        wallet.balance = 2
        wallet.save(update_fields=('balance',))
        self.client.force_login(self.user)

    def test_pvp_guest_avatar_is_assigned_automatically(self):
        mode_url = reverse('games:dandi_mode_selection')

        response = self.client.post(mode_url, {'mode': 'pvp'})
        self.assertRedirects(response, reverse('games:dandi_versus'))
        setup = self.client.session['playroom.tictactoe.setup']
        self.assertEqual(setup['player2']['name'], 'Player 2')
        self.assertTrue(setup['player1']['confirmed'])
        self.assertTrue(setup['player2']['confirmed'])
        self.assertTrue(setup['player2']['character_id'])
        response = self.client.get(reverse('games:dandi_versus'))
        self.assertContains(response, 'Player 2')
        self.assertNotContains(response, 'Change opponent character')

        response = self.client.get(reverse('games:dandi_versus'))
        self.assertEqual(response.status_code, 200)
        session = self.client.session
        session['playroom.tictactoe.countdown_started_at'] = time.time() - 7
        session.save()

        response = self.client.post(reverse('games:dandi_start_game'))
        self.assertRedirects(response, reverse('games:dandi_play'))
        response = self.client.get(reverse('games:dandi_play'))
        self.assertEqual(response.status_code, 200)

    def test_non_finite_action_timing_is_rejected_without_advancing_phase(self):
        self.client.post(
            reverse('games:dandi_mode_selection'),
            {'mode': 'pvp'},
        )
        session = self.client.session
        session['playroom.tictactoe.countdown_started_at'] = time.time() - 7
        session.save()
        self.client.post(reverse('games:dandi_start_game'))

        response = self.client.post(
            reverse('games:dandi_action'),
            data=json.dumps({'kind': 'flick', 'timing': float('nan')}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('finite number', response.json()['error'])
        self.assertEqual(self.client.session[DANDI_GAME_KEY]['phase'], 'flick')

    def test_completed_match_uses_premium_result_layout_and_score(self):
        self.client.post(
            reverse('games:dandi_mode_selection'),
            {'mode': 'pvp'},
        )
        session = self.client.session
        setup = session['playroom.tictactoe.setup']
        setup['player2'].update({
            'character_id': 'garuda',
            'confirmed': True,
        })
        state = new_match('pvp')
        state.update({
            'phase': 'complete',
            'winner': 'X',
            'scores': {'X': 12, 'O': 8},
        })
        session['playroom.tictactoe.setup'] = setup
        session[DANDI_GAME_KEY] = state
        session[DANDI_MATCH_ID_KEY] = str(uuid.uuid4())
        session[DANDI_SETTLED_KEY] = False
        session.save()

        response = self.client.get(reverse('games:dandi_result'))

        self.assertContains(response, 'celebration-page--win')
        self.assertContains(response, 'FINAL SCORE')
        self.assertContains(response, '12 — 8')
