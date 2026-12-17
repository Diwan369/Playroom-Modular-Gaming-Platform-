import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import views
from .engines.bhurunge import (
    DIRECTIONS,
    LAUNCH_COUNTDOWN_SECONDS,
    MULTIPLIERS,
    ROTATIONS,
    SELECTION_SECONDS,
    finalize_selections,
    longest_spin_winner,
    new_bhurunge_state,
    selections_complete,
    spin_duration,
    direction_angle,
    valid_player_direction,
)
from .models import MatchRecord

BHURUNGE_STATE_KEY = views.BHURUNGE_STATE_KEY


@login_required
def mode_selection(request):
    game_slug = MatchRecord.Game.BHURUNGE
    if request.method == 'GET' and request.GET.get('new') == '1':
        views._clear_match_state(request)
        request.session.pop(BHURUNGE_STATE_KEY, None)
        request.session[views.GAME_TYPE_KEY] = game_slug
    elif request.session.get(views.GAME_TYPE_KEY) != game_slug:
        views._clear_match_state(request)
        request.session.pop(BHURUNGE_STATE_KEY, None)
        request.session[views.GAME_TYPE_KEY] = game_slug

    if request.method == 'POST':
        if request.POST.get('mode') != 'pvp':
            return render(request, 'games/bhurunge_mode_selection.html', {
                'error': 'Bhurunge is available as a local two-player preview only. AI play is not enabled.',
            }, status=400)
        views._clear_match_state(request)
        request.session.pop(BHURUNGE_STATE_KEY, None)
        request.session[views.GAME_TYPE_KEY] = game_slug
        request.session[views.MODE_KEY] = 'pvp'
        request.session[views.SETUP_KEY] = views._new_setup(
            request,
            'pvp',
            game_slug,
        )
        return redirect('games:bhurunge_versus')

    return render(request, 'games/bhurunge_mode_selection.html')


@login_required
def versus(request):
    request.session.pop(views.LEGACY_BHURUNGE_STATE_KEY, None)
    setup = views._get_setup(
        request,
        require_ready=True,
        game_slug=MatchRecord.Game.BHURUNGE,
    )
    if setup is None or setup['mode'] != 'pvp':
        return redirect('games:bhurunge_mode_selection')

    state = request.session.get(BHURUNGE_STATE_KEY)
    if (
        request.GET.get('new') == '1'
        or not isinstance(state, dict)
        or state.get('owner_id') != request.user.pk
        or state.get('rules_version') != 1
    ):
        state = new_bhurunge_state()
        state['owner_id'] = request.user.pk
        request.session[BHURUNGE_STATE_KEY] = state
    elif state.get('phase') == 'complete':
        return redirect('games:bhurunge_result')

    players = views._get_players(setup)
    selection_players = [
        {
            'mark': mark,
            'player': players[mark],
            'accent': 'blue' if mark == 'X' else 'red',
            'slot_label': 'PLAYER 1 · X' if mark == 'X' else 'PLAYER 2 · O',
        }
        for mark in ('X', 'O')
    ]
    return render(request, 'games/bhurunge_play.html', {
        'players': players,
        'selection_players': selection_players,
        'arena_players': [
            {'mark': mark, 'player': players[mark], 'accent': 'blue' if mark == 'X' else 'red'}
            for mark in ('X', 'O')
        ],
        'game_state': state,
        'multipliers': MULTIPLIERS,
        'rotations': ROTATIONS,
        'selection_seconds': SELECTION_SECONDS,
        'launch_countdown_seconds': LAUNCH_COUNTDOWN_SECONDS,
        'directions': DIRECTIONS,
        'playroom_logo': 'images/brand/playroom-mark.svg',
        'dashboard_url': reverse('accounts:dashboard'),
        'selection_elapsed': max(
            0,
            views.time.time() - state['selection_started_at'],
        ),
        'result_url': reverse('games:bhurunge_result'),
    })


