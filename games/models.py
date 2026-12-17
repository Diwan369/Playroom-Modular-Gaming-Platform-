import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import NoReverseMatch, reverse


class MatchRecord(models.Model):
    class Game(models.TextChoices):
        TIC_TAC_TOE = 'tic-tac-toe', 'Tic-Tac-Toe'
        ROCK_PAPER_SCISSORS = 'rock-paper-scissors', 'Rock Paper Scissors'
        MATH_BATTLE = 'math-battle', 'Math Battle'
        BAGH_CHAL = 'bagh-chal', 'Bagh-Chal'
        DANDIBIYO = 'dandibiyo', 'Dandibiyo'
        BHURUNGE = 'bhurunge', 'Bhurunge'

    class Result(models.TextChoices):
        WIN = 'win', 'Win'
        LOSS = 'loss', 'Loss'
        DRAW = 'draw', 'Draw'

    class MatchMode(models.TextChoices):
        PVP = 'pvp', 'Player vs Player'
        PVAI = 'pvai', 'Player vs AI'

    match_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='match_records',
    )
    game_slug = models.CharField(
        max_length=40,
        choices=Game.choices,
        default=Game.TIC_TAC_TOE,
    )
    match_mode = models.CharField(
        max_length=4,
        choices=MatchMode.choices,
        default=MatchMode.PVP,
    )
    difficulty = models.CharField(max_length=6, blank=True, default='')
    player_score = models.PositiveSmallIntegerField(default=0)
    opponent_score = models.PositiveSmallIntegerField(default=0)
    opponent_name = models.CharField(max_length=150)
    player_character = models.CharField(max_length=32)
    opponent_character = models.CharField(max_length=32)
    result = models.CharField(max_length=4, choices=Result.choices)
    snapshot_image = models.ImageField(
        upload_to='match-snapshots/',
        blank=True,
    )
    tournament_match = models.ForeignKey(
        'TournamentMatch',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='match_records',
    )
    tournament = models.ForeignKey(
        'Tournament',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='event_match_records',
    )
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-completed_at',)
        indexes = [
            models.Index(
                fields=('user', '-completed_at'),
                name='game_match_user_date_idx',
            ),
            models.Index(
                fields=('user', 'result'),
                name='game_match_user_result_idx',
            ),
        ]

    def __str__(self):
        return f'{self.game_slug} {self.result} for {self.user}'


class SudokuCompletion(models.Model):
    class Difficulty(models.TextChoices):
        EASY = 'easy', 'Easy'
        MEDIUM = 'medium', 'Medium'
        HARD = 'hard', 'Hard'

    completion_id = models.UUIDField(unique=True, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sudoku_completions',
    )
    tournament = models.ForeignKey(
        'Tournament',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='sudoku_completions',
    )
    difficulty = models.CharField(max_length=6, choices=Difficulty.choices)
    duration_seconds = models.PositiveIntegerField()
    hints_used = models.PositiveSmallIntegerField(default=0)
    mistakes_made = models.PositiveSmallIntegerField(default=0)
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-completed_at',)
        indexes = [
            models.Index(
                fields=('user', 'difficulty', 'duration_seconds'),
                name='sudoku_user_diff_time_idx',
            ),
        ]

    def __str__(self):
        return f'{self.get_difficulty_display()} Sudoku for {self.user}'


class PublicGame(models.Model):
    slug = models.SlugField(max_length=40, primary_key=True)
    name = models.CharField(max_length=100)
    eyebrow = models.CharField(max_length=100)
    description = models.TextField()
    art = models.CharField(max_length=40)
    art_class = models.CharField(max_length=80, blank=True)
    play_route_name = models.CharField(max_length=100)
    start_new_match = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('sort_order', 'name')

    def clean(self):
        try:
            reverse(self.play_route_name)
        except NoReverseMatch as error:
            raise ValidationError({
                'play_route_name': 'Select an existing Django route name.',
            }) from error

    @property
    def play_url(self):
        url = reverse(self.play_route_name)
        if self.start_new_match:
            return f'{url}?new=1'
        return url

    def __str__(self):
        return self.name


class Tournament(models.Model):
    class Status(models.TextChoices):
        UPCOMING = 'upcoming', 'Upcoming'
        LIVE = 'live', 'Live now'
        COMPLETED = 'completed', 'Completed'

    class PlayFormat(models.TextChoices):
        BRACKET = 'bracket', 'Head-to-head bracket'
        SOLO_AI = 'solo_ai', 'Solo vs AI'
        SOLO_SCORE = 'solo_score', 'Solo score'

    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=120)
    game = models.ForeignKey(
        PublicGame,
        on_delete=models.PROTECT,
        related_name='tournaments',
    )
    description = models.TextField()
    starts_at = models.DateTimeField()
    format = models.CharField(max_length=100)
    play_format = models.CharField(
        max_length=12,
        choices=PlayFormat.choices,
        default=PlayFormat.BRACKET,
    )
    prize_pool = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.UPCOMING,
    )
    max_players = models.PositiveSmallIntegerField(default=8)
    bracket_started_at = models.DateTimeField(blank=True, null=True)
    champion = models.ForeignKey(
        'TournamentEntry',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='champion_of',
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('sort_order', 'starts_at')

    def __str__(self):
        return self.name


class TournamentEntry(models.Model):
    tournament = models.ForeignKey(
        Tournament,
        on_delete=models.CASCADE,
        related_name='entries',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='tournament_entries',
    )
    seed = models.PositiveSmallIntegerField()
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('seed',)
        constraints = [
            models.UniqueConstraint(
                fields=('tournament', 'user'),
                name='tournament_entry_user_uniq',
            ),
            models.UniqueConstraint(
                fields=('tournament', 'seed'),
                name='tournament_entry_seed_uniq',
            ),
        ]

    def __str__(self):
        return f'{self.user} · {self.tournament}'


class TournamentMatch(models.Model):
    class Status(models.TextChoices):
        READY = 'ready', 'Ready to play'
        COMPLETED = 'completed', 'Completed'

    tournament = models.ForeignKey(
        Tournament,
        on_delete=models.CASCADE,
        related_name='matches',
    )
    round_number = models.PositiveSmallIntegerField()
    match_number = models.PositiveSmallIntegerField()
    entry_a = models.ForeignKey(
        TournamentEntry,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='matches_as_a',
    )
    entry_b = models.ForeignKey(
        TournamentEntry,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='matches_as_b',
    )
    winner = models.ForeignKey(
        TournamentEntry,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='won_tournament_matches',
    )
    score_a = models.PositiveSmallIntegerField(default=0)
    score_b = models.PositiveSmallIntegerField(default=0)
    is_bye = models.BooleanField(default=False)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.READY,
    )
    completed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ('round_number', 'match_number')
        constraints = [
            models.UniqueConstraint(
                fields=('tournament', 'round_number', 'match_number'),
                name='tournament_match_round_uniq',
            ),
        ]

    def __str__(self):
        return f'{self.tournament} · Round {self.round_number} Match {self.match_number}'
