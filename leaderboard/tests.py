import io
from tempfile import TemporaryDirectory

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Avatar, PlayerProfile
from games.models import MatchRecord
from leaderboard.services import get_coin_leadership_summary
from wallet.services import credit


class PlayCoinsLeaderboardTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.current_user = user_model.objects.create_user(
            username='current-player',
            password='test-password',
        )
        PlayerProfile.objects.create(
            user=self.current_user,
            selected_character='lakhey',
        )
        self.client.force_login(self.current_user)

    def create_player(self, username, character, balance):
        user_model = get_user_model()
        user = user_model.objects.create_user(
            username=username,
            password='test-password',
        )
        PlayerProfile.objects.create(
            user=user,
            selected_character=character,
        )
        if balance:
            credit(user, balance, 'Leaderboard test credit')
        return user

    def create_match(self, user, game_slug, result, coins_earned):
        match = MatchRecord.objects.create(
            user=user,
            game_slug=game_slug,
            opponent_name='Leaderboard Opponent',
            player_character='lakhey',
            opponent_character='yeti',
            result=result,
        )
        if coins_earned:
            credit(
                user,
                coins_earned,
                'Leaderboard match reward',
                match_record=match,
            )
        return match

    def test_leaderboard_orders_wallet_balances_and_uses_competition_ranks(self):
        self.create_player('highest-player', 'yeti', 250)
        self.create_player('tied-player-a', 'garuda', 100)
        self.create_player('tied-player-b', 'bir_biraha', 100)
        credit(self.current_user, 100, 'Leaderboard test credit')

        response = self.client.get(reverse('games:tournaments'))

        self.assertEqual(response.status_code, 200)
        profiles = response.context['profiles']
        self.assertEqual(
            [profile.user.username for profile in profiles],
            [
                'highest-player',
                'current-player',
                'tied-player-a',
                'tied-player-b',
            ],
        )
        ranks = {profile.user.username: profile.rank for profile in profiles}
        self.assertEqual(
            ranks,
            {
                'highest-player': 1,
                'current-player': 2,
                'tied-player-a': 2,
                'tied-player-b': 2,
            },
        )
        self.assertEqual(response.context['current_rank'], 2)

    def test_leaderboard_uses_permanent_profile_character(self):
        MatchRecord.objects.create(
            user=self.current_user,
            game_slug=MatchRecord.Game.TIC_TAC_TOE,
            opponent_name='Local Opponent',
            player_character='garuda',
            opponent_character='yeti',
            result=MatchRecord.Result.WIN,
        )

        response = self.client.get(reverse('games:tournaments'))

        current = next(
            profile
            for profile in response.context['profiles']
            if profile.user_id == self.current_user.pk
        )
        self.assertEqual(current.character.slug, 'lakhey')
        self.assertContains(response, Avatar.objects.get(pk='lakhey').image.url)
        self.assertNotContains(
            response,
            Avatar.objects.get(pk='garuda').image.url,
        )

    def test_leaderboard_renders_custom_avatar_profiles(self):
        image_bytes = io.BytesIO()
        Image.new('RGB', (32, 32), color=(238, 174, 24)).save(
            image_bytes,
            format='PNG',
        )
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                profile = self.current_user.playroom_profile
                profile.selected_character = ''
                profile.custom_avatar = SimpleUploadedFile(
                    'custom-avatar.png',
                    image_bytes.getvalue(),
                    content_type='image/png',
                )
                profile.avatar_animation = 'power'
                profile.save()

                response = self.client.get(reverse('games:tournaments'))

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, profile.custom_avatar.url)
                self.assertContains(response, 'avatar-animation-power')
                self.assertIsNone(response.context['profiles'][0].character)

    def test_missing_character_profiles_are_not_ranked(self):
        self.current_user.playroom_profile.selected_character = ''
        self.current_user.playroom_profile.save(update_fields=['avatar'])
        self.create_player('unselected-player', '', 999)

        response = self.client.get(reverse('games:tournaments'))

        self.assertNotContains(response, 'unselected-player')
        self.assertIsNone(response.context['current_rank'])

    def test_balance_change_immediately_updates_rank(self):
        self.create_player('highest-player', 'yeti', 250)

        credit(self.current_user, 500, 'Leaderboard test credit')
        response = self.client.get(reverse('games:tournaments'))

        self.assertEqual(response.context['current_rank'], 1)
        self.assertEqual(response.context['current_balance'], 500)

    def test_coin_leadership_summary_uses_current_wallet_rank(self):
        self.create_player('higher-player', 'yeti', 100)

        summary = get_coin_leadership_summary(self.current_user)

        self.assertEqual(summary, {'current_rank': 2, 'current_balance': 0})

    def test_game_leaderboards_rank_match_linked_coins_then_wins(self):
        coin_leader = self.create_player('coin-leader', 'garuda', 0)
        wins_leader = self.create_player('wins-leader', 'yeti', 0)
        self.create_match(
            self.current_user,
            MatchRecord.Game.TIC_TAC_TOE,
            MatchRecord.Result.WIN,
            5,
        )
        self.create_match(
            self.current_user,
            MatchRecord.Game.TIC_TAC_TOE,
            MatchRecord.Result.WIN,
            5,
        )
        self.create_match(
            coin_leader,
            MatchRecord.Game.TIC_TAC_TOE,
            MatchRecord.Result.LOSS,
            15,
        )
        self.create_match(
            wins_leader,
            MatchRecord.Game.TIC_TAC_TOE,
            MatchRecord.Result.WIN,
            10,
        )
        credit(coin_leader, 100, 'Unrelated wallet credit')

        response = self.client.get(reverse('games:tournaments'))
        board = next(
            board
            for board in response.context['game_leaderboards']
            if board['slug'] == MatchRecord.Game.TIC_TAC_TOE
        )

        self.assertEqual(
            [profile.user.username for profile in board['profiles']],
            ['coin-leader', 'current-player', 'wins-leader'],
        )
        self.assertEqual(
            [profile.rank for profile in board['profiles']],
            [1, 2, 3],
        )
        self.assertEqual(board['current_rank'], 2)
        self.assertEqual(board['current_coins'], 10)
        self.assertEqual(board['profiles'][1].wins, 2)
        self.assertEqual(board['profiles'][1].matches_played, 2)

    def test_tournaments_page_includes_the_leaderboard_section(self):
        response = self.client.get(reverse('games:tournaments'))
        content = response.content.decode()

        self.assertContains(response, 'id="tournaments-title"')
        self.assertContains(response, 'tournament-page-shell')
        self.assertContains(response, 'id="leaderboard"')
        self.assertContains(response, 'aria-controls="tournaments"')
        self.assertContains(response, 'aria-controls="leaderboard"')
        self.assertContains(response, 'Overall PlayCoins')
        self.assertContains(response, 'PlayCoins earned in each game')
        self.assertContains(response, 'Tic-Tac-Toe')
        self.assertContains(response, 'current-player')
        self.assertLess(
            content.index('class="section-navigation tournament-navigation"'),
            content.index('id="tournaments"'),
        )
        self.assertLess(
            content.index('id="tournaments"'),
            content.index('id="tournaments-title"'),
        )
        self.assertLess(
            content.index('id="tournaments-title"'),
            content.index('class="tournament-grid"'),
        )
        self.assertLess(
            content.index('id="tournaments"'),
            content.index('id="leaderboard"'),
        )

    def test_leaderboard_requires_login_and_only_accepts_get(self):
        self.client.logout()
        response = self.client.get(reverse('leaderboard:index'))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('leaderboard:index')}",
            fetch_redirect_response=False,
        )

        self.client.force_login(self.current_user)
        response = self.client.get(reverse('leaderboard:index'))
        self.assertRedirects(
            response,
            f"{reverse('games:tournaments')}#leaderboard",
        )

        response = self.client.post(
            reverse('leaderboard:index'),
            {'balance': '999999'},
        )
        self.assertEqual(response.status_code, 405)
