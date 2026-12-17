from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Prefetch, Q, Sum
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.views.generic import FormView

from games.models import MatchRecord, PublicGame, SudokuCompletion
from leaderboard.services import get_coin_leadership_summary
from wallet.models import WalletTransaction
from wallet.services import credit, get_or_create_wallet

from .avatar import update_profile_avatar
from .forms import (
    CharacterSelectionForm,
    LoginForm,
    RegistrationForm,
    UserDetailsForm,
)
from .models import AVATAR_ANIMATION_CHOICES, Avatar, PlayerProfile, TeamMember


def _get_player_profile(user):
    profile, _ = PlayerProfile.objects.get_or_create(user=user)
    return profile


def _award_first_login_bonus(user):
    credit(
        user,
        50,
        'First-login welcome bonus',
        reference='first-login-welcome-bonus',
    )


def _annotate_match_history(matches, wallet):
    history = list(
        matches.prefetch_related(
            Prefetch(
                'wallet_transactions',
                queryset=WalletTransaction.objects.filter(wallet=wallet).only(
                    'match_record_id',
                    'transaction_type',
                    'amount',
                ),
                to_attr='match_transactions',
            )
        )
    )
    avatar_slugs = {
        slug
        for match in history
        for slug in (match.player_character, match.opponent_character)
    }
    avatars = Avatar.objects.in_bulk(avatar_slugs)
    for match in history:
        match.player_character_info = avatars.get(match.player_character)
        match.opponent_character_info = avatars.get(match.opponent_character)
        match.coins_earned = sum(
            tx.amount
            for tx in match.match_transactions
            if tx.transaction_type == WalletTransaction.Type.CREDIT
        )
        match.coins_lost = sum(
            tx.amount
            for tx in match.match_transactions
            if tx.transaction_type == WalletTransaction.Type.DEBIT
        )
    return history


def _profile_page_context(
    request,
    profile_form_action,
    default_form_kind,
    *,
    match_limit=10,
    show_profile_statistics=True,
    premium_match_overview=False,
):
    profile = _get_player_profile(request.user)
    form_kind = request.POST.get('form_kind', default_form_kind)
    is_avatar_form = request.method == 'POST' and form_kind == 'avatar'
    is_details_form = request.method == 'POST' and form_kind == 'details'
    form = CharacterSelectionForm(
        request.POST if is_avatar_form else None,
        request.FILES if is_avatar_form else None,
        instance=profile,
    )
    user_form = UserDetailsForm(
        request.POST if is_details_form else None,
        instance=request.user,
    )

    wallet = get_or_create_wallet(request.user)
    matches = MatchRecord.objects.filter(user=request.user)
    counts = matches.aggregate(
        games_played=Count('pk'),
        wins=Count('pk', filter=Q(result=MatchRecord.Result.WIN)),
        losses=Count('pk', filter=Q(result=MatchRecord.Result.LOSS)),
        draws=Count('pk', filter=Q(result=MatchRecord.Result.DRAW)),
    )
    games_played = counts['games_played']
    stats = {
        **counts,
        'win_rate': round(counts['wins'] * 100 / games_played, 1)
        if games_played
        else 0,
        'coins_balance': wallet.balance,
    }

    wallet_totals = wallet.transactions.aggregate(
        earned=Sum(
            'amount',
            filter=Q(transaction_type=WalletTransaction.Type.CREDIT),
        ),
        lost=Sum(
            'amount',
            filter=Q(transaction_type=WalletTransaction.Type.DEBIT),
        ),
    )
    stats['coins_earned'] = wallet_totals['earned'] or 0
    stats['coins_lost'] = wallet_totals['lost'] or 0

    sudoku_completions = SudokuCompletion.objects.filter(user=request.user)
    sudoku_totals = sudoku_completions.aggregate(
        puzzles_completed=Count('pk'),
        total_play_time=Sum('duration_seconds'),
        hints_used=Sum('hints_used'),
        mistakes_made=Sum('mistakes_made'),
    )
    sudoku_stats = {
        **sudoku_totals,
        'best_times': {
            difficulty: sudoku_completions.filter(difficulty=difficulty)
            .order_by('duration_seconds')
            .values_list('duration_seconds', flat=True)
            .first()
            for difficulty in ('easy', 'medium', 'hard')
        },
    }
    for key in ('puzzles_completed', 'total_play_time', 'hints_used', 'mistakes_made'):
        sudoku_stats[key] = sudoku_stats[key] or 0

    match_history = _annotate_match_history(
        matches.order_by('-completed_at')[:match_limit],
        wallet,
    )

    return {
        'profile': profile,
        'character': profile.avatar,
        'wallet': wallet,
        'form': form,
        'user_form': user_form,
        'characters': Avatar.objects.filter(is_active=True),
        'stats': stats,
        'sudoku_stats': sudoku_stats,
        'matches': match_history,
        'avatar_animation_choices': AVATAR_ANIMATION_CHOICES,
        'profile_form_action': profile_form_action,
        'hide_profile_descriptions': False,
        'show_profile_statistics': show_profile_statistics,
        'premium_match_overview': premium_match_overview,
    }