@login_required
@require_POST
def start_game(request):
    setup = views._get_setup(
        request,
        require_ready=True,
        game_slug=MatchRecord.Game.BHURUNGE,
    )
    if setup is None or setup['mode'] != 'pvp':
        return JsonResponse({'error': 'Start a local Bhurunge match first.'}, status=400)

    state = request.session.get(BHURUNGE_STATE_KEY)
    if (
        not isinstance(state, dict)
        or state.get('owner_id') != request.user.pk
        or state.get('phase') not in ('selection', 'launch_countdown', 'battle', 'complete')
    ):
        return JsonResponse({'error': 'The Bhurunge game state is invalid.'}, status=400)

    try:
        payload = json.loads(request.body)
    except (TypeError, ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'Invalid JSON.'}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({'error': 'An action object is required.'}, status=400)

    now = views.time.time()
    if payload.get('kind') == 'finish' and state['phase'] == 'complete':
        return JsonResponse({
            'state': state,
            'result_url': reverse('games:bhurunge_result'),
        })

    if payload.get('kind') == 'update' and state['phase'] == 'selection':
        if now >= state['selection_started_at'] + SELECTION_SECONDS:
            return JsonResponse({'error': 'The selection period has ended.'}, status=409)
        mark = payload.get('player')
        field = payload.get('field')
        value = payload.get('value')
        if mark not in ('X', 'O'):
            return JsonResponse({'error': 'Choose a valid player.'}, status=400)
        selection = state['selections'][mark]
        if selection['confirmed']:
            return JsonResponse({'error': 'This player has confirmed and locked selections.'}, status=409)
        if field == 'multiplier':
            if isinstance(value, bool) or value not in MULTIPLIERS:
                return JsonResponse({'error': 'Choose a multiplier from 1X to 5X.'}, status=400)
        elif field == 'rotation':
            if value not in ROTATIONS:
                return JsonResponse({'error': 'Choose a valid spin rotation.'}, status=400)
        elif field == 'direction':
            if not valid_player_direction(mark, value):
                return JsonResponse({
                    'error': 'Choose left, straight, or right toward your opponent.',
                }, status=400)
            selection['angle'] = direction_angle(mark, value)
        else:
            return JsonResponse({'error': 'Unknown selection.'}, status=400)
        selection[field] = value
        request.session[BHURUNGE_STATE_KEY] = state
        return JsonResponse({'state': state})

    if payload.get('kind') == 'confirm' and state['phase'] == 'selection':
        if now >= state['selection_started_at'] + SELECTION_SECONDS:
            return JsonResponse({'error': 'The selection period has ended.'}, status=409)
        mark = payload.get('player')
        if mark not in ('X', 'O'):
            return JsonResponse({'error': 'Choose a valid player.'}, status=400)
        selection = state['selections'][mark]
        if (
            selection['multiplier'] not in MULTIPLIERS
            or selection['rotation'] not in ROTATIONS
            or not valid_player_direction(mark, selection.get('direction'))
            or selection.get('angle') != direction_angle(mark, selection['direction'])
        ):
            return JsonResponse({'error': 'Complete all three selections before confirming.'}, status=400)
        selection['confirmed'] = True
        if selections_complete(state['selections']):
            state['phase'] = 'launch_countdown'
            state['launch_countdown_started_at'] = now
        request.session[BHURUNGE_STATE_KEY] = state
        return JsonResponse({
            'state': state,
            'launch_countdown_seconds': LAUNCH_COUNTDOWN_SECONDS,
        })

    if payload.get('kind') == 'timeout' and state['phase'] == 'selection':
        if now < state['selection_started_at'] + SELECTION_SECONDS:
            return JsonResponse({'error': 'The selection timer has not expired.'}, status=400)
        try:
            state['selections'] = finalize_selections(state['selections'])
        except ValueError as error:
            return JsonResponse({'error': str(error)}, status=400)
        state['phase'] = 'launch_countdown'
        state['launch_countdown_started_at'] = now
        request.session[BHURUNGE_STATE_KEY] = state
        return JsonResponse({
            'state': state,
            'launch_countdown_seconds': LAUNCH_COUNTDOWN_SECONDS,
        })

    if payload.get('kind') == 'launch' and state['phase'] == 'launch_countdown':
        if now < state['launch_countdown_started_at'] + LAUNCH_COUNTDOWN_SECONDS:
            return JsonResponse({'error': 'The launch countdown is still running.'}, status=400)
        state['phase'] = 'battle'
        state['battle_started_at'] = now
        state['spin_durations'] = {
            mark: spin_duration(state['selections'][mark]['multiplier'])
            for mark in ('X', 'O')
        }
        request.session[BHURUNGE_STATE_KEY] = state
        return JsonResponse({'state': state})

    if payload.get('kind') == 'finish' and state['phase'] == 'battle':
        finish_at = state['battle_started_at'] + max(state['spin_durations'].values())
        if now < finish_at:
            return JsonResponse({'error': 'Both tops are still spinning.'}, status=400)
        winner = longest_spin_winner(state['spin_durations'])
        state['winner'] = winner
        state['is_draw'] = winner is None
        state['phase'] = 'complete'
        request.session[BHURUNGE_STATE_KEY] = state
        _record_match(request, setup, state)
        return JsonResponse({
            'state': state,
            'result_url': reverse('games:bhurunge_result'),
        })

    return JsonResponse({'error': 'That action is not valid in the current phase.'}, status=400)


