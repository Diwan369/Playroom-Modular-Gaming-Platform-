import time
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.models import Avatar, PlayerProfile
from leaderboard.services import get_leaderboard_context
from wallet.services import InsufficientFunds, credit, debit, get_or_create_wallet

from .celebration import (
    CHARACTER_VICTORIES,
    DEFEATED_MESSAGE,
    DRAW_MESSAGE,
    VICTORY_MESSAGE,
)
from .engines.tictactoe import (
    DIFFICULTY_LEVELS,
    InvalidMove,
    choose_move,
    new_game,
    play_move,
)
from .engines.rock_paper_scissors import (
    CHOICE_LABELS,
    CHOICES as RPS_CHOICES,
    InvalidChoice,
    lock_choice,
    new_match as new_rps_match,
    next_round as next_rps_round,
)
from .engines.math_battle import (
    DIFFICULTIES as MATH_DIFFICULTIES,
    InvalidMathState,
    QUESTION_TIME_LIMIT,
    lock_answer,
    new_match as new_math_match,
    next_question as next_math_question,
    resolve_if_ready,
)
from .models import (
    MatchRecord,
    PublicGame,
    SudokuCompletion,
    Tournament,
    TournamentEntry,
    TournamentMatch,
)
from .snapshots import render_match_snapshot
from .tournament_services import (
    HEAD_TO_HEAD_GAMES,
    TournamentActionError,
    record_tournament_game,
    register_tournament_entry,
)

SETUP_KEY = 'playroom.tictactoe.setup'
MODE_KEY = 'playroom.tictactoe.mode'
GAME_TYPE_KEY = 'playroom.game_slug'
GAME_KEY = 'playroom.tictactoe.game'
SCORES_KEY = 'playroom.tictactoe.scores'
MATCH_ID_KEY = 'playroom.tictactoe.match_id'
COUNTDOWN_KEY = 'playroom.tictactoe.countdown_started_at'
GAME_STARTED_KEY = 'playroom.tictactoe.started_at'
RPS_GAME_KEY = 'playroom.rps.state'
RPS_MATCH_ID_KEY = 'playroom.rps.match_id'
RPS_SETTLED_KEY = 'playroom.rps.settled'
MATH_GAME_KEY = 'playroom.math_battle.state'
MATH_MATCH_ID_KEY = 'playroom.math_battle.match_id'
MATH_SETTLED_KEY = 'playroom.math_battle.settled'
BAGH_GAME_KEY = 'playroom.bagh_chal.game'
BAGH_MATCH_ID_KEY = 'playroom.bagh_chal.match_id'
BAGH_SETTLED_KEY = 'playroom.bagh_chal.settled'
BAGH_HUMAN_SIDE_KEY = 'playroom.bagh_chal.human_side'
DANDI_GAME_KEY = 'playroom.dandibiyo.game'
DANDI_MATCH_ID_KEY = 'playroom.dandibiyo.match_id'
DANDI_SETTLED_KEY = 'playroom.dandibiyo.settled'
BHURUNGE_STATE_KEY = 'playroom.bhurunge.state'
LEGACY_BHURUNGE_STATE_KEY = 'playroom.bhurunge.prototype'
TOURNAMENT_MATCH_KEY = 'playroom.tournament.match_id'
TOURNAMENT_EVENT_KEY = 'playroom.tournament.event_id'

GAME_MODES = ('pvp', 'pvai')
GAME_SLUGS = (
    MatchRecord.Game.TIC_TAC_TOE,
    MatchRecord.Game.ROCK_PAPER_SCISSORS,
    MatchRecord.Game.MATH_BATTLE,
    MatchRecord.Game.BAGH_CHAL,
    MatchRecord.Game.DANDIBIYO,
    MatchRecord.Game.BHURUNGE,
)
COUNTDOWN_SECONDS = 6
MINIMUM_RPS_BALANCE = 2
DIFFICULTY_LABELS = {
    'easy': 'Easy',
    'medium': 'Medium',
    'hard': 'Hard',
}
GAME_ROUTES = {
    MatchRecord.Game.TIC_TAC_TOE: {
        'mode': 'games:mode_selection',
        'difficulty': 'games:difficulty_selection',
        'characters': 'games:character_selection',
        'versus': 'games:versus',
        'start': 'games:start_game',
        'play': 'games:play',
        'move': 'games:make_move',
        'result': 'games:result',
        'play_again': 'games:play_again',
    },
    MatchRecord.Game.ROCK_PAPER_SCISSORS: {
        'mode': 'games:rps_mode_selection',
        'difficulty': 'games:rps_difficulty_selection',
        'characters': 'games:rps_character_selection',
        'versus': 'games:rps_versus',
        'start': 'games:rps_start_game',
        'play': 'games:rps_play',
        'move': 'games:rps_move',
        'result': 'games:rps_result',
        'play_again': 'games:rps_play_again',
    },
    MatchRecord.Game.MATH_BATTLE: {
        'mode': 'games:math_mode_selection',
        'difficulty': 'games:math_difficulty_selection',
        'characters': 'games:math_character_selection',
        'versus': 'games:math_versus',
        'start': 'games:math_start_game',
        'play': 'games:math_play',
        'move': 'games:math_move',
        'resolve': 'games:math_resolve',
        'next': 'games:math_next_question',
        'result': 'games:math_result',
        'play_again': 'games:math_play_again',
    },
    MatchRecord.Game.BAGH_CHAL: {
        'mode': 'games:bagh_mode_selection',
        'difficulty': 'games:bagh_difficulty_selection',
        'characters': 'games:bagh_character_selection',
        'versus': 'games:bagh_versus',
        'start': 'games:bagh_start_game',
        'play': 'games:bagh_play',
        'move': 'games:bagh_move',
        'result': 'games:bagh_result',
        'play_again': 'games:bagh_play_again',
    },
    MatchRecord.Game.DANDIBIYO: {
        'mode': 'games:dandi_mode_selection',
        'difficulty': 'games:dandi_difficulty_selection',
        'characters': 'games:dandi_character_selection',
        'versus': 'games:dandi_versus',
        'start': 'games:dandi_start_game',
        'play': 'games:dandi_play',
        'move': 'games:dandi_action',
        'result': 'games:dandi_result',
        'play_again': 'games:dandi_play_again',
    },
    MatchRecord.Game.BHURUNGE: {
        'mode': 'games:bhurunge_mode_selection',
        'characters': 'games:bhurunge_character_selection',
        'versus': 'games:bhurunge_versus',
        'start': 'games:bhurunge_start_game',
        'play': 'games:bhurunge_board',
    },
}


def _game_url(game_slug, page):
    return GAME_ROUTES[game_slug][page]


def _clear_match_state(request):
    for key in (
        SETUP_KEY,
        MODE_KEY,
        GAME_TYPE_KEY,
        GAME_KEY,
        SCORES_KEY,
        MATCH_ID_KEY,
        COUNTDOWN_KEY,
        GAME_STARTED_KEY,
        RPS_GAME_KEY,
        RPS_MATCH_ID_KEY,
        RPS_SETTLED_KEY,
        MATH_GAME_KEY,
        MATH_MATCH_ID_KEY,
        MATH_SETTLED_KEY,
        BAGH_GAME_KEY,
        BAGH_MATCH_ID_KEY,
        BAGH_SETTLED_KEY,
        BAGH_HUMAN_SIDE_KEY,
        DANDI_GAME_KEY,
        DANDI_MATCH_ID_KEY,
        DANDI_SETTLED_KEY,
        BHURUNGE_STATE_KEY,
        LEGACY_BHURUNGE_STATE_KEY,
        TOURNAMENT_MATCH_KEY,
        TOURNAMENT_EVENT_KEY,
    ):
        request.session.pop(key, None)