def home(request):
    if request.user.is_authenticated:
        return redirect('accounts:dashboard')
    return redirect('accounts:login')


def public_avatars(request):
    return render(
        request,
        'accounts/avatars.html',
        {'characters': Avatar.objects.filter(is_active=True)},
    )


def about(request):
    if request.method == 'POST' and not request.user.is_authenticated:
        return redirect(
            f"{reverse('accounts:login')}?next={reverse('accounts:about')}"
        )

    profile_context = {}
    if request.user.is_authenticated:
        form_kind = request.POST.get('form_kind', 'details')
        if request.method == 'POST' and form_kind not in {'details', 'avatar'}:
            return HttpResponseBadRequest('Unknown account form.')
        profile_context = _profile_page_context(
            request,
            f"{reverse('accounts:about')}#about-user",
            default_form_kind='details',
            match_limit=5,
            show_profile_statistics=False,
            premium_match_overview=True,
        )
        profile_context['hide_profile_descriptions'] = True
        profile_context['hide_avatar_animation_controls'] = True
        profile_context['show_profile_leadership'] = True
        if request.method == 'POST':
            form = (
                profile_context['user_form']
                if form_kind == 'details'
                else profile_context['form']
            )
            if form.is_valid():
                form.save()
                if form_kind == 'details':
                    messages.success(
                        request,
                        'Your account details have been updated.',
                    )
                else:
                    messages.success(
                        request,
                        'Your profile avatar has been updated.',
                    )
                return redirect(f"{reverse('accounts:about')}#about-user")

    team = TeamMember.objects.filter(is_active=True).prefetch_related(
        'social_links'
    )
    leadership_context = (
        get_coin_leadership_summary(request.user)
        if request.user.is_authenticated
        else {}
    )
    return render(
        request,
        'accounts/about.html',
        {'team': team, **profile_context, **leadership_context},
    )


class PlayroomLoginView(LoginView):
    form_class = LoginForm
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True
    success_url = reverse_lazy('accounts:dashboard')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['characters'] = Avatar.objects.filter(is_active=True)
        return context

    def get_success_url(self):
        redirect_url = self.get_redirect_url()
        if redirect_url:
            return redirect_url
        profile = _get_player_profile(self.request.user)
        if (
            not profile.custom_avatar
            and not profile.avatar_id
        ):
            return reverse('accounts:character_selection')
        return super().get_success_url()

    def form_valid(self, form):
        selected_character = form.cleaned_data['selected_character']
        if selected_character:
            profile = _get_player_profile(form.get_user())
            update_profile_avatar(
                profile,
                selected_character=selected_character,
            )

        response = super().form_valid(form)
        _award_first_login_bonus(self.request.user)
        if not form.cleaned_data['remember_me']:
            self.request.session.set_expiry(0)
        greeting_name = self.request.user.first_name.strip()
        if not greeting_name:
            username = self.request.user.get_username()
            name_part = username.partition('@')[0].rstrip('0123456789')
            name_parts = (
                name_part.replace('.', ' ')
                .replace('_', ' ')
                .replace('-', ' ')
                .split()
            )
            greeting_name = name_parts[0] if name_parts else username
        else:
            greeting_name = greeting_name.split()[0]
        messages.success(
            self.request,
            f'Welcome back, {greeting_name.title()}.',
            extra_tags='welcome-toast',
        )
        return response

    def form_invalid(self, form):
        if form.non_field_errors() or 'username' in form.errors or 'password' in form.errors:
            messages.error(
                self.request,
                'The username/email or password is incorrect.',
            )
        return super().form_invalid(form)


class RegistrationView(FormView):
    form_class = RegistrationForm
    template_name = 'accounts/signup.html'
    success_url = reverse_lazy('accounts:character_selection')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['characters'] = Avatar.objects.filter(is_active=True)
        context['allow_custom_avatar'] = True
        return context

    def form_valid(self, form):
        selected_character = form.cleaned_data['selected_character']
        custom_avatar = form.cleaned_data['custom_avatar']
        with transaction.atomic():
            user = form.save()
            profile = _get_player_profile(user)
            if selected_character or custom_avatar:
                update_profile_avatar(
                    profile,
                    selected_character=selected_character,
                    custom_avatar=custom_avatar,
                )
            get_or_create_wallet(user)
            _award_first_login_bonus(user)
        login(
            self.request,
            user,
            backend='django.contrib.auth.backends.ModelBackend',
        )
        messages.success(self.request, 'Your PLAYROOM account is ready.')
        if selected_character or custom_avatar:
            return redirect('accounts:dashboard')
        return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(self.request, 'Please review the highlighted sign-up errors.')
        return super().form_invalid(form)


