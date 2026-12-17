import json
import time
import uuid

from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.models import Avatar, PlayerProfile

from .engines.sudoku import (
    CELL_COUNT,
    DIFFICULTY_CLUES,
    conflicting_cells,
    generate_puzzle,
    is_complete,
)
from .models import SudokuCompletion, Tournament

SUDOKU_STATE_KEY = 'playroom.sudoku.state'
HINT_LIMIT = 3
DIFFICULTY_LABELS = {
    'easy': 'Easy',
    'medium': 'Medium',
    'hard': 'Hard',
}


def _elapsed(state, now=None):
    now = time.time() if now is None else now
    paused_at = state.get('paused_at')
    end = paused_at if paused_at is not None else now
    return max(0, int(end - state['started_at'] - state['paused_seconds']))


def _client_state(state, now=None):
    values = state['values']
    return {
        'cells': values,
        'clues': state['clues'],
        'filled': sum(value != 0 for value in values),
        'elapsed': _elapsed(state, now),
        'difficulty': state['difficulty'],
        'hints': state['hints'],
        'hint_limit': HINT_LIMIT,
        'mistakes': state['mistakes'],
        'mistake_checking': state['mistake_checking'],
        'paused': state['paused_at'] is not None,
        'completed': state['completed'],
        'tournament_name': state.get('tournament_name', ''),
    }


def _valid_state(state, user):
    return (
        isinstance(state, dict)
        and state.get('owner_id') == user.pk
        and state.get('difficulty') in DIFFICULTY_CLUES
        and isinstance(state.get('values'), list)
        and len(state['values']) == CELL_COUNT
        and isinstance(state.get('solution'), list)
        and len(state['solution']) == CELL_COUNT
        and isinstance(state.get('clues'), list)
        and len(state['clues']) == CELL_COUNT
    )


def _start_puzzle(request, difficulty, tournament=None):
    puzzle, solution = generate_puzzle(difficulty)
    now = time.time()
    request.session[SUDOKU_STATE_KEY] = {
        'owner_id': request.user.pk,
        'difficulty': difficulty,
        'values': list(puzzle),
        'clues': [value != 0 for value in puzzle],
        'solution': list(solution),
        'started_at': now,
        'paused_seconds': 0,
        'paused_at': None,
        'hints': 0,
        'mistakes': 0,
        'mistake_checking': False,
        'completed': False,
        'completion_id': str(uuid.uuid4()),
        'tournament_id': tournament.pk if tournament else None,
        'tournament_name': tournament.name if tournament else '',
    }


@login_required
def sudoku_start(request):
    errors = []
    selected_difficulty = ''
    selected_tournament_id = request.GET.get('tournament', '')
    tournaments = list(
        Tournament.objects.filter(
            game_id='sudoku',
            play_format=Tournament.PlayFormat.SOLO_SCORE,
            status=Tournament.Status.LIVE,
            is_active=True,
            entries__user=request.user,
        ).order_by('sort_order', 'starts_at')
    )
    if request.method == 'POST':
        selected_difficulty = request.POST.get('difficulty', '')
        if selected_difficulty not in DIFFICULTY_CLUES:
            errors.append('Choose Easy, Medium, or Hard to start a puzzle.')
        else:
            selected_tournament_id = request.POST.get('tournament', '')
            tournament = None
            if selected_tournament_id:
                tournament = next(
                    (
                        event for event in tournaments
                        if str(event.pk) == selected_tournament_id
                    ),
                    None,
                )
                if tournament is None:
                    errors.append(
                        'Choose a live Sudoku event you have registered for.',
                    )
            if not errors:
                _start_puzzle(request, selected_difficulty, tournament)
                return redirect('games:sudoku_play')

    return render(
        request,
        'games/sudoku_start.html',
        {
            'difficulties': DIFFICULTY_LABELS,
            'selected_difficulty': selected_difficulty,
            'tournaments': tournaments,
            'selected_tournament_id': selected_tournament_id,
            'errors': errors,
        },
        status=400 if errors else 200,
    )


@login_required
def sudoku_play(request):
    state = request.session.get(SUDOKU_STATE_KEY)
    if not _valid_state(state, request.user):
        return redirect('games:sudoku_start')
    if state['completed']:
        return redirect('games:sudoku_result')
    rows = [
        [
            (index, state['values'][index], state['clues'][index])
            for index in range(start, start + 9)
        ]
        for start in range(0, CELL_COUNT, 9)
    ]
    return render(
        request,
        'games/sudoku_play.html',
        {
            'rows': rows,
            'state': _client_state(state),
            'tournament_name': state.get('tournament_name', ''),
            'action_url': reverse('games:sudoku_action'),
        },
    )