def _clear_round_state(request):
    for key in (
        GAME_KEY,
        MATCH_ID_KEY,
        COUNTDOWN_KEY,
        GAME_STARTED_KEY,
        RPS_GAME_KEY,
        RPS_MATCH_ID_KEY,
        RPS_SETTLED_KEY,
        MATH_GAME_KEY,
        MATH_MATCH_ID_KEY,
        MATH_SETTLED_KEY,
        BAGH_GAME_KEY,
        BAGH_MATCH_ID_KEY,
        BAGH_SETTLED_KEY,
        DANDI_GAME_KEY,
        DANDI_MATCH_ID_KEY,
        DANDI_SETTLED_KEY,
        BHURUNGE_STATE_KEY,
    ):
        request.session.pop(key, None)


def _new_setup(request, mode, game_slug, difficulty=None):
    is_ai = mode == 'pvai'
    player_character_id = _profile_character_id(request.user)
    opponent_character_id = (
        _opponent_character_for(player_character_id)
        if player_character_id
        else ''
    )
    return {
        'owner_id': request.user.pk,
        'game_slug': game_slug,
        'mode': mode,
        'difficulty': difficulty,
        'player1': {
            'name': request.user.get_username(),
            'character_id': player_character_id or '',
            'confirmed': bool(player_character_id),
            'is_ai': False,
            'account_id': request.user.pk,
        },
        'player2': {
            'name': 'AI' if is_ai else 'Player 2',
            'character_id': opponent_character_id,
            'confirmed': bool(opponent_character_id),
            'is_ai': is_ai,
            'account_id': None,
        },
    }


def _valid_player_state(player, *, is_ai, allow_unselected):
    if not isinstance(player, dict):
        return False
    name = player.get('name')
    character_id = player.get('character_id')
    return (
        isinstance(name, str)
        and bool(name.strip())
        and len(name) <= 32
        and player.get('is_ai') is is_ai
        and isinstance(player.get('confirmed'), bool)
        and (
            Avatar.objects.filter(
                pk=character_id,
                is_active=True,
            ).exists()
            or (allow_unselected and character_id == '')
        )
    )


def _valid_setup(request, setup):
    if (
        not isinstance(setup, dict)
        or setup.get('owner_id') != request.user.pk
        or setup.get('game_slug') not in GAME_SLUGS
        or setup.get('mode') not in GAME_MODES
    ):
        return False

    mode = setup['mode']
    tournament_event_id = request.session.get(TOURNAMENT_EVENT_KEY)
    if tournament_event_id is None:
        if setup.get('tournament_event_id') is not None:
            return False
    elif (
        mode != 'pvai'
        or setup.get('game_slug') != MatchRecord.Game.TIC_TAC_TOE
        or setup.get('tournament_event_id') != tournament_event_id
        or not Tournament.objects.filter(
            pk=tournament_event_id,
            game_id=MatchRecord.Game.TIC_TAC_TOE,
            play_format=Tournament.PlayFormat.SOLO_AI,
            status=Tournament.Status.LIVE,
            is_active=True,
            entries__user=request.user,
        ).exists()
    ):
        return False

    player1 = setup.get('player1')
    if not isinstance(player1, dict) or player1.get('account_id') != request.user.pk:
        return False
    player2 = setup.get('player2')
    if not isinstance(player2, dict):
        return False

    if mode == 'pvp':
        if setup['game_slug'] in (
            MatchRecord.Game.TIC_TAC_TOE,
            MatchRecord.Game.ROCK_PAPER_SCISSORS,
        ) and setup.get('difficulty') is not None:
            return False
        if (
            setup['game_slug'] == MatchRecord.Game.MATH_BATTLE
            and setup.get('difficulty') not in MATH_DIFFICULTIES
        ):
            return False
        if not _valid_player_state(
            setup.get('player1'),
            is_ai=False,
            allow_unselected=True,
        ):
            return False
        if not _valid_player_state(
            player2,
            is_ai=False,
            allow_unselected=True,
        ):
            return False
        return _valid_tournament_setup(request, setup, player2)

    if (
        request.session.get(TOURNAMENT_MATCH_KEY) is not None
        or setup.get('tournament_match_id') is not None
    ):
        return False
    if setup.get('difficulty') not in DIFFICULTY_LEVELS:
        return False
    if not _valid_player_state(
        setup.get('player1'),
        is_ai=False,
        allow_unselected=True,
    ):
        return False
    return (
        _valid_player_state(
            player2,
            is_ai=True,
            allow_unselected=True,
        )
        and setup['player2']['name'] == 'AI'
        and player2.get('account_id') is None
    )


def _valid_tournament_setup(request, setup, player2):
    match_id = request.session.get(TOURNAMENT_MATCH_KEY)
    if match_id is None:
        return (
            setup.get('tournament_match_id') is None
            and player2.get('account_id') is None
        )
    if (
        setup.get('tournament_match_id') != match_id
        or setup.get('game_slug') != MatchRecord.Game.TIC_TAC_TOE
    ):
        return False

    try:
        tournament_match = TournamentMatch.objects.select_related(
            'entry_a',
            'entry_b',
            'tournament',
        ).get(pk=match_id)
    except (TournamentMatch.DoesNotExist, TypeError, ValueError):
        return False

    if (
        tournament_match.status == TournamentMatch.Status.READY
        and tournament_match.tournament.status == Tournament.Status.LIVE
    ):
        if tournament_match.entry_a.user_id == request.user.pk:
            opponent_id = tournament_match.entry_b.user_id
        elif tournament_match.entry_b.user_id == request.user.pk:
            opponent_id = tournament_match.entry_a.user_id
        else:
            return False
        return player2.get('account_id') == opponent_id

    if tournament_match.status != TournamentMatch.Status.COMPLETED:
        return False
    if tournament_match.entry_a.user_id == request.user.pk:
        opponent_id = tournament_match.entry_b.user_id
    elif tournament_match.entry_b.user_id == request.user.pk:
        opponent_id = tournament_match.entry_a.user_id
    else:
        return False
    if player2.get('account_id') != opponent_id:
        return False
    try:
        match_key = {
            MatchRecord.Game.TIC_TAC_TOE: MATCH_ID_KEY,
            MatchRecord.Game.ROCK_PAPER_SCISSORS: RPS_MATCH_ID_KEY,
            MatchRecord.Game.MATH_BATTLE: MATH_MATCH_ID_KEY,
        }[setup['game_slug']]
        game_match_id = uuid.UUID(str(request.session.get(match_key)))
    except (TypeError, ValueError, AttributeError):
        return False
    if setup['game_slug'] == MatchRecord.Game.ROCK_PAPER_SCISSORS:
        game_match_id = uuid.uuid5(
            uuid.NAMESPACE_URL,
            f'playroom-rps:{game_match_id}:{request.user.pk}',
        )
    elif setup['game_slug'] == MatchRecord.Game.MATH_BATTLE:
        game_match_id = uuid.uuid5(
            uuid.NAMESPACE_URL,
            f'playroom-math:{game_match_id}:{request.user.pk}',
        )
    return MatchRecord.objects.filter(
        match_id=game_match_id,
        user=request.user,
        tournament_match=tournament_match,
    ).exists()


def _setup_ready(setup):
    return all(
        isinstance(setup.get(slot), dict)
        and Avatar.objects.filter(
            pk=setup[slot].get('character_id'),
            is_active=True,
        ).exists()
        and setup[slot].get('confirmed') is True
        for slot in ('player1', 'player2')
    )


def _get_setup(request, *, require_ready=False, game_slug=None):
    setup = request.session.get(SETUP_KEY)
    if (
        not _valid_setup(request, setup)
        or request.session.get(GAME_TYPE_KEY) != setup['game_slug']
        or (game_slug is not None and setup['game_slug'] != game_slug)
    ):
        return None
    if require_ready and not _setup_ready(setup):
        return None
    return setup


