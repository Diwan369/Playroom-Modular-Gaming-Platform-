from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError

from .models import AVATAR_ANIMATION_CHOICES, Avatar, PlayerProfile
from .validators import validate_avatar_upload


User = get_user_model()


class AvatarChoiceFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        avatar_choices = [
            (avatar.slug, avatar.name)
            for avatar in Avatar.objects.filter(is_active=True)
        ]
        self.fields['selected_character'].choices = [('', '---------'), *avatar_choices]


class LoginForm(AvatarChoiceFormMixin, AuthenticationForm):
    username = forms.CharField(
        label='Username or email',
        widget=forms.TextInput(
            attrs={
                'class': 'form-control',
                'autocomplete': 'username',
                'autofocus': True,
                'aria-describedby': 'username-errors',
            }
        ),
    )
    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': 'form-control',
                'autocomplete': 'current-password',
                'aria-describedby': 'password-errors',
            }
        ),
    )
    selected_character = forms.ChoiceField(
        choices=(),
        required=False,
        initial='',
        widget=forms.RadioSelect,
    )
    remember_me = forms.BooleanField(
        required=False,
        label='Remember me',
        widget=forms.CheckboxInput(attrs={'class': 'checkbox-input'}),
    )
    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'The username/email or password is incorrect.',
    }

    def clean(self):
        username = self.cleaned_data.get('username')
        if username and '@' in username:
            matches = list(
                User._default_manager.filter(email__iexact=username)
                .values_list(User.USERNAME_FIELD, flat=True)[:2]
            )
            if len(matches) == 1:
                self.cleaned_data['username'] = matches[0]

        return super().clean()


class RegistrationForm(AvatarChoiceFormMixin, UserCreationForm):
    selected_character = forms.ChoiceField(
        choices=(),
        required=False,
        widget=forms.RadioSelect,
    )
    custom_avatar = forms.ImageField(
        required=False,
        validators=[validate_avatar_upload],
        widget=forms.FileInput(
            attrs={
                'accept': 'image/png,image/jpeg,image/webp',
                'aria-label': 'Upload a profile avatar photo',
                'data-avatar-upload': '',
            }
        ),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(
            attrs={
                'class': 'form-control',
                'autocomplete': 'email',
                'placeholder': 'you@example.com',
                'aria-describedby': 'email-errors',
            }
        )
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update(
            {
                'class': 'form-control',
                'autocomplete': 'username',
                'aria-describedby': 'username-errors',
            }
        )
        self.fields['password1'].widget.attrs.update(
            {
                'class': 'form-control',
                'autocomplete': 'new-password',
                'aria-describedby': 'password1-help password1-errors',
            }
        )
        self.fields['password2'].widget.attrs.update(
            {
                'class': 'form-control',
                'autocomplete': 'new-password',
                'aria-describedby': 'password2-errors',
            }
        )

    def clean_username(self):
        username = self.cleaned_data['username']
        if User._default_manager.filter(username__iexact=username).exists():
            raise ValidationError('This username is already taken.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email']
        if User._default_manager.filter(email__iexact=email).exists():
            raise ValidationError('An account with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
        return user


class UserDetailsForm(forms.ModelForm):
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(
            attrs={
                'class': 'form-control',
                'autocomplete': 'email',
            }
        ),
    )

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')
        widgets = {
            'username': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'autocomplete': 'username',
                }
            ),
            'first_name': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'autocomplete': 'given-name',
                }
            ),
            'last_name': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'autocomplete': 'family-name',
                }
            ),
        }

    def clean_username(self):
        username = self.cleaned_data['username']
        if (
            User._default_manager.filter(username__iexact=username)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise ValidationError('This username is already taken.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email']
        if (
            User._default_manager.filter(email__iexact=email)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise ValidationError('An account with this email already exists.')
        return email


class CharacterSelectionForm(AvatarChoiceFormMixin, forms.ModelForm):
    selected_character = forms.ChoiceField(
        choices=(),
        required=False,
        widget=forms.RadioSelect,
    )
    custom_avatar = forms.ImageField(
        required=False,
        validators=[validate_avatar_upload],
        widget=forms.FileInput(
            attrs={
                'accept': 'image/png,image/jpeg,image/webp',
                'data-avatar-upload': '',
            }
        ),
    )
    avatar_animation = forms.ChoiceField(
        choices=AVATAR_ANIMATION_CHOICES,
        required=False,
        widget=forms.RadioSelect,
    )

    class Meta:
        model = PlayerProfile
        fields = ('custom_avatar', 'avatar_animation')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound and self.instance.pk:
            self.initial.setdefault(
                'selected_character',
                self.instance.selected_character,
            )

    def clean(self):
        cleaned_data = super().clean()
        if (
            not cleaned_data.get('avatar_animation')
            and 'avatar_animation' not in self.errors
        ):
            cleaned_data['avatar_animation'] = (
                self.instance.avatar_animation or 'idle'
            )
        if (
            not cleaned_data.get('selected_character')
            and not cleaned_data.get('custom_avatar')
            and not self.instance.custom_avatar
        ):
            self.add_error(
                'selected_character',
                'Choose a preset avatar or upload your own picture.',
            )
        return cleaned_data

    def save(self, commit=True):
        previous_avatar = self.instance.custom_avatar
        previous_avatar_name = previous_avatar.name
        profile = super().save(commit=False)
        custom_avatar = self.cleaned_data.get('custom_avatar')
        selected_character = self.cleaned_data.get('selected_character')

        if 'custom_avatar' in self.changed_data and custom_avatar:
            profile.selected_character = ''
        elif selected_character:
            profile.selected_character = selected_character
            profile.custom_avatar = None

        if commit:
            profile.save()
            self.save_m2m()
            if (
                previous_avatar_name
                and previous_avatar_name != profile.custom_avatar.name
            ):
                custom_avatar = self.cleaned_data.get('custom_avatar')
                for avatar_file in (previous_avatar, custom_avatar):
                    if avatar_file and not avatar_file.closed:
                        avatar_file.close()
                previous_avatar.storage.delete(previous_avatar_name)

        return profile
