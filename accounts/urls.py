from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from .views import (
    PlayroomLoginView,
    PlayroomLogoutView,
    RegistrationView,
    about,
    public_avatars,
    character_selection,
    dashboard,
    history,
    profile,
)

app_name = 'accounts'

urlpatterns = [
    path('avatars/', public_avatars, name='avatars'),
    path('about/', about, name='about'),
    path('login/', PlayroomLoginView.as_view(), name='login'),
    path('signup/', RegistrationView.as_view(), name='signup'),
    path('logout/', PlayroomLogoutView.as_view(), name='logout'),
    path('dashboard/', dashboard, name='dashboard'),
    path('profile/', profile, name='profile'),
    path('history/', history, name='history'),
    path(
        'character-selection/',
        character_selection,
        name='character_selection',
    ),
    path(
        'password-reset/',
        auth_views.PasswordResetView.as_view(
            template_name='accounts/password_reset_form.html',
            email_template_name='accounts/password_reset_email.txt',
            subject_template_name='accounts/password_reset_subject.txt',
            success_url=reverse_lazy('accounts:password_reset_done'),
        ),
        name='password_reset',
    ),
    path(
        'password-reset/done/',
        auth_views.PasswordResetDoneView.as_view(
            template_name='accounts/password_reset_done.html',
        ),
        name='password_reset_done',
    ),
    path(
        'password-reset/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(
            template_name='accounts/password_reset_confirm.html',
            success_url=reverse_lazy('accounts:password_reset_complete'),
        ),
        name='password_reset_confirm',
    ),
    path(
        'password-reset/complete/',
        auth_views.PasswordResetCompleteView.as_view(
            template_name='accounts/password_reset_complete.html',
        ),
        name='password_reset_complete',
    ),
]