def _tournament_match_for_result(request, game_slug):
    match_id = request.session.get(TOURNAMENT_MATCH_KEY)
    if match_id is None:
        return None
    try:
        tournament_match = TournamentMatch.objects.select_for_update().select_related(
            'entry_a',
            'entry_b',
            'tournament',
        ).get(pk=match_id)
    except (TournamentMatch.DoesNotExist, TypeError, ValueError) as error:
        raise TournamentActionError(
            'This tournament match is no longer available.',
        ) from error
    if (
        tournament_match.status != TournamentMatch.Status.READY
        or tournament_match.tournament.status != Tournament.Status.LIVE
        or tournament_match.tournament.game_id != game_slug
        or request.user.pk not in (
            tournament_match.entry_a.user_id,
            tournament_match.entry_b.user_id,
        )
    ):
        raise TournamentActionError('This tournament match is no longer active.')
    return tournament_match


def _tournament_event_for_result(request, game_slug):
    tournament_id = request.session.get(TOURNAMENT_EVENT_KEY)
    if tournament_id is None:
        return None
    try:
        tournament = Tournament.objects.select_for_update().filter(
            pk=tournament_id,
            game_id=game_slug,
            play_format=Tournament.PlayFormat.SOLO_AI,
            status=Tournament.Status.LIVE,
            is_active=True,
            entries__user=request.user,
        ).first()
    except (TypeError, ValueError) as error:
        raise TournamentActionError(
            'This tournament event is no longer available.',
        ) from error
    if tournament is None:
        raise TournamentActionError(
            'You are no longer registered for this live tournament event.',
        )
    return tournament


def _record_completed_match(request, setup, game):
    try:
        match_id = uuid.UUID(str(request.session.get(MATCH_ID_KEY)))
    except (TypeError, ValueError, AttributeError):
        match_id = uuid.uuid4()
        request.session[MATCH_ID_KEY] = str(match_id)

    if game['is_draw']:
        result = MatchRecord.Result.DRAW
    elif game['winner'] == 'X':
        result = MatchRecord.Result.WIN
    else:
        result = MatchRecord.Result.LOSS

    with transaction.atomic():
        tournament_match = _tournament_match_for_result(
            request,
            MatchRecord.Game.TIC_TAC_TOE,
        )
        tournament_event = _tournament_event_for_result(
            request,
            MatchRecord.Game.TIC_TAC_TOE,
        )

        match_record, created = MatchRecord.objects.get_or_create(
            match_id=match_id,
            defaults={
                'user': request.user,
                'game_slug': MatchRecord.Game.TIC_TAC_TOE,
                'opponent_name': setup['player2']['name'],
                'player_character': setup['player1']['character_id'],
                'opponent_character': setup['player2']['character_id'],
                'result': result,
                'tournament_match': tournament_match,
                'tournament': tournament_event,
            },
        )
        if match_record.user_id != request.user.pk:
            raise Http404('The match record belongs to a different player.')
        if created:
            if tournament_match:
                record_tournament_game(
                    tournament_match.pk,
                    request.user.pk,
                    MatchRecord.Game.TIC_TAC_TOE,
                    result,
                )
            _save_match_snapshot(match_record, game)
    return created


def _save_match_snapshot(record, game):
    snapshot = ContentFile(
        render_match_snapshot(
            record.game_slug,
            game,
            record.user.get_username(),
            record.opponent_name,
        ),
        name=f'{record.match_id}.png',
    )
    record.snapshot_image.save(snapshot.name, snapshot, save=True)


def _rps_user_accounts(request):
    return [request.user]


def _has_minimum_rps_balance(users):
    return all(
        get_or_create_wallet(user).balance >= MINIMUM_RPS_BALANCE
        for user in users
    )


def _record_math_match(request, setup, game):
    try:
        match_id = uuid.UUID(str(request.session[MATH_MATCH_ID_KEY]))
    except (KeyError, TypeError, ValueError, AttributeError):
        match_id = uuid.uuid4()
        request.session[MATH_MATCH_ID_KEY] = str(match_id)

    players = _get_players(setup)
    if game.get('is_draw'):
        result = MatchRecord.Result.DRAW
    elif game.get('winner') == 'X':
        result = MatchRecord.Result.WIN
    else:
        result = MatchRecord.Result.LOSS

    record_id = uuid.uuid5(
        uuid.NAMESPACE_URL,
        f'playroom-math:{match_id}:{request.user.pk}',
    )
    opponent = players['O']
    with transaction.atomic():
        tournament_match = _tournament_match_for_result(
            request,
            MatchRecord.Game.MATH_BATTLE,
        )
        record, created = MatchRecord.objects.get_or_create(
            match_id=record_id,
            defaults={
                'user': request.user,
                'game_slug': MatchRecord.Game.MATH_BATTLE,
                'match_mode': setup['mode'],
                'difficulty': setup['difficulty'],
                'opponent_name': opponent['name'],
                'player_character': players['X']['character'].slug,
                'opponent_character': opponent['character'].slug,
                'player_score': game['scores']['X'],
                'opponent_score': game['scores']['O'],
                'result': result,
                'tournament_match': tournament_match,
            },
        )
        if record.user_id != request.user.pk:
            raise Http404('The match record belongs to a different player.')
        if created and tournament_match:
            record_tournament_game(
                tournament_match.pk,
                request.user.pk,
                MatchRecord.Game.MATH_BATTLE,
                result,
            )
        if created and result != MatchRecord.Result.DRAW:
            reference = f'math:{match_id}:{request.user.pk}:reward'
            if result == MatchRecord.Result.WIN:
                credit(
                    request.user,
                    4,
                    'Math Battle match win',
                    match_record=record,
                    reference=reference,
                )
            else:
                debit(
                    request.user,
                    2,
                    'Math Battle match loss',
                    match_record=record,
                    reference=reference,
                )
        if created:
            _save_match_snapshot(record, game)
    return [record]


def _record_rps_match(request, setup, game):
    try:
        match_id = uuid.UUID(str(request.session[RPS_MATCH_ID_KEY]))
    except (KeyError, TypeError, ValueError, AttributeError):
        match_id = uuid.uuid4()
        request.session[RPS_MATCH_ID_KEY] = str(match_id)

    players = _get_players(setup)
    user = request.user
    with transaction.atomic():
        if game.get('is_draw'):
            result = MatchRecord.Result.DRAW
        elif game.get('winner') == 'X':
            result = MatchRecord.Result.WIN
        else:
            result = MatchRecord.Result.LOSS

        player = players['X']
        opponent = players['O']
        record_id = uuid.uuid5(
            uuid.NAMESPACE_URL,
            f'playroom-rps:{match_id}:{user.pk}',
        )
        tournament_match = _tournament_match_for_result(
            request,
            MatchRecord.Game.ROCK_PAPER_SCISSORS,
        )
        record, created = MatchRecord.objects.get_or_create(
            match_id=record_id,
            defaults={
                'user': user,
                'game_slug': MatchRecord.Game.ROCK_PAPER_SCISSORS,
                'opponent_name': opponent['name'],
                'player_character': player['character'].slug,
                'opponent_character': opponent['character'].slug,
                'result': result,
                'tournament_match': tournament_match,
            },
        )
        if record.user_id != user.pk:
            raise Http404('The match record belongs to a different player.')
        if record.game_slug != MatchRecord.Game.ROCK_PAPER_SCISSORS:
            raise Http404('The match record belongs to another game.')

        if created and tournament_match:
            record_tournament_game(
                tournament_match.pk,
                user.pk,
                MatchRecord.Game.ROCK_PAPER_SCISSORS,
                result,
            )
        if created and result != MatchRecord.Result.DRAW:
            reference = f'rps:{match_id}:{user.pk}:reward'
            if result == MatchRecord.Result.WIN:
                credit(
                    user,
                    4,
                    'Rock Paper Scissors match win',
                    match_record=record,
                    reference=reference,
                )
            else:
                debit(
                    user,
                    2,
                    'Rock Paper Scissors match loss',
                    match_record=record,
                    reference=reference,
                )
        if created:
            _save_match_snapshot(record, game)

    return [record]


