from django.contrib import admin, messages

from .models import (
    MatchRecord,
    PublicGame,
    SudokuCompletion,
    Tournament,
    TournamentEntry,
    TournamentMatch,
)
from .tournament_services import TournamentActionError, start_tournament_bracket


@admin.register(MatchRecord)
class MatchRecordAdmin(admin.ModelAdmin):
    list_display = (
        'user',
        'game_slug',
        'match_mode',
        'difficulty',
        'player_score',
        'opponent_score',
        'match_mode',
        'difficulty',
        'player_score',
        'opponent_score',
        'result',
        'player_character',
        'opponent_character',
        'completed_at',
    )
    list_filter = ('game_slug', 'match_mode', 'difficulty', 'result', 'completed_at')
    search_fields = ('user__username', 'opponent_name', 'match_id')
    readonly_fields = (
        'match_id',
        'user',
        'game_slug',
        'opponent_name',
        'player_character',
        'opponent_character',
        'result',
        'completed_at',
    )


@admin.register(SudokuCompletion)
class SudokuCompletionAdmin(admin.ModelAdmin):
    list_display = (
        'user',
        'difficulty',
        'duration_seconds',
        'hints_used',
        'mistakes_made',
        'completed_at',
    )
    list_filter = ('difficulty', 'completed_at')
    search_fields = ('user__username', 'completion_id')
    readonly_fields = ('completion_id', 'user', 'completed_at')


@admin.register(PublicGame)
class PublicGameAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'is_active', 'sort_order')
    list_editable = ('is_active', 'sort_order')
    search_fields = ('slug', 'name', 'description')
    ordering = ('sort_order', 'name')


@admin.register(Tournament)
class TournamentAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'game',
        'play_format',
        'starts_at',
        'status',
        'prize_pool',
        'max_players',
        'bracket_started_at',
        'champion',
        'is_active',
        'sort_order',
    )
    list_filter = ('game', 'play_format', 'status', 'is_active')
    list_editable = ('status', 'is_active', 'sort_order')
    search_fields = ('slug', 'name', 'description')
    ordering = ('sort_order', 'starts_at')
    actions = ('start_brackets',)

    @admin.action(description='Generate brackets and open tournament play')
    def start_brackets(self, request, queryset):
        for tournament in queryset:
            try:
                start_tournament_bracket(tournament.pk)
            except TournamentActionError as error:
                self.message_user(
                    request,
                    f'{tournament.name}: {error}',
                    level=messages.ERROR,
                )
            else:
                self.message_user(
                    request,
                    f'{tournament.name}: bracket generated.',
                    level=messages.SUCCESS,
                )


@admin.register(TournamentEntry)
class TournamentEntryAdmin(admin.ModelAdmin):
    list_display = ('tournament', 'user', 'seed', 'joined_at')
    list_filter = ('tournament',)
    search_fields = ('tournament__name', 'user__username')
    ordering = ('tournament', 'seed')
    readonly_fields = ('tournament', 'user', 'seed', 'joined_at')

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TournamentMatch)
class TournamentMatchAdmin(admin.ModelAdmin):
    list_display = (
        'tournament',
        'round_number',
        'match_number',
        'entry_a',
        'score_a',
        'score_b',
        'entry_b',
        'winner',
        'status',
    )
    list_filter = ('tournament', 'round_number', 'status')
    readonly_fields = (
        'tournament',
        'round_number',
        'match_number',
        'entry_a',
        'entry_b',
        'winner',
        'score_a',
        'score_b',
        'is_bye',
        'status',
        'completed_at',
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
