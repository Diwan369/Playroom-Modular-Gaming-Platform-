import io
from tempfile import TemporaryDirectory

from PIL import Image
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .validators import MAX_AVATAR_UPLOAD_BYTES, validate_avatar_upload
from games.models import MatchRecord, PublicGame
from wallet.services import credit, debit, get_or_create_wallet

from .models import Avatar, PlayerProfile, TeamMember, TeamSocialLink


User = get_user_model()
TEST_PASSWORD = 'Mango!River8_Opaque'


def make_avatar_upload(image_format='PNG', size=(32, 32)):
    image = Image.new('RGB', size, color=(238, 174, 24))
    image_bytes = io.BytesIO()
    image.save(image_bytes, format=image_format)
    extension, content_type = {
        'GIF': ('gif', 'image/gif'),
        'JPEG': ('jpg', 'image/jpeg'),
        'PNG': ('png', 'image/png'),
        'WEBP': ('webp', 'image/webp'),
    }[image_format]
    return SimpleUploadedFile(
        f'custom-avatar.{extension}',
        image_bytes.getvalue(),
        content_type=content_type,
    )


class AvatarUploadValidationTests(TestCase):
    def test_avatar_upload_size_limit_is_enforced(self):
        oversized_upload = SimpleUploadedFile(
            'oversized.png',
            b'x' * (MAX_AVATAR_UPLOAD_BYTES + 1),
            content_type='image/png',
        )

        with self.assertRaises(ValidationError):
            validate_avatar_upload(oversized_upload)


class AvatarAdminUploadTests(TestCase):
    def test_admin_uploads_and_previews_catalog_avatar_image(self):
        admin_user = User.objects.create_superuser(
            username='avatar-admin',
            email='avatar-admin@example.com',
            password=TEST_PASSWORD,
        )
        self.client.force_login(admin_user)

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse('admin:accounts_avatar_add'),
                    {
                        'slug': 'admin-champion',
                        'name': 'ADMIN CHAMPION',
                        'description': 'Uploaded through Django admin.',
                        'image': make_avatar_upload(),
                        'is_active': 'on',
                        'sort_order': '99',
                        '_save': 'Save',
                    },
                )
                self.assertEqual(response.status_code, 302)

                avatar = Avatar.objects.get(pk='admin-champion')
                self.assertTrue(avatar.image.storage.exists(avatar.image.name))
                self.assertTrue(
                    avatar.image.name.startswith('avatars/catalog/')
                )

                response = self.client.get(
                    reverse(
                        'admin:accounts_avatar_change',
                        args=(avatar.pk,),
                    )
                )
                self.assertContains(response, avatar.image.url)


class AuthenticationFlowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='player01',
            email='player@example.com',
            password=TEST_PASSWORD,
        )
        PlayerProfile.objects.create(
            user=self.user,
            selected_character='lakhey',
        )

    def test_home_redirects_to_login_and_dashboard_requires_authentication(self):
        response = self.client.get(reverse('home'))
        self.assertRedirects(response, reverse('accounts:login'))

        for route_name in ('games:public_games', 'accounts:avatars', 'accounts:about'):
            response = self.client.get(reverse(route_name))
            self.assertEqual(response.status_code, 200)

        response = self.client.get(reverse('accounts:dashboard'))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('accounts:dashboard')}",
            fetch_redirect_response=False,
        )

    def test_public_avatar_page_uses_active_database_catalog(self):
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                avatar = Avatar.objects.create(
                    slug='test-champion',
                    name='TEST CHAMPION',
                    description='Database-managed champion',
                    image=make_avatar_upload(),
                    sort_order=99,
                )

                response = self.client.get(reverse('accounts:avatars'))

                self.assertContains(response, 'TEST CHAMPION')
                self.assertContains(response, 'Database-managed champion')
                self.assertContains(response, avatar.image.url)

                Avatar.objects.filter(slug='test-champion').update(
                    is_active=False
                )
                response = self.client.get(reverse('accounts:avatars'))
                self.assertNotContains(response, 'TEST CHAMPION')

    def test_about_page_uses_database_members_and_social_links(self):
        member = TeamMember.objects.create(
            slug='database-founder',
            name='Database Founder',
            role='Founder',
            introduction='Loaded from the team catalog.',
            sort_order=99,
        )
        TeamSocialLink.objects.create(
            member=member,
            label='Website',
            url='https://example.com/founder',
        )

        response = self.client.get(reverse('accounts:about'))

        self.assertContains(response, 'Database Founder')
        self.assertContains(response, 'Loaded from the team catalog.')
        self.assertContains(response, 'https://example.com/founder')
        self.assertContains(response, '<h2>About us</h2>')
        self.assertNotContains(response, 'aria-controls="about-user"')
        self.assertNotContains(response, 'id="about-user"')
        self.assertNotContains(response, 'role="tablist"')
        self.assertNotContains(response, 'role="tab"')
        self.assertContains(response, '<section id="website-owners">')
        self.assertNotContains(response, 'Sign in to view and edit your account details.')

        TeamMember.objects.filter(slug='database-founder').update(is_active=False)
        response = self.client.get(reverse('accounts:about'))
        self.assertNotContains(response, 'Database Founder')

    def test_about_page_shows_founders_with_portraits_and_short_bios(self):
        response = self.client.get(reverse('accounts:about'))

        self.assertContains(response, 'Diwan Ghimire')
        self.assertContains(response, 'Bibhushan Karki')
        self.assertContains(response, 'Co-Founder | AI/ML Enthusiast')
        self.assertContains(response, 'Co-Founder | Graphic Designer / Video Editor')
        self.assertContains(response, 'Ambition Guru College, Kathmandu')
        self.assertContains(response, 'Bibhushan is a BCA student')
        self.assertContains(response, 'classmate')
        self.assertContains(response, 'student mentor at Unnati')
        self.assertContains(response, 'welcoming web experiences')
        self.assertContains(response, 'engaging web design')
        self.assertContains(response, 'https://www.linkedin.com/in/diwan-ghimire-54963a322/')
        self.assertContains(response, 'https://www.linkedin.com/in/bibhushan-karki-3ba27a32b/')
        self.assertContains(response, 'https://github.com/bibhushan-labs')
        self.assertContains(response, 'images/team/diwan-ghimire.png')
        self.assertContains(response, 'images/team/bibhushan-karki.png')

    def test_authenticated_user_is_redirected_from_login_to_dashboard(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:login'))
        self.assertRedirects(response, reverse('accounts:dashboard'))

    def test_login_shows_personalized_welcome_toast(self):
        self.user.username = 'diwan@example.com'
        self.user.email = 'diwan@example.com'
        self.user.save(update_fields=('username', 'email'))

        response = self.client.post(
            reverse('accounts:login'),
            {
                'username': self.user.username,
                'password': TEST_PASSWORD,
            },
            follow=True,
        )

        self.assertContains(response, 'Welcome back, Diwan.')
        self.assertContains(response, 'message--toast" data-toast-message')
        self.assertNotContains(response, 'Welcome back to PLAYROOM.')

    def test_account_menu_has_profile_theme_and_logout_rows(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:dashboard'))

        self.assertContains(response, 'SIGNED IN AS')
        self.assertContains(response, 'account-menu-profile')
        self.assertContains(response, 'account-menu-theme-label">Theme')
        self.assertContains(response, 'account-menu-theme-toggle')
        self.assertContains(response, 'account-menu-logout')

    def test_dashboard_greeting_and_static_avatar_thumbnails(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:dashboard'))
        content = response.content.decode()

        self.assertContains(
            response,
            f'WELCOME BACK, {self.user.username}',
        )
        self.assertContains(
            response,
            'Are you ready for your next challenge?',
        )
        self.assertNotContains(response, f'Hello, {self.user.username}.')

        navbar_avatar = content.split(
            '<span class="account-avatar"',
            1,
        )[1].split('</span>', 1)[0]
        stats_avatar = content.split(
            '<span class="dashboard-player-avatar"',
            1,
        )[1].split('</span>', 1)[0]
        hero_avatar = content.split(
            '<div class="dashboard-welcome-avatar"',
            1,
        )[1].split('</div>', 1)[0]

        self.assertNotIn('avatar-motion', navbar_avatar)
        self.assertNotIn('avatar-animation-', navbar_avatar)
        self.assertNotIn('avatar-motion', stats_avatar)
        self.assertNotIn('avatar-animation-', stats_avatar)
        self.assertIn('avatar-motion', hero_avatar)
        self.assertNotIn('href=', hero_avatar)
        self.assertNotContains(response, 'data-character-showcase')
        self.assertNotContains(
            response,
            f'href="{reverse("accounts:character_selection")}"',
        )

    def test_dashboard_games_are_rendered_from_active_database_catalog(self):
        self.client.force_login(self.user)
        PublicGame.objects.create(
            slug='database-game',
            name='Database Game',
            eyebrow='DATABASE TEST',
            description='Loaded from the games table.',
            art='DB',
            play_route_name='games:math_mode_selection',
            start_new_match=True,
            sort_order=0,
        )
        PublicGame.objects.filter(pk='sudoku').update(is_active=False)

        response = self.client.get(reverse('accounts:dashboard'))

        self.assertContains(response, '<a class="dashboard-game-card', count=4)
        self.assertContains(response, 'Database Game')
        self.assertContains(response, 'Loaded from the games table.')
        self.assertContains(response, '7 Games Available')
        self.assertContains(
            response,
            f'href="{reverse("games:math_mode_selection")}?new=1"',
        )
        self.assertNotContains(response, 'Sudoku')

    def test_login_accepts_username_or_case_insensitive_email(self):
        for identifier in ('player01', 'PLAYER@EXAMPLE.COM'):
            self.client.logout()
            response = self.client.post(
                reverse('accounts:login'),
                {
                    'username': identifier,
                    'password': TEST_PASSWORD,
                    'remember_me': 'on',
                },
            )
            self.assertRedirects(response, reverse('accounts:dashboard'))
            self.assertTrue(response.wsgi_request.user.is_authenticated)
            self.assertFalse(self.client.session.get_expire_at_browser_close())
        self.user.wallet.refresh_from_db()
        self.assertEqual(self.user.wallet.balance, 50)
        self.assertEqual(
            self.user.wallet.transactions.filter(
                reference='first-login-welcome-bonus'
            ).count(),
            1,
        )
        self.user.playroom_profile.refresh_from_db()
        self.assertEqual(
            self.user.playroom_profile.selected_character,
            'lakhey',
        )

    def test_login_page_shows_all_avatar_choices(self):
        response = self.client.get(reverse('accounts:login'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'checked')
        self.assertNotContains(response, 'data-avatar-upload')
        self.assertNotContains(response, 'data-avatar-animation-choice')
        self.assertContains(response, 'Nepal%20flag.png')
        self.assertContains(response, 'footer-nepal-flag')
        self.assertContains(response, 'data-avatar-preview-echo')
        self.assertContains(response, 'Available Avatars')
        self.assertContains(response, 'Log in to Playroom')
        self.assertNotContains(response, 'Choose your Avatar')
        self.assertContains(response, 'Ready to play?')
        self.assertContains(response, 'Your next game is waiting.')
        self.assertNotContains(response, 'READY WHEN YOU ARE')
        self.assertNotContains(response, 'YOUR NEXT GAME STARTS HERE')
        self.assertNotContains(response, 'Built-in modules')
        for character in Avatar.objects.filter(is_active=True):
            self.assertContains(response, f'value="{character.slug}"')
            self.assertContains(response, character.name)
            self.assertContains(response, character.image.url)
            self.assertContains(response, character.description)

    def test_login_saves_an_explicitly_selected_avatar(self):
        response = self.client.post(
            reverse('accounts:login'),
            {
                'username': 'player01',
                'password': TEST_PASSWORD,
                'selected_character': 'yeti',
            },
        )

        self.assertRedirects(response, reverse('accounts:dashboard'))
        self.user.playroom_profile.refresh_from_db()
        self.assertEqual(
            self.user.playroom_profile.selected_character,
            'yeti',
        )
        self.assertEqual(self.user.playroom_profile.avatar_id, 'yeti')

    def test_invalid_login_does_not_save_avatar_selection(self):
        response = self.client.post(
            reverse('accounts:login'),
            {
                'username': 'player01',
                'password': 'incorrect',
                'selected_character': 'garuda',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.user.playroom_profile.refresh_from_db()
        self.assertEqual(
            self.user.playroom_profile.selected_character,
            'lakhey',
        )
        self.assertFalse(self.user.playroom_profile.custom_avatar)

    def test_invalid_custom_avatar_is_rejected_during_signup(self):
        invalid_uploads = (
            SimpleUploadedFile(
                'not-an-image.png',
                b'not an image',
                content_type='image/png',
            ),
            make_avatar_upload('GIF'),
            make_avatar_upload('PNG', (6001, 1)),
        )
        for upload in invalid_uploads:
            with self.subTest(filename=upload.name):
                response = self.client.post(
                    reverse('accounts:signup'),
                    {
                        'username': 'invalid-upload-player',
                        'email': 'invalid-upload@example.com',
                        'password1': TEST_PASSWORD,
                        'password2': TEST_PASSWORD,
                        'custom_avatar': upload,
                    },
                )

                self.assertEqual(response.status_code, 200)
                self.assertIn('custom_avatar', response.context['form'].errors)
                self.assertFalse(
                    User.objects.filter(username='invalid-upload-player').exists()
                )

    def test_login_defaults_to_browser_session_when_remember_me_is_unchecked(self):
        response = self.client.post(
            reverse('accounts:login'),
            {
                'username': 'player01',
                'password': TEST_PASSWORD,
            },
        )
        self.assertRedirects(response, reverse('accounts:dashboard'))
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_invalid_login_shows_a_generic_error(self):
        response = self.client.post(
            reverse('accounts:login'),
            {'username': 'player01', 'password': 'incorrect'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'The username/email or password is incorrect.')
        self.assertEqual(
            response.content.decode().count('The username/email or password is incorrect.'),
            1,
        )

    def test_signup_creates_user_and_signs_them_in(self):
        response = self.client.post(
            reverse('accounts:signup'),
            {
                'username': 'newplayer',
                'email': 'newplayer@example.com',
                'password1': TEST_PASSWORD,
                'password2': TEST_PASSWORD,
            },
        )
        self.assertRedirects(
            response,
            reverse('accounts:character_selection'),
        )

        user = User.objects.get(username='newplayer')
        self.assertEqual(user.email, 'newplayer@example.com')
        self.assertTrue(user.check_password(TEST_PASSWORD))
        self.assertTrue(response.wsgi_request.user.is_authenticated)
        self.assertEqual(user.wallet.balance, 50)
        self.assertEqual(
            user.wallet.transactions.filter(
                reference='first-login-welcome-bonus'
            ).get().amount,
            50,
        )
        self.assertEqual(
            user.playroom_profile.selected_character,
            '',
        )
        selection_response = self.client.get(
            reverse('accounts:character_selection')
        )
        self.assertEqual(selection_response.status_code, 200)
        self.assertContains(selection_response, 'Choose your character')
        response = self.client.post(
            reverse('accounts:character_selection'),
            {'selected_character': 'lakhey'},
        )
        self.assertRedirects(response, reverse('accounts:dashboard'))
        self.assertContains(
            self.client.get(reverse('accounts:dashboard')),
            'LAKHEY',
        )

    def test_signup_can_create_account_with_custom_avatar(self):
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse('accounts:signup'),
                    {
                        'username': 'customplayer',
                        'email': 'customplayer@example.com',
                        'password1': TEST_PASSWORD,
                        'password2': TEST_PASSWORD,
                        'custom_avatar': make_avatar_upload(),
                    },
                )

                self.assertRedirects(
                    response,
                    reverse('accounts:dashboard'),
                )
                user = User.objects.get(username='customplayer')
                self.assertTrue(user.playroom_profile.custom_avatar)
                self.assertEqual(
                    user.playroom_profile.avatar_animation,
                    'idle',
                )
                self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_signup_can_create_account_with_a_preset_avatar(self):
        response = self.client.post(
            reverse('accounts:signup'),
            {
                'username': 'presetplayer',
                'email': 'presetplayer@example.com',
                'password1': TEST_PASSWORD,
                'password2': TEST_PASSWORD,
                'selected_character': 'yeti',
            },
        )

        self.assertRedirects(response, reverse('accounts:dashboard'))
        profile = User.objects.get(username='presetplayer').playroom_profile
        self.assertEqual(profile.selected_character, 'yeti')
        self.assertFalse(profile.custom_avatar)
        self.assertEqual(profile.avatar_animation, 'idle')

    def test_signup_page_includes_avatar_choices_and_upload(self):
        response = self.client.get(reverse('accounts:signup'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Available Avatars')
        self.assertContains(response, 'Choose your Avatar')
        self.assertNotContains(response, 'Choose a champion or add your own photo.')
        for character in Avatar.objects.filter(is_active=True):
            self.assertContains(response, f'value="{character.slug}"')
            self.assertContains(response, character.name)
            self.assertContains(response, character.description)
        self.assertContains(response, 'data-avatar-upload')
        self.assertContains(response, 'auth-avatar-upload-plus')
        self.assertContains(response, 'Add New Avatar')
        self.assertNotContains(response, 'data-avatar-animation-choice')
        self.assertNotContains(response, 'Power pose')

    def test_signup_rejects_duplicate_username_and_email_case_insensitively(self):
        response = self.client.post(
            reverse('accounts:signup'),
            {
                'username': 'PLAYER01',
                'email': 'PLAYER@EXAMPLE.COM',
                'password1': TEST_PASSWORD,
                'password2': TEST_PASSWORD,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('username', response.context['form'].errors)
        self.assertIn('email', response.context['form'].errors)
        self.assertContains(response, 'aria-invalid="true"')
        self.assertContains(response, 'aria-describedby="username-errors"')
        self.assertEqual(User.objects.count(), 1)

    def test_signup_rejects_mismatched_passwords(self):
        response = self.client.post(
            reverse('accounts:signup'),
            {
                'username': 'newplayer',
                'email': 'newplayer@example.com',
                'password1': TEST_PASSWORD,
                'password2': 'Different!River9',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('password2', response.context['form'].errors)
        self.assertFalse(User.objects.filter(username='newplayer').exists())

    def test_logout_requires_post_and_redirects_to_login(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:logout'))
        self.assertEqual(response.status_code, 405)

        response = self.client.post(reverse('accounts:logout'))
        self.assertRedirects(
            response,
            reverse('accounts:login'),
            fetch_redirect_response=False,
        )
        self.assertNotIn('_auth_user_id', self.client.session)
        response = self.client.get(reverse('accounts:login'))
        self.assertContains(response, 'You have been logged out.')
        self.assertContains(response, 'login-logout-notification')
        content = response.content.decode()
        self.assertLess(
            content.index('New to PLAYROOM?'),
            content.index('You have been logged out.'),
        )

    def test_anonymous_auth_forms_require_csrf_tokens(self):
        csrf_client = Client(enforce_csrf_checks=True)
        forms = (
            (
                'accounts:login',
                {'username': 'player01', 'password': TEST_PASSWORD},
            ),
            (
                'accounts:signup',
                {
                    'username': 'csrf-player',
                    'email': 'csrf-player@example.com',
                    'password1': TEST_PASSWORD,
                    'password2': TEST_PASSWORD,
                },
            ),
            (
                'accounts:password_reset',
                {'email': self.user.email},
            ),
        )
        for route_name, data in forms:
            with self.subTest(route=route_name):
                page = csrf_client.get(reverse(route_name))
                self.assertContains(page, 'name="csrfmiddlewaretoken"')
                response = csrf_client.post(reverse(route_name), data)
                self.assertEqual(response.status_code, 403)

    @override_settings(
        MAILERS={
            'default': {
                'BACKEND': 'django.core.mail.backends.locmem.EmailBackend',
            }
        }
    )
    def test_password_reset_link_sends_instructions_without_revealing_account_status(self):
        response = self.client.get(reverse('accounts:login'))
        self.assertContains(response, reverse('accounts:password_reset'))

        response = self.client.get(reverse('accounts:password_reset'))
        self.assertContains(response, 'name="email"')

        response = self.client.post(
            reverse('accounts:password_reset'),
            {'email': self.user.email},
        )
        self.assertRedirects(response, reverse('accounts:password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('accounts/password-reset/', mail.outbox[0].body)

        response = self.client.post(
            reverse('accounts:password_reset'),
            {'email': 'unknown@example.com'},
        )
        self.assertRedirects(response, reverse('accounts:password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)


class CharacterSelectionFlowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='newplayer',
            email='newplayer@example.com',
            password=TEST_PASSWORD,
        )

    def test_first_login_redirects_to_selection(self):
        response = self.client.post(
            reverse('accounts:login'),
            {'username': 'newplayer', 'password': TEST_PASSWORD},
        )
        self.assertRedirects(
            response,
            reverse('accounts:character_selection'),
        )
        self.assertEqual(
            self.user.playroom_profile.selected_character,
            '',
        )

    def test_selection_page_shows_all_five_character_options(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:character_selection'))

        self.assertEqual(response.status_code, 200)
        for character in Avatar.objects.filter(is_active=True):
            character_id = character.slug
            self.assertContains(response, f'value="{character_id}"')
            self.assertContains(response, character.name)
            self.assertContains(response, character.description)
            self.assertContains(response, character.image.url)

    def test_custom_avatar_and_animation_can_be_updated_independently(self):
        self.client.force_login(self.user)
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse('accounts:character_selection'),
                    {
                        'custom_avatar': make_avatar_upload(),
                        'avatar_animation': 'run',
                    },
                )
                self.assertRedirects(
                    response,
                    reverse('accounts:dashboard'),
                )
                profile = self.user.playroom_profile
                profile.refresh_from_db()
                avatar_name = profile.custom_avatar.name
                self.assertTrue(profile.custom_avatar.storage.exists(avatar_name))
                self.assertEqual(profile.avatar_animation, 'run')
                self.assertEqual(profile.selected_character, '')

                response = self.client.post(
                    reverse('accounts:character_selection'),
                    {'avatar_animation': 'power'},
                )
                self.assertRedirects(
                    response,
                    reverse('accounts:dashboard'),
                )
                profile.refresh_from_db()
                self.assertEqual(profile.custom_avatar.name, avatar_name)
                self.assertTrue(profile.custom_avatar.storage.exists(avatar_name))
                self.assertEqual(profile.avatar_animation, 'power')

                response = self.client.post(
                    reverse('accounts:character_selection'),
                    {
                        'selected_character': 'yeti',
                        'avatar_animation': 'idle',
                    },
                )
                self.assertRedirects(
                    response,
                    reverse('accounts:dashboard'),
                )
                profile.refresh_from_db()
                self.assertEqual(profile.selected_character, 'yeti')
                self.assertFalse(profile.custom_avatar)
                self.assertFalse(profile.custom_avatar.storage.exists(avatar_name))

    def test_character_selection_requires_authentication(self):
        response = self.client.get(reverse('accounts:character_selection'))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('accounts:character_selection')}",
            fetch_redirect_response=False,
        )

        response = self.client.post(
            reverse('accounts:character_selection'),
            {'selected_character': 'lakhey'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(PlayerProfile.objects.exists())

    def test_character_selection_requires_csrf(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        response = csrf_client.post(
            reverse('accounts:character_selection'),
            {'selected_character': 'lakhey'},
        )
        self.assertEqual(response.status_code, 403)

    def test_unknown_character_id_is_rejected(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('accounts:character_selection'),
            {'selected_character': 'unknown'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            'selected_character',
            response.context['form'].errors,
        )
        self.assertEqual(
            self.user.playroom_profile.selected_character,
            '',
        )

    def _select_character_and_assert_dashboard(self, character_id):
        character = Avatar.objects.get(pk=character_id)
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('accounts:character_selection'),
            {'selected_character': character_id},
        )

        self.assertRedirects(response, reverse('accounts:dashboard'))
        self.user.playroom_profile.refresh_from_db()
        self.assertEqual(
            self.user.playroom_profile.selected_character,
            character_id,
        )

        dashboard_response = self.client.get(
            reverse('accounts:dashboard')
        )
        self.assertContains(dashboard_response, character.name)
        self.assertContains(
            dashboard_response,
            character.description,
        )
        self.assertContains(dashboard_response, character.image.url)

    def test_select_lakhey(self):
        self._select_character_and_assert_dashboard('lakhey')

    def test_select_garuda(self):
        self._select_character_and_assert_dashboard('garuda')

    def test_select_yeti(self):
        self._select_character_and_assert_dashboard('yeti')

    def test_select_ranke_bhoot(self):
        self._select_character_and_assert_dashboard('ranke_bhoot')

    def test_select_bir_biraha(self):
        self._select_character_and_assert_dashboard('bir_biraha')

    def test_returning_user_login_goes_directly_to_dashboard(self):
        PlayerProfile.objects.create(
            user=self.user,
            selected_character='garuda',
        )
        response = self.client.post(
            reverse('accounts:login'),
            {'username': 'newplayer', 'password': TEST_PASSWORD},
        )
        self.assertRedirects(response, reverse('accounts:dashboard'))

    def test_selected_user_logs_out_and_returns_to_dashboard(self):
        PlayerProfile.objects.create(
            user=self.user,
            selected_character='yeti',
        )
        self.client.force_login(self.user)
        response = self.client.post(reverse('accounts:logout'))
        self.assertRedirects(
            response,
            reverse('accounts:login'),
            fetch_redirect_response=False,
        )

        response = self.client.post(
            reverse('accounts:login'),
            {'username': 'newplayer', 'password': TEST_PASSWORD},
        )
        self.assertRedirects(response, reverse('accounts:dashboard'))

    def test_dashboard_sends_unselected_user_to_selection(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:dashboard'))
        self.assertRedirects(
            response,
            reverse('accounts:character_selection'),
        )

    def test_dashboard_account_menu_keeps_profile_destination(self):
        PlayerProfile.objects.create(
            user=self.user,
            selected_character='yeti',
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse('accounts:dashboard'))
        content = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'data-character-showcase')
        self.assertContains(response, 'YETI')
        self.assertContains(response, 'The Mountain Legend')
        self.assertContains(
            response,
            f'href="{reverse("accounts:profile")}"',
        )
        self.assertEqual(
            content.count(f'href="{reverse("accounts:about")}#about-user"'),
            0,
        )
        self.assertContains(response, '<span>Profile</span>')
        self.assertEqual(
            content.count(f'href="{reverse("accounts:profile")}"'),
            1,
        )
        self.assertEqual(
            content.count(f'href="{reverse("accounts:dashboard")}"'),
            1,
        )
        self.assertNotContains(
            response,
            f'href="{reverse("leaderboard:index")}"',
        )

    def test_primary_navigation_pages_are_available_to_signed_in_players(self):
        PlayerProfile.objects.update_or_create(
            user=self.user,
            defaults={'selected_character': 'lakhey'},
        )
        self.client.force_login(self.user)
        pages = (
            (reverse('games:library'), 'Games Library'),
            (
                reverse('accounts:dashboard'),
                'Are you ready for your next challenge?',
            ),
            (reverse('games:tournaments'), 'Tournaments'),
            (reverse('accounts:history'), 'Match History'),
            (reverse('accounts:about'), 'About us'),
        )

        for url, page_heading in pages:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, page_heading)
                for label in (
                    'Games Library',
                    'Dashboard',
                    'Tournaments',
                    'History',
                    'About',
                ):
                    self.assertContains(response, label)

        response = self.client.get(reverse('accounts:dashboard'))
        navigation = response.content.decode().split(
            '<nav class="primary-navigation"',
            1,
        )[1].split('</nav>', 1)[0]
        ordered_labels = (
            'Dashboard',
            'Games Library',
            'Tournaments',
            'History',
            'About',
        )
        positions = [navigation.index(f'>{label}</a>') for label in ordered_labels]
        self.assertEqual(positions, sorted(positions))

    def test_history_page_renders_completed_match_details(self):
        MatchRecord.objects.create(
            user=self.user,
            game_slug=MatchRecord.Game.TIC_TAC_TOE,
            opponent_name='Local Opponent',
            player_character='lakhey',
            opponent_character='yeti',
            result=MatchRecord.Result.WIN,
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse('accounts:history'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Tic-Tac-Toe')
        self.assertContains(response, 'Win')
        self.assertContains(response, 'Local Opponent')
        self.assertContains(response, '+0 earned')
        self.assertContains(response, 'Final-board image unavailable for this older match.')
        self.assertNotContains(response, 'View final board')
        self.assertNotContains(response, 'RECORDED COMPLETION')
        self.assertContains(response, 'name="game"')
        self.assertContains(response, 'All matches')

    def test_history_game_filter_limits_matches_and_preserves_overall_summary(self):
        MatchRecord.objects.create(
            user=self.user,
            game_slug=MatchRecord.Game.TIC_TAC_TOE,
            opponent_name='Tic-Tac-Toe Opponent',
            player_character='lakhey',
            opponent_character='yeti',
            result=MatchRecord.Result.WIN,
        )
        MatchRecord.objects.create(
            user=self.user,
            game_slug=MatchRecord.Game.MATH_BATTLE,
            opponent_name='Math Battle Opponent',
            player_character='lakhey',
            opponent_character='yeti',
            result=MatchRecord.Result.LOSS,
        )
        self.client.force_login(self.user)

        response = self.client.get(
            reverse('accounts:history'),
            {'game': MatchRecord.Game.MATH_BATTLE},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Math Battle Opponent')
        self.assertNotContains(response, 'Tic-Tac-Toe Opponent')
        self.assertEqual(response.context['counts']['total'], 2)
        self.assertEqual(response.context['filtered_count'], 1)
        self.assertEqual(
            response.context['selected_game'],
            MatchRecord.Game.MATH_BATTLE,
        )

    def test_history_paginates_all_matches(self):
        for index in range(21):
            MatchRecord.objects.create(
                user=self.user,
                game_slug=MatchRecord.Game.TIC_TAC_TOE,
                opponent_name=f'Opponent {index}',
                player_character='lakhey',
                opponent_character='yeti',
                result=MatchRecord.Result.WIN,
            )
        self.client.force_login(self.user)

        response = self.client.get(
            reverse('accounts:history'),
            {'game': 'all', 'page': 2},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['page_obj'].number, 2)
        self.assertEqual(len(response.context['matches']), 1)
        self.assertContains(response, 'Page 2 of 2')

    def test_changing_character_persists_after_dashboard_refresh(self):
        PlayerProfile.objects.create(
            user=self.user,
            selected_character='lakhey',
        )
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('accounts:character_selection'),
            {'selected_character': 'yeti'},
        )
        self.assertRedirects(response, reverse('accounts:dashboard'))

        dashboard_response = self.client.get(
            reverse('accounts:dashboard')
        )
        self.assertContains(dashboard_response, 'YETI')
        self.assertContains(
            dashboard_response,
            Avatar.objects.get(pk='yeti').image.url,
        )
        self.user.playroom_profile.refresh_from_db()
        self.assertEqual(
            self.user.playroom_profile.selected_character,
            'yeti',
        )

    def test_submission_cannot_change_another_users_character(self):
        other_user = User.objects.create_user(
            username='otherplayer',
            email='other@example.com',
            password=TEST_PASSWORD,
        )
        other_profile = PlayerProfile.objects.create(
            user=other_user,
            selected_character='garuda',
        )
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('accounts:character_selection'),
            {
                'selected_character': 'yeti',
                'user_id': other_user.pk,
            },
        )

        self.assertRedirects(response, reverse('accounts:dashboard'))
        other_profile.refresh_from_db()
        self.assertEqual(other_profile.selected_character, 'garuda')


class PlayerProfilePageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='profile-player',
            email='profile@example.com',
            password=TEST_PASSWORD,
        )
        self.profile = PlayerProfile.objects.create(
            user=self.user,
            selected_character='lakhey',
        )
        self.client.force_login(self.user)

    def test_profile_shows_empty_statistics_and_match_history_state(self):
        response = self.client.get(reverse('accounts:profile'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Player Profile')
        self.assertContains(response, 'Total Games Played')
        self.assertContains(response, '0.0%')
        self.assertContains(response, 'Your first match is waiting')
        self.assertEqual(response.context['stats']['games_played'], 0)
        self.assertEqual(response.context['stats']['coins_balance'], 0)

    def test_profile_aggregates_match_results_and_wallet_ledger(self):
        match = MatchRecord.objects.create(
            user=self.user,
            game_slug=MatchRecord.Game.TIC_TAC_TOE,
            opponent_name='Local Opponent',
            player_character='garuda',
            opponent_character='yeti',
            result=MatchRecord.Result.WIN,
        )
        MatchRecord.objects.create(
            user=self.user,
            game_slug=MatchRecord.Game.TIC_TAC_TOE,
            opponent_name='Player Two',
            player_character='lakhey',
            opponent_character='bir_biraha',
            result=MatchRecord.Result.LOSS,
        )
        MatchRecord.objects.create(
            user=self.user,
            game_slug=MatchRecord.Game.TIC_TAC_TOE,
            opponent_name='Player Three',
            player_character='ranke_bhoot',
            opponent_character='garuda',
            result=MatchRecord.Result.DRAW,
        )
        credit(self.user, 50, 'First-login welcome bonus', reference='welcome')
        credit(self.user, 12, 'Match credit', match_record=match)
        debit(self.user, 3, 'Match debit', match_record=match)

        response = self.client.get(reverse('accounts:profile'))

        stats = response.context['stats']
        self.assertEqual(stats['games_played'], 3)
        self.assertEqual(stats['wins'], 1)
        self.assertEqual(stats['losses'], 1)
        self.assertEqual(stats['draws'], 1)
        self.assertEqual(stats['win_rate'], 33.3)
        self.assertEqual(stats['coins_balance'], 59)
        self.assertEqual(stats['coins_earned'], 62)
        self.assertEqual(stats['coins_lost'], 3)
        displayed_match = next(
            item for item in response.context['matches'] if item.pk == match.pk
        )
        self.assertEqual(displayed_match.player_character_info.slug, 'garuda')
        self.assertEqual(displayed_match.coins_earned, 12)
        self.assertEqual(displayed_match.coins_lost, 3)
        self.assertContains(response, 'Local Opponent')

    def test_profile_character_change_does_not_change_match_snapshots_or_balance(self):
        match = MatchRecord.objects.create(
            user=self.user,
            game_slug=MatchRecord.Game.TIC_TAC_TOE,
            opponent_name='Local Opponent',
            player_character='lakhey',
            opponent_character='yeti',
            result=MatchRecord.Result.WIN,
        )
        wallet = get_or_create_wallet(self.user)
        response = self.client.post(
            reverse('accounts:profile'),
            {'selected_character': 'garuda', 'balance': '999999'},
        )

        self.assertRedirects(response, reverse('accounts:profile'))
        self.profile.refresh_from_db()
        match.refresh_from_db()
        wallet.refresh_from_db()
        self.assertEqual(self.profile.selected_character, 'garuda')
        self.assertEqual(match.player_character, 'lakhey')
        self.assertEqual(wallet.balance, 0)

    def test_profile_accepts_custom_avatar_without_a_preset_selection(self):
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse('accounts:profile'),
                    {
                        'custom_avatar': make_avatar_upload(),
                        'avatar_animation': 'power',
                    },
                )

                self.assertRedirects(
                    response,
                    reverse('accounts:profile'),
                )
                self.profile.refresh_from_db()
                self.assertTrue(self.profile.custom_avatar)
                self.assertEqual(self.profile.selected_character, '')
                self.assertEqual(self.profile.avatar_animation, 'power')

    def test_profile_rejects_an_invalid_character(self):
        response = self.client.post(
            reverse('accounts:profile'),
            {'selected_character': 'not-a-character'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('selected_character', response.context['form'].errors)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.selected_character, 'lakhey')

    def test_profile_requires_authentication(self):
        self.client.logout()

        response = self.client.get(reverse('accounts:profile'))

        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('accounts:profile')}",
            fetch_redirect_response=False,
        )


class AboutUserDetailsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='about-player',
            email='about@example.com',
            password=TEST_PASSWORD,
        )
        self.client.force_login(self.user)

    def test_about_user_section_shows_editable_details_and_csrf_token(self):
        response = self.client.get(reverse('accounts:about'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'About User')
        self.assertContains(response, 'Player Profile')
        self.assertNotContains(response, 'Gaming Statistics')
        self.assertNotContains(response, 'Sudoku Progress')
        self.assertContains(response, 'Recent Matches')
        self.assertContains(response, 'Leadership')
        self.assertContains(response, 'Your PlayCoins rank')
        self.assertContains(response, 'View PlayCoins leaderboard')
        self.assertContains(
            response,
            '<details class="profile-character-editor about-leadership-editor">',
        )
        self.assertContains(
            response,
            '<details class="profile-character-editor about-match-history-editor">',
        )
        self.assertNotContains(response, 'id="leaderboard-title"')
        self.assertNotContains(response, 'leaderboard-navigation')
        self.assertNotContains(response, 'leaderboard-table')
        self.assertLess(
            response.content.index(b'class="profile-character-editor about-leadership-editor"'),
            response.content.index(b'class="profile-character-editor about-match-history-editor"'),
        )
        self.assertIsNone(response.context['current_rank'])
        self.assertEqual(response.context['current_balance'], 0)
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="first_name"')
        self.assertContains(response, 'name="last_name"')
        self.assertContains(response, 'name="email"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')

    def test_about_user_section_updates_account_details(self):
        response = self.client.post(
            reverse('accounts:about'),
            {
                'username': 'updated-player',
                'first_name': 'Updated',
                'last_name': 'Player',
                'email': 'updated@example.com',
            },
        )

        self.assertRedirects(
            response,
            f"{reverse('accounts:about')}#about-user",
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'updated-player')
        self.assertEqual(self.user.first_name, 'Updated')
        self.assertEqual(self.user.last_name, 'Player')
        self.assertEqual(self.user.email, 'updated@example.com')

    def test_about_user_section_updates_avatar(self):
        profile = PlayerProfile.objects.create(
            user=self.user,
            selected_character='lakhey',
            avatar_animation='run',
        )
        response = self.client.post(
            reverse('accounts:about'),
            {
                'form_kind': 'avatar',
                'selected_character': 'garuda',
            },
        )

        self.assertRedirects(
            response,
            f"{reverse('accounts:about')}#about-user",
        )
        self.assertEqual(
            PlayerProfile.objects.get(user=self.user).selected_character,
            'garuda',
        )
        profile.refresh_from_db()
        self.assertEqual(profile.avatar_animation, 'run')

    def test_about_hides_animation_picker_but_profile_keeps_it(self):
        about_response = self.client.get(reverse('accounts:about'))
        profile_response = self.client.get(reverse('accounts:profile'))

        self.assertNotContains(about_response, 'avatar-animation-picker')
        self.assertContains(profile_response, 'avatar-animation-picker')

    def test_about_user_section_shows_only_five_premium_match_overviews(self):
        for index in range(6):
            MatchRecord.objects.create(
                user=self.user,
                game_slug=MatchRecord.Game.TIC_TAC_TOE,
                opponent_name=f'Opponent {index}',
                player_character='lakhey',
                opponent_character='garuda',
                result=MatchRecord.Result.WIN,
            )

        response = self.client.get(reverse('accounts:about'))

        self.assertEqual(len(response.context['matches']), 5)
        self.assertContains(
            response,
            'class="profile-match-overview-card"',
            count=5,
        )
        self.assertNotContains(response, 'profile-match-list')

    def test_about_user_section_rejects_duplicate_username_and_email(self):
        User.objects.create_user(
            username='taken-player',
            email='taken@example.com',
            password=TEST_PASSWORD,
        )

        response = self.client.post(
            reverse('accounts:about'),
            {
                'username': 'TAKEN-PLAYER',
                'first_name': 'Updated',
                'last_name': 'Player',
                'email': 'TAKEN@example.com',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFormError(
            response.context['user_form'],
            'username',
            'This username is already taken.',
        )
        self.assertFormError(
            response.context['user_form'],
            'email',
            'An account with this email already exists.',
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'about-player')
        self.assertEqual(self.user.email, 'about@example.com')

    def test_guest_cannot_post_account_details(self):
        self.client.logout()

        response = self.client.post(
            reverse('accounts:about'),
            {
                'username': 'changed-player',
                'first_name': 'Changed',
                'last_name': 'Player',
                'email': 'changed@example.com',
            },
        )

        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('accounts:about')}",
            fetch_redirect_response=False,
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'about-player')


class StaffAdminAccessTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='admin-access-player',
            email='admin-access@example.com',
            password=TEST_PASSWORD,
        )

    def test_staff_only_sees_admin_panel_shortcut(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('accounts:about'))
        self.assertNotContains(response, reverse('admin:index'))

        self.user.is_staff = True
        self.user.save(update_fields=('is_staff',))
        response = self.client.get(reverse('accounts:about'))
        self.assertContains(response, reverse('admin:index'))

    def test_superuser_can_open_user_admin_to_add_staff(self):
        self.user.is_staff = True
        self.user.is_superuser = True
        self.user.save(update_fields=('is_staff', 'is_superuser'))
        self.client.force_login(self.user)

        response = self.client.get(reverse('admin:auth_user_add'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Add user')

    def test_non_staff_cannot_open_admin_site(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('admin:index'))

        self.assertEqual(response.status_code, 302)