def _get_players(setup):
    character_ids = {
        setup[slot]['character_id']
        for slot in ('player1', 'player2')
    }
    avatars = Avatar.objects.in_bulk(character_ids)
    players = {}
    for mark, slot in (('X', 'player1'), ('O', 'player2')):
        player = setup[slot]
        character = avatars.get(player['character_id'])
        if character is None:
            raise Http404('A selected avatar is no longer available.')
        players[mark] = {
            'mark': mark,
            'name': player['name'],
            'character': character,
            'is_ai': player['is_ai'],
            'account_id': player.get('account_id'),
            'difficulty': setup['difficulty'] if player['is_ai'] else None,
        }
    return players


def _profile_character_id(user):
    profile_character_id = PlayerProfile.objects.filter(
        user=user,
        avatar__is_active=True,
    ).values_list('avatar_id', flat=True).first()
    if profile_character_id:
        return profile_character_id
    return Avatar.objects.filter(is_active=True).values_list('slug', flat=True).first()


def _rps_round_context(round_result, players):
    if not isinstance(round_result, dict):
        return None
    result_choices = round_result.get('choices')
    if not isinstance(result_choices, dict):
        return None
    player_x_choice = CHOICE_LABELS.get(result_choices.get('X'), '')
    player_o_choice = CHOICE_LABELS.get(result_choices.get('O'), '')
    return {
        'round_number': round_result.get('round_number'),
        'player_x_choice': player_x_choice,
        'player_o_choice': player_o_choice,
        'choices': [
            {
                'player': players[mark],
                'label': CHOICE_LABELS.get(result_choices.get(mark), ''),
            }
            for mark in ('X', 'O')
        ],
        'winner': players.get(round_result.get('winner')),
        'is_draw': round_result.get('is_draw') is True,
    }


def _game_title(game_slug):
    game = PublicGame.objects.filter(
        pk=game_slug,
        is_active=True,
    ).first()
    if game is None:
        raise Http404('This game is no longer available.')
    return game.name


def _opponent_character_for(human_character_id):
    character_ids = list(
        Avatar.objects.filter(is_active=True).values_list('slug', flat=True)
    )
    try:
        human_index = character_ids.index(human_character_id)
    except ValueError as error:
        raise Http404('The selected avatar is no longer available.') from error
    if len(character_ids) < 2:
        return human_character_id
    return character_ids[(human_index + 1) % len(character_ids)]


def _valid_countdown_started_at(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value > 0
    )


@login_required
def library(request):
    return render(request, 'games/library.html')


def public_games(request):
    catalog = [
        {
            'name': game.name,
            'eyebrow': game.eyebrow,
            'description': game.description,
            'art': game.art,
            'art_class': game.art_class,
            'play_url': game.play_url,
        }
        for game in PublicGame.objects.filter(is_active=True)
    ]
    return render(request, 'games/public_library.html', {'games': catalog})


@login_required
def tournaments(request):
    tournament_list = list(
        Tournament.objects.filter(is_active=True)
        .select_related('game', 'champion__user')
        .prefetch_related(
            Prefetch(
                'entries',
                queryset=TournamentEntry.objects.select_related('user'),
                to_attr='entrant_list',
            ),
            Prefetch(
                'matches',
                queryset=TournamentMatch.objects.select_related(
                    'entry_a__user',
                    'entry_b__user',
                    'winner__user',
                ),
                to_attr='match_list',
            ),
        )
    )
    for tournament in tournament_list:
        tournament.registration_count = len(tournament.entrant_list)
        tournament.current_entry = next(
            (
                entry for entry in tournament.entrant_list
                if entry.user_id == request.user.pk
            ),
            None,
        )
        tournament.is_solo = (
            tournament.play_format == Tournament.PlayFormat.SOLO_SCORE
        )
        tournament.is_solo_ai = (
            tournament.play_format == Tournament.PlayFormat.SOLO_AI
        )
        tournament.supports_tournament_play = (
            tournament.play_format in Tournament.PlayFormat.values
        )
        tournament.can_register = (
            tournament.supports_tournament_play
            and tournament.status == Tournament.Status.LIVE
            and tournament.bracket_started_at is None
            and tournament.current_entry is None
            and tournament.registration_count < tournament.max_players
        )
        tournament.event_standings = []
        if tournament.is_solo_ai:
            tournament.event_standings = list(
                MatchRecord.objects.filter(tournament=tournament)
                .values('user__username')
                .annotate(
                    wins=Count(
                        'pk',
                        filter=Q(result=MatchRecord.Result.WIN),
                    ),
                    draws=Count(
                        'pk',
                        filter=Q(result=MatchRecord.Result.DRAW),
                    ),
                    losses=Count(
                        'pk',
                        filter=Q(result=MatchRecord.Result.LOSS),
                    ),
                )
                .order_by('-wins', '-draws', 'losses', 'user__username')
            )
        for match in tournament.match_list:
            match.current_player_can_play = (
                tournament.status == Tournament.Status.LIVE
                and match.status == TournamentMatch.Status.READY
                and tournament.current_entry is not None
                and tournament.current_entry.pk in (
                    match.entry_a_id,
                    match.entry_b_id,
                )
            )
        tournament.current_player_match = next(
            (
                match
                for match in tournament.match_list
                if match.current_player_can_play
            ),
            None,
        )
        tournament.bracket_rounds = [
            {
                'number': round_number,
                'matches': [
                    match
                    for match in tournament.match_list
                    if match.round_number == round_number
                ],
            }
            for round_number in sorted({
                match.round_number for match in tournament.match_list
            })
        ]
        if tournament.is_solo:
            best_completions = []
            seen_users = set()
            for completion in SudokuCompletion.objects.filter(
                tournament=tournament,
            ).select_related('user').order_by(
                'duration_seconds',
                'mistakes_made',
                'hints_used',
                'completed_at',
            ):
                if completion.user_id in seen_users:
                    continue
                seen_users.add(completion.user_id)
                best_completions.append(completion)
            tournament.solo_leaderboard = best_completions
        else:
            tournament.solo_leaderboard = []
    return render(
        request,
        'games/tournaments.html',
        {
            **get_leaderboard_context(request.user),
            'tournaments': tournament_list,
        },
    )


@login_required
@require_POST
def register_tournament(request, slug):
    tournament = get_object_or_404(
        Tournament,
        slug=slug,
        is_active=True,
    )
    try:
        _, created = register_tournament_entry(
            tournament.pk,
            request.user,
        )
    except TournamentActionError as error:
        messages.error(request, str(error))
    else:
        if created:
            messages.success(request, f'You registered for {tournament.name}.')
        else:
            messages.info(request, 'You are already registered for this tournament.')
    if request.POST.get('from_game') == '1' and tournament.game_id in GAME_ROUTES:
        return redirect(_game_url(tournament.game_id, 'mode'))
    return redirect('games:tournaments')


@login_required
def tournament_match_play(request, tournament_slug, match_id):
    tournament_match = get_object_or_404(
        TournamentMatch.objects.select_related(
            'tournament__game',
            'entry_a__user',
            'entry_b__user',
        ),
        pk=match_id,
        tournament__slug=tournament_slug,
        tournament__is_active=True,
    )
    tournament = tournament_match.tournament
    if (
        tournament.game_id not in HEAD_TO_HEAD_GAMES
        or tournament.play_format != Tournament.PlayFormat.BRACKET
        or tournament.status != Tournament.Status.LIVE
    ):
        raise Http404
    if tournament_match.status != TournamentMatch.Status.READY:
        messages.info(request, 'This tournament match is already complete.')
        return redirect('games:tournaments')

    if tournament_match.entry_a.user_id == request.user.pk:
        opponent_entry = tournament_match.entry_b
    elif tournament_match.entry_b.user_id == request.user.pk:
        opponent_entry = tournament_match.entry_a
    else:
        raise Http404

    _clear_match_state(request)
    game_slug = tournament.game_id
    setup = _new_setup(
        request,
        'pvp',
        game_slug,
    )
    setup['tournament_match_id'] = tournament_match.pk
    setup['player2'] = {
        'name': opponent_entry.user.get_username()[:32],
        'character_id': _profile_character_id(opponent_entry.user),
        'confirmed': True,
        'is_ai': False,
        'account_id': opponent_entry.user_id,
    }
    request.session[SETUP_KEY] = setup
    request.session[MODE_KEY] = 'pvp'
    request.session[GAME_TYPE_KEY] = game_slug
    request.session[TOURNAMENT_MATCH_KEY] = tournament_match.pk
    request.session[COUNTDOWN_KEY] = 'pending'
    return redirect(_game_url(game_slug, 'versus'))