@login_required
def sudoku_result(request):
    state = request.session.get(SUDOKU_STATE_KEY)
    if not _valid_state(state, request.user):
        return redirect('games:sudoku_start')
    if not state.get('completed'):
        return redirect('games:sudoku_play')

    try:
        completion_id = uuid.UUID(str(state.get('completion_id')))
    except (TypeError, ValueError, AttributeError) as error:
        raise Http404('The completed Sudoku puzzle has an invalid result.') from error

    completion = get_object_or_404(
        SudokuCompletion.objects.select_related('tournament'),
        completion_id=completion_id,
        user=request.user,
    )
    profile = (
        PlayerProfile.objects.filter(user=request.user)
        .select_related('avatar')
        .first()
    )
    character = (
        profile.avatar
        if profile and profile.avatar_id and profile.avatar.is_active
        else Avatar.objects.filter(is_active=True).first()
    )
    if character is None:
        raise Http404('No active avatar is available for the result screen.')

    tournament = None
    if completion.tournament_id:
        tournament = Tournament.objects.filter(
            pk=completion.tournament_id,
            game_id='sudoku',
            play_format=Tournament.PlayFormat.SOLO_SCORE,
            status=Tournament.Status.LIVE,
            is_active=True,
            entries__user=request.user,
        ).first()

    minutes, seconds = divmod(completion.duration_seconds, 60)
    play_again_url = reverse('games:sudoku_start')
    if tournament:
        play_again_url = f'{play_again_url}?tournament={tournament.pk}'

    return render(
        request,
        'games/result.html',
        {
            'is_sudoku': True,
            'result_outcome': 'win',
            'game_title': 'Sudoku',
            'sudoku_player': {
                'name': request.user.get_username(),
                'character': character,
            },
            'sudoku_stats': {
                'duration': f'{minutes:02d}:{seconds:02d}',
                'difficulty': completion.get_difficulty_display(),
                'mistakes': completion.mistakes_made,
                'hints': completion.hints_used,
                'tournament_name': completion.tournament.name
                if completion.tournament_id
                else '',
            },
            'is_tournament_event': tournament is not None,
            'sudoku_tournament': tournament,
            'play_again_url': play_again_url,
        },
    )


def _save_completion(request, state):
    if state['completed'] or not is_complete(state['values'], state['solution']):
        return False
    elapsed = _elapsed(state)
    tournament = None
    tournament_id = state.get('tournament_id')
    if tournament_id is not None:
        tournament = Tournament.objects.filter(
            pk=tournament_id,
            game_id='sudoku',
            play_format=Tournament.PlayFormat.SOLO_SCORE,
            status=Tournament.Status.LIVE,
            is_active=True,
            entries__user=request.user,
        ).first()
    SudokuCompletion.objects.get_or_create(
        completion_id=state['completion_id'],
        defaults={
            'user': request.user,
            'tournament': tournament,
            'difficulty': state['difficulty'],
            'duration_seconds': elapsed,
            'hints_used': state['hints'],
            'mistakes_made': state['mistakes'],
        },
    )
    state['completed'] = True
    if tournament is None:
        state['tournament_id'] = None
        state['tournament_name'] = ''
    request.session[SUDOKU_STATE_KEY] = state
    return True


@login_required
@require_POST
def sudoku_action(request):
    state = request.session.get(SUDOKU_STATE_KEY)
    if not _valid_state(state, request.user):
        return JsonResponse({'error': 'Start a Sudoku puzzle first.'}, status=400)

    try:
        payload = json.loads(request.body)
    except (TypeError, ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'The Sudoku action was not valid JSON.'}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({'error': 'The Sudoku action must be an object.'}, status=400)

    action = payload.get('action')
    now = time.time()
    message = ''
    if action == 'move':
        if state['paused_at'] is not None or state['completed']:
            return JsonResponse({'error': 'Resume the puzzle before entering a number.'}, status=400)
        index = payload.get('index')
        value = payload.get('value')
        if (
            not isinstance(index, int)
            or isinstance(index, bool)
            or not 0 <= index < CELL_COUNT
            or state['clues'][index]
            or (
                value is not None
                and (
                    not isinstance(value, int)
                    or isinstance(value, bool)
                    or value not in range(1, 10)
                )
            )
        ):
            return JsonResponse({'error': 'That Sudoku entry is not allowed.'}, status=400)
        if value is not None and state['mistake_checking'] and value != state['solution'][index]:
            state['mistakes'] += 1
            message = 'That number does not match this cell. Try another.'
        else:
            state['values'][index] = value or 0
            if value:
                conflicts = conflicting_cells(state['values'], index, value)
                if conflicts:
                    message = 'This number duplicates another value in its row, column, or box.'
        _save_completion(request, state)
    elif action == 'hint':
        if state['paused_at'] is not None or state['completed']:
            return JsonResponse({'error': 'Resume the puzzle before using a hint.'}, status=400)
        if state['hints'] >= HINT_LIMIT:
            return JsonResponse({'error': 'No hints remain for this puzzle.'}, status=400)
        empty_cells = [index for index, value in enumerate(state['values']) if not value]
        if empty_cells:
            index = empty_cells[0]
            state['values'][index] = state['solution'][index]
            state['hints'] += 1
            message = 'A correct number has been revealed.'
            _save_completion(request, state)
    elif action == 'mistake_checking':
        if not isinstance(payload.get('enabled'), bool):
            return JsonResponse({'error': 'Choose whether mistake checking is on or off.'}, status=400)
        state['mistake_checking'] = payload['enabled']
    elif action == 'pause':
        if state['paused_at'] is None and not state['completed']:
            state['paused_at'] = now
    elif action == 'resume':
        if state['paused_at'] is not None and not state['completed']:
            state['paused_seconds'] += max(0, now - state['paused_at'])
            state['paused_at'] = None
    elif action == 'restart':
        state['values'] = [
            int(value) if clue else 0
            for value, clue in zip(state['values'], state['clues'])
        ]
        state['started_at'] = now
        state['paused_seconds'] = 0
        state['paused_at'] = None
        state['hints'] = 0
        state['mistakes'] = 0
        state['completed'] = False
        state['completion_id'] = str(uuid.uuid4())
        message = 'Puzzle restarted.'
    else:
        return JsonResponse({'error': 'Choose a valid Sudoku action.'}, status=400)

    request.session[SUDOKU_STATE_KEY] = state
    response = _client_state(state, now)
    response['message'] = message
    response['conflicts'] = []
    if action == 'move' and value:
        response['conflicts'] = conflicting_cells(state['values'], index, value)
        if response['conflicts']:
            response['conflicts'].append(index)
    return JsonResponse(response)