def _record_match(request, setup, state):
    winner = state['winner']
    if state['is_draw']:
        result = MatchRecord.Result.DRAW
    elif winner == 'X':
        result = MatchRecord.Result.WIN
    else:
        result = MatchRecord.Result.LOSS

    players = views._get_players(setup)
    record, _ = MatchRecord.objects.get_or_create(
        match_id=state['match_id'],
        defaults={
            'user': request.user,
            'game_slug': MatchRecord.Game.BHURUNGE,
            'match_mode': MatchRecord.MatchMode.PVP,
            'player_score': state['spin_durations']['X'],
            'opponent_score': state['spin_durations']['O'],
            'opponent_name': players['O']['name'],
            'player_character': players['X']['character'].slug,
            'opponent_character': players['O']['character'].slug,
            'result': result,
        },
    )
    if record.user_id != request.user.pk:
        raise views.Http404('The match record belongs to another player.')
    return record


@login_required
def result(request):
    setup = views._get_setup(
        request,
        require_ready=True,
        game_slug=MatchRecord.Game.BHURUNGE,
    )
    state = request.session.get(BHURUNGE_STATE_KEY)
    if (
        setup is None
        or not isinstance(state, dict)
        or state.get('owner_id') != request.user.pk
        or state.get('phase') != 'complete'
    ):
        return redirect('games:bhurunge_versus')

    _record_match(request, setup, state)
    players = views._get_players(setup)
    winner = players.get(state['winner']) if state['winner'] else None
    defeated = (
        players['O' if state['winner'] == 'X' else 'X']
        if winner
        else None
    )
    result_outcome = 'draw' if state['is_draw'] else (
        'win' if state['winner'] == 'X' else 'loss'
    )
    return render(request, 'games/bhurunge_result.html', {
        'players': players,
        'winner': winner,
        'defeated': defeated,
        'result_outcome': result_outcome,
        'spin_durations': state['spin_durations'],
    })


@login_required
@require_POST
def play_again(request):
    setup = views._get_setup(
        request,
        require_ready=True,
        game_slug=MatchRecord.Game.BHURUNGE,
    )
    state = request.session.get(BHURUNGE_STATE_KEY)
    if setup is None or not isinstance(state, dict) or state.get('owner_id') != request.user.pk:
        return redirect('games:bhurunge_mode_selection')
    if state.get('phase') != 'complete':
        return redirect('games:bhurunge_versus')
    request.session.pop(BHURUNGE_STATE_KEY, None)
    return redirect('games:bhurunge_versus')


@login_required
def board(request):
    if request.session.get(views.GAME_TYPE_KEY) != MatchRecord.Game.BHURUNGE:
        return redirect('games:bhurunge_mode_selection')
    return redirect('games:bhurunge_versus')