@login_required
def tournament_event_play(request, slug):
    tournament = get_object_or_404(
        Tournament,
        slug=slug,
        game_id=MatchRecord.Game.TIC_TAC_TOE,
        play_format=Tournament.PlayFormat.SOLO_AI,
        status=Tournament.Status.LIVE,
        is_active=True,
    )
    if not TournamentEntry.objects.filter(
        tournament=tournament,
        user=request.user,
    ).exists():
        messages.error(request, 'Register for this tournament before playing its event match.')
        return redirect('games:tournaments')

    _clear_match_state(request)
    request.session[GAME_TYPE_KEY] = MatchRecord.Game.TIC_TAC_TOE
    request.session[MODE_KEY] = 'pvai'
    request.session[TOURNAMENT_EVENT_KEY] = tournament.pk
    return redirect(_game_url(MatchRecord.Game.TIC_TAC_TOE, 'difficulty'))


def _available_tournament_matches(user, game_slug):
    tournament_matches = list(
        TournamentMatch.objects.filter(
            tournament__game_id=game_slug,
            tournament__play_format=Tournament.PlayFormat.BRACKET,
            tournament__is_active=True,
            tournament__status=Tournament.Status.LIVE,
            tournament__bracket_started_at__isnull=False,
            status=TournamentMatch.Status.READY,
        ).filter(
            Q(entry_a__user=user) | Q(entry_b__user=user),
        ).select_related(
            'tournament',
            'entry_a__user',
            'entry_b__user',
        )
    )
    for tournament_match in tournament_matches:
        opponent = (
            tournament_match.entry_b
            if tournament_match.entry_a.user_id == user.pk
            else tournament_match.entry_a
        )
        tournament_match.opponent_name = opponent.user.get_username()
        tournament_match.play_url = reverse(
            'games:tournament_match_play',
            kwargs={
                'tournament_slug': tournament_match.tournament.slug,
                'match_id': tournament_match.pk,
            },
        )
    return tournament_matches


def _available_game_tournaments(user, game_slug, tournament_matches):
    tournaments = list(
        Tournament.objects.filter(
            game_id=game_slug,
            is_active=True,
            status=Tournament.Status.LIVE,
        )
        .annotate(registration_count=Count('entries'))
        .prefetch_related(
            Prefetch(
                'entries',
                queryset=TournamentEntry.objects.filter(user=user),
                to_attr='current_user_entries',
            )
        )
    )
    tournaments_with_ready_matches = {
        tournament_match.tournament_id
        for tournament_match in tournament_matches
    }
    for tournament in tournaments:
        tournament.current_entry = next(
            iter(tournament.current_user_entries),
            None,
        )
        tournament.can_register = (
            tournament.bracket_started_at is None
            and tournament.current_entry is None
            and tournament.registration_count < tournament.max_players
        )
        tournament.has_ready_match = (
            tournament.pk in tournaments_with_ready_matches
        )
        tournament.event_play_url = (
            reverse(
                'games:tournament_event_play',
                kwargs={'slug': tournament.slug},
            )
            if (
                tournament.play_format == Tournament.PlayFormat.SOLO_AI
                and tournament.status == Tournament.Status.LIVE
                and tournament.current_entry
            )
            else None
        )
    return tournaments


@login_required
def mode_selection(request, game_slug=MatchRecord.Game.TIC_TAC_TOE):
    if game_slug not in GAME_SLUGS:
        raise Http404

    if request.method == 'GET' and request.GET.get('new') == '1':
        _clear_match_state(request)
        request.session[GAME_TYPE_KEY] = game_slug
    elif request.session.get(GAME_TYPE_KEY) != game_slug:
        _clear_match_state(request)
        request.session[GAME_TYPE_KEY] = game_slug

    if request.method == 'POST':
        mode = request.POST.get('mode')
        if mode not in GAME_MODES:
            tournament_matches = _available_tournament_matches(
                request.user,
                game_slug,
            )
            return render(
                request,
                'games/mode_selection.html',
                {
                    'error': 'Choose Player vs Player or Player vs AI.',
                    'game_slug': game_slug,
                    'game_title': _game_title(game_slug),
                    'tournament_matches': tournament_matches,
                    'game_tournaments': _available_game_tournaments(
                        request.user,
                        game_slug,
                        tournament_matches,
                    ),
                },
                status=400,
            )

        _clear_match_state(request)
        request.session[GAME_TYPE_KEY] = game_slug
        request.session[MODE_KEY] = mode
        if mode == 'pvp':
            request.session[SETUP_KEY] = _new_setup(
                request,
                mode,
                game_slug,
            )
            if game_slug == MatchRecord.Game.MATH_BATTLE:
                request.session[MODE_KEY] = mode
                return redirect(_game_url(game_slug, 'difficulty'))
            return redirect(_game_url(game_slug, 'versus'))
        return redirect(_game_url(game_slug, 'difficulty'))

    tournament_matches = _available_tournament_matches(
        request.user,
        game_slug,
    )
    return render(
        request,
        'games/mode_selection.html',
        {
            'game_slug': game_slug,
            'game_title': _game_title(game_slug),
            'tournament_matches': tournament_matches,
            'game_tournaments': _available_game_tournaments(
                request.user,
                game_slug,
                tournament_matches,
            ),
        },
    )


@login_required
def difficulty_selection(request, game_slug=MatchRecord.Game.TIC_TAC_TOE):
    if game_slug not in GAME_SLUGS:
        raise Http404
    mode = request.session.get(MODE_KEY)
    if request.session.get(GAME_TYPE_KEY) != game_slug:
        return redirect(_game_url(game_slug, 'mode'))
    if game_slug != MatchRecord.Game.MATH_BATTLE and mode != 'pvai':
        return redirect(_game_url(game_slug, 'mode'))

    selected_difficulty = ''
    setup = _get_setup(request, game_slug=game_slug)
    if setup and setup['mode'] in ('pvai', 'pvp'):
        selected_difficulty = setup['difficulty']

    errors = []
    if request.method == 'POST':
        difficulty = request.POST.get('difficulty', '')
        if difficulty not in DIFFICULTY_LEVELS:
            errors.append('Choose Easy, Medium, or Hard to continue.')
        else:
            tournament_event_id = request.session.get(TOURNAMENT_EVENT_KEY)
            if (
                tournament_event_id is not None
                and not Tournament.objects.filter(
                    pk=tournament_event_id,
                    game_id=MatchRecord.Game.TIC_TAC_TOE,
                    play_format=Tournament.PlayFormat.SOLO_AI,
                    status=Tournament.Status.LIVE,
                    is_active=True,
                    entries__user=request.user,
                ).exists()
            ):
                messages.error(request, 'Your tournament registration is no longer active.')
                _clear_match_state(request)
                return redirect('games:tournaments')

            bagh_human_side = (
                request.session.get(BAGH_HUMAN_SIDE_KEY)
                if game_slug == MatchRecord.Game.BAGH_CHAL
                else None
            )
            _clear_match_state(request)
            request.session[GAME_TYPE_KEY] = game_slug
            request.session[MODE_KEY] = mode or 'pvai'
            if bagh_human_side in ('T', 'G'):
                request.session[BAGH_HUMAN_SIDE_KEY] = bagh_human_side
            setup = _new_setup(
                request,
                mode or 'pvai',
                game_slug,
                difficulty=difficulty,
            )
            if tournament_event_id is not None:
                setup['tournament_event_id'] = tournament_event_id
                request.session[TOURNAMENT_EVENT_KEY] = tournament_event_id
            request.session[SETUP_KEY] = setup
            if _setup_ready(setup):
                request.session[COUNTDOWN_KEY] = 'pending'
                return redirect(_game_url(game_slug, 'versus'))
            return redirect(_game_url(game_slug, 'mode'))

    return render(
        request,
        'games/difficulty_selection.html',
        {
            'difficulties': DIFFICULTY_LABELS,
            'selected_difficulty': selected_difficulty,
            'game_slug': game_slug,
            'game_title': _game_title(game_slug),
            'back_url': reverse(_game_url(game_slug, 'mode')),
            'errors': errors,
        },
        status=400 if errors else 200,
    )
