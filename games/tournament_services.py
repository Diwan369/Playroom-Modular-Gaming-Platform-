from django.db import transaction
from django.utils import timezone

from .models import (
    MatchRecord,
    Tournament,
    TournamentEntry,
    TournamentMatch,
)

HEAD_TO_HEAD_GAMES = {
    MatchRecord.Game.TIC_TAC_TOE,
    MatchRecord.Game.ROCK_PAPER_SCISSORS,
    MatchRecord.Game.MATH_BATTLE,
}
SOLO_GAMES = {'sudoku'}


class TournamentActionError(Exception):
    pass


@transaction.atomic
def register_tournament_entry(tournament_id, user):
    tournament = Tournament.objects.select_for_update().select_related(
        'game',
    ).get(pk=tournament_id)
    supported_games = HEAD_TO_HEAD_GAMES | SOLO_GAMES
    if tournament.game_id not in supported_games:
        raise TournamentActionError('Registration is not open for this game.')
    if tournament.status != Tournament.Status.LIVE:
        raise TournamentActionError('This tournament is not accepting entries.')
    if tournament.bracket_started_at:
        raise TournamentActionError('The tournament bracket has already started.')

    entry = TournamentEntry.objects.filter(
        tournament=tournament,
        user=user,
    ).first()
    if entry:
        return entry, False

    current_entries = TournamentEntry.objects.filter(
        tournament=tournament,
    ).count()
    if current_entries >= tournament.max_players:
        raise TournamentActionError('This tournament is full.')

    entry = TournamentEntry.objects.create(
        tournament=tournament,
        user=user,
        seed=current_entries + 1,
    )
    return entry, True


@transaction.atomic
def start_tournament_bracket(tournament_id):
    tournament = Tournament.objects.select_for_update().select_related(
        'game',
    ).get(pk=tournament_id)
    if (
        tournament.game_id not in HEAD_TO_HEAD_GAMES
        or tournament.play_format != Tournament.PlayFormat.BRACKET
    ):
        raise TournamentActionError('This tournament does not use a match bracket.')
    if tournament.status != Tournament.Status.LIVE:
        raise TournamentActionError('Only live tournaments can be started.')
    if tournament.bracket_started_at:
        raise TournamentActionError('The tournament bracket has already started.')

    entries = list(
        TournamentEntry.objects.select_for_update()
        .filter(tournament=tournament)
        .order_by('seed')
    )
    if len(entries) < 2:
        raise TournamentActionError('At least two players must register first.')

    tournament.bracket_started_at = timezone.now()
    tournament.save(update_fields=('bracket_started_at',))
    _create_round(tournament, entries, 1)
    return tournament


@transaction.atomic
def record_tournament_game(tournament_match_id, user_id, game_slug, result):
    tournament_match = TournamentMatch.objects.select_for_update().select_related(
        'entry_a',
        'entry_b',
        'tournament',
    ).get(pk=tournament_match_id)
    if tournament_match.status != TournamentMatch.Status.READY:
        raise TournamentActionError('This tournament match is no longer active.')
    if (
        tournament_match.tournament.status != Tournament.Status.LIVE
        or tournament_match.tournament.game_id != game_slug
        or tournament_match.tournament.play_format != Tournament.PlayFormat.BRACKET
    ):
        raise TournamentActionError('This result does not match the live tournament.')
    if result not in (
        MatchRecord.Result.WIN,
        MatchRecord.Result.LOSS,
        MatchRecord.Result.DRAW,
    ):
        raise TournamentActionError('This tournament result is invalid.')

    entry_a_id = tournament_match.entry_a_id
    entry_b_id = tournament_match.entry_b_id
    if user_id == tournament_match.entry_a.user_id:
        user_is_a = True
    elif user_id == tournament_match.entry_b.user_id:
        user_is_a = False
    else:
        raise TournamentActionError('You are not registered for this match.')

    if result == MatchRecord.Result.DRAW:
        return tournament_match

    winner_is_a = user_is_a == (result == MatchRecord.Result.WIN)
    score_field = 'score_a' if winner_is_a else 'score_b'
    setattr(tournament_match, score_field, getattr(tournament_match, score_field) + 1)
    if tournament_match.score_a == 2:
        tournament_match.winner_id = entry_a_id
    elif tournament_match.score_b == 2:
        tournament_match.winner_id = entry_b_id

    if tournament_match.winner_id:
        tournament_match.status = TournamentMatch.Status.COMPLETED
        tournament_match.completed_at = timezone.now()

    tournament_match.save(
        update_fields=(
            'score_a',
            'score_b',
            'winner',
            'status',
            'completed_at',
        ),
    )

    if tournament_match.status == TournamentMatch.Status.COMPLETED:
        _advance_bracket(tournament_match)
    return tournament_match


def _create_round(tournament, entries, round_number):
    now = timezone.now()
    round_matches = []
    for offset in range(0, len(entries), 2):
        entry_a = entries[offset]
        entry_b = entries[offset + 1] if offset + 1 < len(entries) else None
        is_bye = entry_b is None
        round_matches.append(
            TournamentMatch.objects.create(
                tournament=tournament,
                round_number=round_number,
                match_number=(offset // 2) + 1,
                entry_a=entry_a,
                entry_b=entry_b,
                winner=entry_a if is_bye else None,
                is_bye=is_bye,
                status=(
                    TournamentMatch.Status.COMPLETED
                    if is_bye
                    else TournamentMatch.Status.READY
                ),
                completed_at=now if is_bye else None,
            )
        )
    if all(
        tournament_match.status == TournamentMatch.Status.COMPLETED
        for tournament_match in round_matches
    ):
        _advance_bracket(round_matches[0])


def _advance_bracket(tournament_match):
    tournament = tournament_match.tournament
    round_matches = list(
        TournamentMatch.objects.filter(
            tournament=tournament,
            round_number=tournament_match.round_number,
        ).order_by('match_number')
    )
    if not all(
        match.status == TournamentMatch.Status.COMPLETED
        for match in round_matches
    ):
        return

    winners = [match.winner for match in round_matches if match.winner_id]
    if len(winners) == 1:
        tournament.champion = winners[0]
        tournament.status = Tournament.Status.COMPLETED
        tournament.save(update_fields=('champion', 'status'))
        return
    if not winners:
        raise TournamentActionError('The completed round has no advancing players.')

    _create_round(tournament, winners, tournament_match.round_number + 1)
