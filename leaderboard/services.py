from copy import copy

from django.db.models import BigIntegerField, Count, F, Q, Sum, Value
from django.db.models.functions import Coalesce

from accounts.models import PlayerProfile
from games.models import MatchRecord
from wallet.models import WalletTransaction
from wallet.services import get_or_create_wallet


def get_coin_leadership_summary(user):
    wallet = get_or_create_wallet(user)
    eligible_profiles = (
        PlayerProfile.objects.filter(user__is_active=True)
        .filter(Q(avatar__isnull=False) | Q(custom_avatar__gt=''))
    )
    current_rank = None
    if eligible_profiles.filter(user=user).exists():
        current_rank = eligible_profiles.filter(
            user__wallet__balance__gt=wallet.balance,
        ).count() + 1

    return {
        'current_rank': current_rank,
        'current_balance': wallet.balance,
    }


def get_leaderboard_context(user):
    wallet = get_or_create_wallet(user)
    profiles = list(
        PlayerProfile.objects.filter(user__is_active=True)
        .filter(Q(avatar__isnull=False) | Q(custom_avatar__gt=''))
        .select_related('user', 'avatar')
        .annotate(
            playcoins=Coalesce(
                F('user__wallet__balance'),
                Value(0),
                output_field=BigIntegerField(),
            )
        )
        .order_by('-playcoins', 'user__username', 'user_id')
    )

    current_rank = None
    last_balance = None
    rank = 0
    for position, profile in enumerate(profiles, start=1):
        if profile.playcoins != last_balance:
            rank = position
            last_balance = profile.playcoins
        profile.rank = rank
        profile.character = profile.avatar
        profile.is_top_three = rank <= 3
        profile.is_first = rank == 1
        profile.is_current_user = profile.user_id == user.pk
        if profile.is_current_user:
            current_rank = rank

    profiles_by_user_id = {
        profile.user_id: profile
        for profile in profiles
    }
    game_stats = (
        MatchRecord.objects.filter(
            user__is_active=True,
            user_id__in=profiles_by_user_id,
        )
        .values('game_slug', 'user_id')
        .annotate(
            coins_earned=Coalesce(
                Sum(
                    'wallet_transactions__amount',
                    filter=Q(
                        wallet_transactions__transaction_type=(
                            WalletTransaction.Type.CREDIT
                        ),
                        wallet_transactions__wallet__user_id=F('user_id'),
                    ),
                ),
                Value(0),
                output_field=BigIntegerField(),
            ),
            wins=Count(
                'pk',
                filter=Q(result=MatchRecord.Result.WIN),
                distinct=True,
            ),
            matches_played=Count('pk', distinct=True),
        )
    )
    stats_by_game = {}
    for stats in game_stats:
        stats_by_game.setdefault(stats['game_slug'], []).append(stats)

    game_leaderboards = []
    for game_slug, game_label in MatchRecord.Game.choices:
        entries = []
        for stats in stats_by_game.get(game_slug, []):
            profile = copy(profiles_by_user_id[stats['user_id']])
            profile.coins_earned = stats['coins_earned']
            profile.wins = stats['wins']
            profile.matches_played = stats['matches_played']
            profile.playcoins = stats['coins_earned']
            entries.append(profile)

        entries.sort(
            key=lambda profile: (
                -profile.coins_earned,
                -profile.wins,
                -profile.matches_played,
                profile.user.username.casefold(),
                profile.user_id,
            )
        )

        current_game_rank = None
        last_score = None
        game_rank = 0
        for position, profile in enumerate(entries, start=1):
            score = (
                profile.coins_earned,
                profile.wins,
                profile.matches_played,
            )
            if score != last_score:
                game_rank = position
                last_score = score
            profile.rank = game_rank
            profile.is_top_three = game_rank <= 3
            profile.is_first = game_rank == 1
            profile.is_current_user = profile.user_id == user.pk
            if profile.is_current_user:
                current_game_rank = game_rank

        current_entry = next(
            (
                profile
                for profile in entries
                if profile.is_current_user
            ),
            None,
        )
        game_leaderboards.append({
            'slug': game_slug,
            'label': game_label,
            'profiles': entries,
            'current_rank': current_game_rank,
            'current_coins': (
                current_entry.coins_earned
                if current_entry is not None
                else 0
            ),
            'current_wins': current_entry.wins if current_entry else 0,
            'current_matches': (
                current_entry.matches_played
                if current_entry is not None
                else 0
            ),
        })

    return {
        'profiles': profiles,
        'current_rank': current_rank,
        'current_balance': wallet.balance,
        'game_leaderboards': game_leaderboards,
    }