@login_required
def character_selection(request, game_slug=MatchRecord.Game.TIC_TAC_TOE):
    if game_slug not in GAME_SLUGS:
        raise Http404

    if request.method == 'GET' and request.GET.get('new') == '1':
        _clear_match_state(request)
        request.session[GAME_TYPE_KEY] = game_slug
        return redirect(_game_url(game_slug, 'mode'))

    setup = _get_setup(request, game_slug=game_slug)
    if setup is None or not _setup_ready(setup):
        return redirect(_game_url(game_slug, 'mode'))
    return redirect(_game_url(game_slug, 'versus'))


@login_required
def versus(request, game_slug=MatchRecord.Game.TIC_TAC_TOE):
    if game_slug not in GAME_SLUGS:
        raise Http404

    setup = _get_setup(
        request,
        require_ready=True,
        game_slug=game_slug,
    )
    if setup is None:
        return redirect(_game_url(game_slug, 'mode'))

    started_at = request.session.get(GAME_STARTED_KEY)
    game_key = (
        RPS_GAME_KEY
        if game_slug == MatchRecord.Game.ROCK_PAPER_SCISSORS
        else MATH_GAME_KEY
        if game_slug == MatchRecord.Game.MATH_BATTLE
        else BAGH_GAME_KEY
        if game_slug == MatchRecord.Game.BAGH_CHAL
        else DANDI_GAME_KEY
        if game_slug == MatchRecord.Game.DANDIBIYO
        else GAME_KEY
    )
    game = request.session.get(game_key)
    if _valid_countdown_started_at(started_at) and isinstance(game, dict):
        if (
            game.get('winner')
            or game.get('is_draw')
            or game.get('phase') == 'complete'
        ):
            return redirect(_game_url(game_slug, 'result'))
        return redirect(_game_url(game_slug, 'play'))

    countdown_started_at = request.session.get(COUNTDOWN_KEY)
    if not _valid_countdown_started_at(countdown_started_at):
        countdown_started_at = time.time()
        request.session[COUNTDOWN_KEY] = countdown_started_at

    players = _get_players(setup)
    return render(
        request,
        'games/versus.html',
        {
            'players': players,
            'mode': setup['mode'],
            'difficulty_label': DIFFICULTY_LABELS.get(setup['difficulty']),
            'game_slug': game_slug,
            'game_title': _game_title(game_slug),
            'start_url': reverse(_game_url(game_slug, 'start')),
            'countdown_started_at': f'{countdown_started_at:.6f}',
            'countdown_elapsed': f'{max(0, time.time() - countdown_started_at):.6f}',
        },
    )


@login_required
@require_POST
def start_game(request, game_slug=MatchRecord.Game.TIC_TAC_TOE):
    if game_slug not in GAME_SLUGS:
        raise Http404

    setup = _get_setup(
        request,
        require_ready=True,
        game_slug=game_slug,
    )
    if setup is None:
        return redirect(_game_url(game_slug, 'mode'))

    started_at = request.session.get(GAME_STARTED_KEY)
    game_key = (
        RPS_GAME_KEY
        if game_slug == MatchRecord.Game.ROCK_PAPER_SCISSORS
        else MATH_GAME_KEY
        if game_slug == MatchRecord.Game.MATH_BATTLE
        else GAME_KEY
    )
    game = request.session.get(game_key)
    if _valid_countdown_started_at(started_at) and isinstance(game, dict):
        return redirect(
            _game_url(
                game_slug,
                'result' if game.get('winner') or game.get('is_draw') else 'play',
            )
        )

    countdown_started_at = request.session.get(COUNTDOWN_KEY)
    if not _valid_countdown_started_at(countdown_started_at):
        messages.error(request, 'The match countdown has not started yet.')
        return redirect(_game_url(game_slug, 'versus'))
    if time.time() < countdown_started_at + COUNTDOWN_SECONDS:
        messages.info(request, 'Wait for the countdown to finish before playing.')
        return redirect(_game_url(game_slug, 'versus'))

    if game_slug == MatchRecord.Game.ROCK_PAPER_SCISSORS:
        users = _rps_user_accounts(request)
        if not _has_minimum_rps_balance(users):
            messages.error(
                request,
                'The authenticated RPS player needs at least 2 PlayCoins to start.',
            )
            return redirect(_game_url(game_slug, 'mode'))
        request.session[RPS_GAME_KEY] = new_rps_match(
            setup['mode'],
            setup['difficulty'],
        )
        request.session[RPS_MATCH_ID_KEY] = str(uuid.uuid4())
    elif game_slug == MatchRecord.Game.MATH_BATTLE:
        if not _has_minimum_rps_balance([request.user]):
            messages.error(
                request,
                'You need at least 2 PlayCoins to start Math Battle.',
            )
            return redirect(_game_url(game_slug, 'mode'))
        request.session[MATH_GAME_KEY] = new_math_match(
            setup['mode'],
            setup['difficulty'],
        )
        request.session[MATH_MATCH_ID_KEY] = str(uuid.uuid4())
    else:
        request.session[GAME_KEY] = new_game()
        request.session[MATCH_ID_KEY] = str(uuid.uuid4())
    request.session[GAME_STARTED_KEY] = time.time()
    request.session[SCORES_KEY] = {'X': 0, 'O': 0, 'draws': 0}
    return redirect(_game_url(game_slug, 'play'))


@login_required
@require_POST
def play_again(request, game_slug=MatchRecord.Game.TIC_TAC_TOE):
    if game_slug not in GAME_SLUGS:
        raise Http404
    setup = _get_setup(
        request,
        require_ready=True,
        game_slug=game_slug,
    )
    if setup is None:
        return redirect(_game_url(game_slug, 'mode'))

    game_key = (
        RPS_GAME_KEY
        if game_slug == MatchRecord.Game.ROCK_PAPER_SCISSORS
        else MATH_GAME_KEY
        if game_slug == MatchRecord.Game.MATH_BATTLE
        else GAME_KEY
    )
    game = request.session.get(game_key)
    if not isinstance(game, dict):
        return redirect(_game_url(game_slug, 'versus'))

    tournament_match_id = request.session.get(TOURNAMENT_MATCH_KEY)
    if tournament_match_id is not None:
        tournament_match = TournamentMatch.objects.filter(
            pk=tournament_match_id,
        ).first()
        if (
            tournament_match is None
            or tournament_match.status == TournamentMatch.Status.COMPLETED
        ):
            _clear_match_state(request)
            messages.info(request, 'Return to the tournament to view your bracket.')
            return redirect('games:tournaments')

    completed = bool(game.get('winner') or game.get('is_draw'))
    if (
        game_slug == MatchRecord.Game.ROCK_PAPER_SCISSORS
        and completed
        and not _has_minimum_rps_balance(_rps_user_accounts(request))
    ):
        messages.error(
            request,
            'The authenticated RPS player needs at least 2 PlayCoins before a rematch.',
        )
        return redirect(_game_url(game_slug, 'result'))
    if (
        game_slug == MatchRecord.Game.MATH_BATTLE
        and completed
        and not _has_minimum_rps_balance([request.user])
    ):
        messages.error(
            request,
            'You need at least 2 PlayCoins before a Math Battle rematch.',
        )
        return redirect(_game_url(game_slug, 'result'))

    _clear_round_state(request)
    if completed:
        request.session[SCORES_KEY] = {'X': 0, 'O': 0, 'draws': 0}
    return redirect(_game_url(game_slug, 'versus'))