@login_required
def dashboard(request):
    profile = _get_player_profile(request.user)
    character = profile.avatar
    if character is None and not profile.custom_avatar:
        return redirect('accounts:character_selection')
    wallet = get_or_create_wallet(request.user)
    public_games = list(PublicGame.objects.filter(is_active=True))
    match_stats = MatchRecord.objects.filter(user=request.user).aggregate(
        games_played=Count('pk'),
        wins=Count('pk', filter=Q(result=MatchRecord.Result.WIN)),
    )
    games_played = match_stats['games_played']
    leaderboard_rank = (
        PlayerProfile.objects.filter(
            user__is_active=True,
            user__wallet__balance__gt=wallet.balance,
        )
        .filter(
            Q(avatar__isnull=False)
            | Q(custom_avatar__gt='')
        )
        .count()
        + 1
    )
    return render(
        request,
        'accounts/dashboard.html',
        {
            'profile': profile,
            'character': character,
            'avatar_name': character.name if character else 'CUSTOM AVATAR',
            'avatar_description': (
                character.description
                if character
                else 'Your custom PLAYROOM avatar'
            ),
            'wallet': wallet,
            'public_games': public_games,
            'games_available': len(public_games),
            'games_played': games_played,
            'wins': match_stats['wins'],
            'win_rate': round(match_stats['wins'] * 100 / games_played)
            if games_played
            else 0,
            'leaderboard_rank': leaderboard_rank,
        },
    )


@login_required
def history(request):
    game_choices = dict(MatchRecord.Game.choices)
    selected_game = request.GET.get('game', 'all')
    if selected_game != 'all' and selected_game not in game_choices:
        return HttpResponseBadRequest('Unknown match history filter.')

    wallet = get_or_create_wallet(request.user)
    matches = MatchRecord.objects.filter(user=request.user)
    counts = matches.aggregate(
        total=Count('pk'),
        wins=Count('pk', filter=Q(result=MatchRecord.Result.WIN)),
        losses=Count('pk', filter=Q(result=MatchRecord.Result.LOSS)),
    )
    xp_earned = wallet.transactions.filter(
        transaction_type=WalletTransaction.Type.CREDIT,
    ).aggregate(total=Sum('amount'))['total'] or 0
    if selected_game != 'all':
        matches = matches.filter(game_slug=selected_game)
    match_page = Paginator(
        matches.order_by('-completed_at'),
        20,
    ).get_page(request.GET.get('page'))
    return render(
        request,
        'accounts/history.html',
        {
            'matches': _annotate_match_history(match_page.object_list, wallet),
            'counts': counts,
            'xp_earned': xp_earned,
            'game_choices': MatchRecord.Game.choices,
            'selected_game': selected_game,
            'page_obj': match_page,
            'filtered_count': match_page.paginator.count,
        },
    )


@login_required
def profile(request):
    form_kind = request.POST.get('form_kind', 'avatar')
    if request.method == 'POST' and form_kind not in {'details', 'avatar'}:
        return HttpResponseBadRequest('Unknown account form.')

    context = _profile_page_context(
        request,
        reverse('accounts:profile'),
        default_form_kind='avatar',
    )
    if request.method == 'POST':
        form = (
            context['user_form']
            if form_kind == 'details'
            else context['form']
        )
        if form.is_valid():
            form.save()
            if form_kind == 'details':
                messages.success(
                    request,
                    'Your account details have been updated.',
                )
            else:
                messages.success(
                    request,
                    'Your profile avatar has been updated.',
                )
            return redirect('accounts:profile')

    context['active_section'] = 'profile'
    return render(request, 'accounts/profile.html', context)


@login_required
def character_selection(request):
    profile = _get_player_profile(request.user)
    character = profile.avatar
    form_data = request.POST if request.method == 'POST' else None
    form = CharacterSelectionForm(
        form_data,
        request.FILES if request.method == 'POST' else None,
        instance=profile,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Your avatar selection has been saved.')
        return redirect('accounts:dashboard')

    return render(
        request,
        'accounts/character_selection.html',
        {
            'form': form,
            'characters': Avatar.objects.filter(is_active=True),
            'profile': profile,
            'character': character,
            'is_changing': bool(
                profile.custom_avatar
                or profile.avatar_id
            ),
        },
    )


class PlayroomLogoutView(LogoutView):
    next_page = reverse_lazy('accounts:login')

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.success(request, 'You have been logged out.', extra_tags='toast')
        return response