@login_required
def play(request, game_slug=MatchRecord.Game.TIC_TAC_TOE):
    if game_slug not in GAME_SLUGS:
        raise Http404
    setup = _get_setup(
        request,
        require_ready=True,
        game_slug=game_slug,
    )
    if game_slug == MatchRecord.Game.MATH_BATTLE:
        game = request.session.get(MATH_GAME_KEY)
        if setup is None:
            return redirect(_game_url(game_slug, 'mode'))
        if not _valid_countdown_started_at(request.session.get(GAME_STARTED_KEY)):
            return redirect(_game_url(game_slug, 'versus'))
        if not isinstance(game, dict):
            return redirect(_game_url(game_slug, 'versus'))
        game = resolve_if_ready(game)
        request.session[MATH_GAME_KEY] = game
        if game.get('winner') or game.get('is_draw'):
            return redirect(_game_url(game_slug, 'result'))
        players = _get_players(setup)
        return render(
            request,
            'games/math_battle_play.html',
            {
                'game': game,
                'players': players,
                'mode': setup['mode'],
                'difficulty_label': DIFFICULTY_LABELS.get(setup['difficulty']),
                'move_url': reverse(_game_url(game_slug, 'move')),
                'resolve_url': reverse(_game_url(game_slug, 'resolve')),
                'next_url': reverse(_game_url(game_slug, 'next')),
                'game_title': _game_title(game_slug),
                'question_time_limit': QUESTION_TIME_LIMIT,
                'ai_answer_at': game.get('ai_answer_at'),
                'round_result': game.get('round_result'),
            },
        )

    if game_slug == MatchRecord.Game.ROCK_PAPER_SCISSORS:
        game = request.session.get(RPS_GAME_KEY)
        if setup is None:
            return redirect(_game_url(game_slug, 'mode'))
        if not _valid_countdown_started_at(
            request.session.get(GAME_STARTED_KEY)
        ) or not isinstance(game, dict):
            return redirect(_game_url(game_slug, 'versus'))
        if game.get('winner') or game.get('is_draw'):
            return redirect(_game_url(game_slug, 'result'))

        players = _get_players(setup)
        return render(
            request,
            'games/rock_paper_scissors_play.html',
            {
                'game': game,
                'players': players,
                'choice_labels': CHOICE_LABELS,
                'choices': tuple(
                    {'id': choice, 'label': CHOICE_LABELS[choice]}
                    for choice in RPS_CHOICES
                ),
                'difficulty_label': DIFFICULTY_LABELS.get(setup['difficulty']),
                'move_url': reverse(_game_url(game_slug, 'move')),
                'game_title': _game_title(game_slug),
                'round_result': _rps_round_context(
                    game.get('round_result'),
                    players,
                ),
            },
        )

    game = request.session.get(GAME_KEY)
    if setup is None:
        return redirect(_game_url(game_slug, 'mode'))
    if not _valid_countdown_started_at(request.session.get(GAME_STARTED_KEY)):
        return redirect(_game_url(game_slug, 'versus'))
    if not isinstance(game, dict):
        return redirect(_game_url(game_slug, 'versus'))
    if game.get('winner') or game.get('is_draw'):
        return redirect(_game_url(game_slug, 'result'))

    players = _get_players(setup)
    scores = request.session.get(SCORES_KEY, {'X': 0, 'O': 0, 'draws': 0})
    current_player = players.get(game.get('current_player'))
    return render(
        request,
        'games/play.html',
        {
            'game': game,
            'players': players,
            'current_player': current_player,
            'scores': scores,
            'mode': setup['mode'],
            'difficulty_label': DIFFICULTY_LABELS.get(setup['difficulty']),
            'game_title': _game_title(game_slug),
        },
    )


@login_required
@require_POST
def make_move(request):
    setup = _get_setup(
        request,
        require_ready=True,
        game_slug=MatchRecord.Game.TIC_TAC_TOE,
    )
    game = request.session.get(GAME_KEY)
    if setup is None:
        return redirect('games:mode_selection')
    if not _valid_countdown_started_at(request.session.get(GAME_STARTED_KEY)):
        messages.error(request, 'Moves are unavailable until the match countdown ends.')
        return redirect('games:versus')
    if not isinstance(game, dict):
        return redirect('games:versus')
    if setup['mode'] == 'pvai' and game.get('current_player') != 'X':
        messages.error(request, 'Only the human player can make this move.')
        return redirect('games:play')

    try:
        cell = int(request.POST.get('cell', ''))
    except (TypeError, ValueError):
        messages.error(request, 'Choose a valid board cell.')
        return redirect('games:play')

    try:
        updated_game = play_move(game, cell)
        if (
            setup['mode'] == 'pvai'
            and not updated_game['winner']
            and not updated_game['is_draw']
        ):
            ai_cell = choose_move(updated_game, setup['difficulty'])
            updated_game = play_move(updated_game, ai_cell)
    except InvalidMove as error:
        messages.error(request, str(error))
        return redirect('games:play')

    request.session[GAME_KEY] = updated_game
    if updated_game['winner'] or updated_game['is_draw']:
        try:
            record_created = _record_completed_match(
                request,
                setup,
                updated_game,
            )
        except TournamentActionError as error:
            messages.error(request, str(error))
            _clear_match_state(request)
            return redirect('games:tournaments')
        if record_created:
            scores = request.session.get(SCORES_KEY, {'X': 0, 'O': 0, 'draws': 0})
            if updated_game['winner']:
                scores[updated_game['winner']] = scores.get(updated_game['winner'], 0) + 1
            else:
                scores['draws'] = scores.get('draws', 0) + 1
            request.session[SCORES_KEY] = scores
        return redirect('games:result')
    return redirect('games:play')


@login_required
@require_POST
def math_move(request):
    setup = _get_setup(
        request,
        require_ready=True,
        game_slug=MatchRecord.Game.MATH_BATTLE,
    )
    if setup is None:
        return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'mode'))
    if not _valid_countdown_started_at(request.session.get(GAME_STARTED_KEY)):
        messages.error(request, 'Answers are unavailable until the countdown ends.')
        return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'versus'))

    game = request.session.get(MATH_GAME_KEY)
    if not isinstance(game, dict):
        return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'versus'))
    game = resolve_if_ready(game)
    if game['resolved'] or game['winner'] or game['is_draw']:
        request.session[MATH_GAME_KEY] = game
        return redirect(
            _game_url(
                MatchRecord.Game.MATH_BATTLE,
                'result' if game['winner'] or game['is_draw'] else 'play',
            )
        )

    slot = request.POST.get('player_slot')
    if slot == 'player1':
        mark = 'X'
    elif slot == 'player2' and setup['mode'] == 'pvp':
        mark = 'O'
    else:
        messages.error(request, 'Only an assigned local player can submit an answer.')
        return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'play'))

    try:
        answer_index = int(request.POST.get('answer_index', ''))
        game = lock_answer(game, mark, answer_index)
    except (TypeError, ValueError, InvalidMathState) as error:
        messages.error(request, str(error))
        return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'play'))

    request.session[MATH_GAME_KEY] = game
    return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'play'))


@login_required
@require_POST
def math_resolve(request):
    setup = _get_setup(
        request,
        require_ready=True,
        game_slug=MatchRecord.Game.MATH_BATTLE,
    )
    if setup is None:
        return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'mode'))
    game = request.session.get(MATH_GAME_KEY)
    if not isinstance(game, dict):
        return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'versus'))
    game = resolve_if_ready(game)
    request.session[MATH_GAME_KEY] = game
    if game['winner'] or game['is_draw']:
        return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'result'))
    return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'play'))


@login_required
@require_POST
def math_next_question(request):
    setup = _get_setup(
        request,
        require_ready=True,
        game_slug=MatchRecord.Game.MATH_BATTLE,
    )
    if setup is None:
        return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'mode'))
    game = request.session.get(MATH_GAME_KEY)
    if not isinstance(game, dict):
        return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'versus'))
    try:
        game = next_math_question(game)
    except InvalidMathState as error:
        messages.error(request, str(error))
        return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'play'))
    request.session[MATH_GAME_KEY] = game
    return redirect(_game_url(MatchRecord.Game.MATH_BATTLE, 'play'))


@login_required
@require_POST
def rps_move(request):
    game_slug = MatchRecord.Game.ROCK_PAPER_SCISSORS
    setup = _get_setup(
        request,
        require_ready=True,
        game_slug=game_slug,
    )
    if setup is None:
        return redirect(_game_url(game_slug, 'mode'))
    if not _valid_countdown_started_at(
        request.session.get(GAME_STARTED_KEY)
    ):
        messages.error(request, 'Choices are unavailable until the countdown ends.')
        return redirect(_game_url(game_slug, 'versus'))

    game = request.session.get(RPS_GAME_KEY)
    if not isinstance(game, dict):
        return redirect(_game_url(game_slug, 'versus'))
    if game.get('winner') or game.get('is_draw'):
        return redirect(_game_url(game_slug, 'result'))

    action = request.POST.get('action')
    if action == 'next_round':
        try:
            request.session[RPS_GAME_KEY] = next_rps_round(game)
        except InvalidChoice as error:
            messages.error(request, str(error))
            return redirect(_game_url(game_slug, 'play'))
        return redirect(_game_url(game_slug, 'play'))

    if action != 'choose':
        messages.error(request, 'Choose a valid Rock Paper Scissors action.')
        return redirect(_game_url(game_slug, 'play'))

    slot = request.POST.get('player_slot')
    if slot == 'player1':
        mark = 'X'
    elif slot == 'player2' and setup['mode'] == 'pvp':
        mark = 'O'
    else:
        messages.error(request, 'Only the assigned human player can choose.')
        return redirect(_game_url(game_slug, 'play'))

    try:
        if not _has_minimum_rps_balance(_rps_user_accounts(request)):
            messages.error(
                request,
                'The authenticated RPS player needs at least 2 PlayCoins to continue.',
            )
            return redirect(_game_url(game_slug, 'play'))
        game = lock_choice(game, mark, request.POST.get('choice'))
    except InvalidChoice as error:
        messages.error(request, str(error))
        return redirect(_game_url(game_slug, 'play'))
    except Http404 as error:
        messages.error(request, str(error))
        return redirect(_game_url(game_slug, 'mode'))

    request.session[RPS_GAME_KEY] = game
    if game.get('winner') or game.get('is_draw'):
        return redirect(_game_url(game_slug, 'result'))
    return redirect(_game_url(game_slug, 'play'))


@login_required
def result(request, game_slug=MatchRecord.Game.TIC_TAC_TOE):
    if game_slug not in GAME_SLUGS:
        raise Http404
    setup = _get_setup(
        request,
        require_ready=True,
        game_slug=game_slug,
    )
    game = request.session.get(
        RPS_GAME_KEY
        if game_slug == MatchRecord.Game.ROCK_PAPER_SCISSORS
        else MATH_GAME_KEY
        if game_slug == MatchRecord.Game.MATH_BATTLE
        else GAME_KEY
    )
    if setup is None:
        return redirect(_game_url(game_slug, 'mode'))
    if not _valid_countdown_started_at(request.session.get(GAME_STARTED_KEY)):
        return redirect(_game_url(game_slug, 'versus'))
    if not isinstance(game, dict):
        return redirect(_game_url(game_slug, 'versus'))
    if not game.get('winner') and not game.get('is_draw'):
        return redirect(_game_url(game_slug, 'play'))

    tournament_match_id = request.session.get(TOURNAMENT_MATCH_KEY)
    tournament_match = (
        TournamentMatch.objects.select_related(
            'entry_a__user',
            'entry_b__user',
            'winner__user',
        ).filter(pk=tournament_match_id).first()
        if tournament_match_id is not None
        else None
    )
    tournament_event_id = setup.get('tournament_event_id')
    tournament_event = (
        Tournament.objects.filter(
            pk=tournament_event_id,
            game_id=game_slug,
            play_format=Tournament.PlayFormat.SOLO_AI,
            status=Tournament.Status.LIVE,
            is_active=True,
            entries__user=request.user,
        ).first()
        if tournament_event_id is not None
        else None
    )
    players = _get_players(setup)
    rps_rounds = []
    if game_slug == MatchRecord.Game.ROCK_PAPER_SCISSORS:
        if not request.session.get(RPS_SETTLED_KEY):
            try:
                _record_rps_match(request, setup, game)
            except TournamentActionError as error:
                messages.error(request, str(error))
                _clear_match_state(request)
                return redirect('games:tournaments')
            except InsufficientFunds:
                messages.error(
                    request,
                    'Your PlayCoins balance changed during the match. Add at least 2 PlayCoins to settle the result.',
                )
            else:
                request.session[RPS_SETTLED_KEY] = True
        rps_rounds = [
            _rps_round_context(round_result, players)
            for round_result in game.get('rounds', [])
        ]
    if game_slug == MatchRecord.Game.MATH_BATTLE:
        if not request.session.get(MATH_SETTLED_KEY):
            try:
                _record_math_match(request, setup, game)
            except TournamentActionError as error:
                messages.error(request, str(error))
                _clear_match_state(request)
                return redirect('games:tournaments')
            except InsufficientFunds:
                messages.error(
                    request,
                    'Your PlayCoins balance changed during the match. Add at least 2 PlayCoins to settle the result.',
                )
            else:
                request.session[MATH_SETTLED_KEY] = True
    if tournament_match:
        tournament_match.refresh_from_db()
    winner = None
    defeated = None
    victory = None
    if not game.get('is_draw'):
        winner = players.get(game.get('winner'))
        if winner is None:
            raise Http404('The completed game has an invalid winner.')
        defeated = players['O' if winner['mark'] == 'X' else 'X']
        victory = CHARACTER_VICTORIES.get(
            winner['character'].slug,
            {
                'nepali_name': winner['character'].name,
                'quote': VICTORY_MESSAGE,
            },
        )
    if game.get('is_draw'):
        result_outcome = 'draw'
        result_caption = 'EVENLY MATCHED'
    elif winner['mark'] == 'X':
        result_outcome = 'win'
        result_caption = 'PLAYER VICTORIOUS'
    elif winner['is_ai']:
        result_outcome = 'loss'
        result_caption = 'AI VICTORIOUS'
    else:
        result_outcome = 'loss'
        result_caption = 'PLAYER 2 VICTORIOUS'
    result_scores = (
        game.get('scores')
        if game_slug in (
            MatchRecord.Game.ROCK_PAPER_SCISSORS,
            MatchRecord.Game.MATH_BATTLE,
        )
        else request.session.get(SCORES_KEY, {'X': 0, 'O': 0})
    )
    mode_label = (
        'PLAYER VS AI'
        if setup['mode'] == 'pvai'
        else 'PLAYER VS PLAYER'
    )
    if setup.get('difficulty'):
        mode_label = f"{mode_label} · {setup['difficulty'].upper()}"

    return render(
        request,
        'games/result.html',
        {
            'game': game,
            'players': players,
            'ordered_players': (players['X'], players['O']),
            'winner': winner,
            'defeated': defeated,
            'result_outcome': result_outcome,
            'result_caption': result_caption,
            'victory': victory,
            'victory_message': VICTORY_MESSAGE,
            'defeated_message': DEFEATED_MESSAGE,
            'draw_message': DRAW_MESSAGE,
            'result_scores': result_scores,
            'game_slug': game_slug,
            'game_title': _game_title(game_slug),
            'mode_label': mode_label,
            'is_rps': game_slug == MatchRecord.Game.ROCK_PAPER_SCISSORS,
            'is_math': game_slug == MatchRecord.Game.MATH_BATTLE,
            'rps_rounds': rps_rounds,
            'play_again_url': reverse(_game_url(game_slug, 'play_again')),
            'tournament_match': tournament_match,
            'is_tournament_match': tournament_match is not None,
            'tournament_event': tournament_event,
            'is_tournament_event': tournament_event is not None,
        },
    )
