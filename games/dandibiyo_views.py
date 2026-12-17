import json
import math
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from wallet.services import InsufficientFunds, credit, debit

from . import views
from .celebration import CHARACTER_VICTORIES, DEFEATED_MESSAGE, DRAW_MESSAGE, VICTORY_MESSAGE
from .engines.dandibiyo import (
    ATTEMPTS_PER_PLAYER,
    ai_catch,
    ai_timing,
    catch_quality,
    flick_quality,
    landing_trajectory,
    new_match,
    projectile_distance,
    resolve_attempt,
    strike_quality,
    validate_state,
)
from .models import MatchRecord

DANDI_GAME_KEY = 'playroom.dandibiyo.game'
DANDI_MATCH_ID_KEY = 'playroom.dandibiyo.match_id'
DANDI_SETTLED_KEY = 'playroom.dandibiyo.settled'


def _setup(request):
    return views._get_setup(
        request,
        require_ready=True,
        game_slug=MatchRecord.Game.DANDIBIYO,
    )


def _players(setup):
    return views._get_players(setup)


@login_required
def mode_selection(request):
    if request.method == 'GET' and request.GET.get('new') == '1':
        views._clear_match_state(request)
        request.session[views.GAME_TYPE_KEY] = MatchRecord.Game.DANDIBIYO
    elif request.session.get(views.GAME_TYPE_KEY) != MatchRecord.Game.DANDIBIYO:
        views._clear_match_state(request)
        request.session[views.GAME_TYPE_KEY] = MatchRecord.Game.DANDIBIYO

    if request.method == 'POST':
        mode = request.POST.get('mode')
        if mode not in ('pvp', 'pvai'):
            return render(request, 'games/mode_selection.html', {
                'error': 'Choose Player vs Player or Player vs AI.',
                'game_slug': MatchRecord.Game.DANDIBIYO,
                'game_title': 'Dandibiyo',
            }, status=400)
        request.session[views.MODE_KEY] = mode
        request.session[views.SETUP_KEY] = views._new_setup(
            request, mode, MatchRecord.Game.DANDIBIYO,
        )
        if mode == 'pvai':
            return redirect('games:dandi_difficulty_selection')
        return redirect('games:dandi_versus')

    return render(request, 'games/mode_selection.html', {
        'game_slug': MatchRecord.Game.DANDIBIYO,
        'game_title': 'Dandibiyo',
    })


@login_required
def difficulty_selection(request):
    setup = views._get_setup(request, game_slug=MatchRecord.Game.DANDIBIYO)
    if setup is None:
        return redirect('games:dandi_mode_selection')
    if request.method == 'POST':
        difficulty = request.POST.get('difficulty')
        if difficulty not in ('easy', 'medium', 'hard'):
            return render(request, 'games/difficulty_selection.html', {
                'errors': ['Choose Easy, Medium or Hard.'],
                'difficulties': {'easy': 'Easy', 'medium': 'Medium', 'hard': 'Hard'},
                'game_slug': MatchRecord.Game.DANDIBIYO,
                'game_title': 'Dandibiyo',
                'back_url': reverse('games:dandi_mode_selection'),
                'selected_difficulty': None,
            }, status=400)
        setup['difficulty'] = difficulty
        request.session[views.SETUP_KEY] = setup
        return redirect('games:dandi_versus')
    return render(request, 'games/difficulty_selection.html', {
        'difficulties': {'easy': 'Easy', 'medium': 'Medium', 'hard': 'Hard'},
        'game_slug': MatchRecord.Game.DANDIBIYO,
        'game_title': 'Dandibiyo',
        'back_url': reverse('games:dandi_mode_selection'),
        'selected_difficulty': setup.get('difficulty'),
    })


@login_required
def versus(request):
    setup = _setup(request)
    if setup is None:
        return redirect('games:dandi_mode_selection')
    started_at = request.session.get(views.GAME_STARTED_KEY)
    state = request.session.get(DANDI_GAME_KEY)
    if views._valid_countdown_started_at(started_at) and isinstance(state, dict):
        return redirect('games:dandi_result' if state['phase'] == 'complete' else 'games:dandi_play')
    countdown_started_at = request.session.get(views.COUNTDOWN_KEY)
    if not views._valid_countdown_started_at(countdown_started_at):
        countdown_started_at = views.time.time()
        request.session[views.COUNTDOWN_KEY] = countdown_started_at
    players = _players(setup)
    return render(request, 'games/versus.html', {
        'players': players,
        'mode': setup['mode'],
        'difficulty_label': views.DIFFICULTY_LABELS.get(setup['difficulty']),
        'game_slug': MatchRecord.Game.DANDIBIYO,
        'game_title': 'Dandibiyo',
        'start_url': reverse('games:dandi_start_game'),
        'countdown_started_at': f'{countdown_started_at:.6f}',
        'countdown_elapsed': f'{max(0, views.time.time() - countdown_started_at):.6f}',
    })


@login_required
@require_POST
def start_game(request):
    setup = _setup(request)
    if setup is None:
        return redirect('games:dandi_mode_selection')
    countdown_started_at = request.session.get(views.COUNTDOWN_KEY)
    if not views._valid_countdown_started_at(countdown_started_at):
        return redirect('games:dandi_versus')
    if views.time.time() < countdown_started_at + views.COUNTDOWN_SECONDS:
        return redirect('games:dandi_versus')
    if views._valid_countdown_started_at(request.session.get(views.GAME_STARTED_KEY)):
        if isinstance(request.session.get(DANDI_GAME_KEY), dict):
            return redirect('games:dandi_play')
    if views.get_or_create_wallet(request.user).balance < views.MINIMUM_RPS_BALANCE:
        messages.error(
            request,
            'You need at least 2 PlayCoins to start a Dandibiyo match.',
        )
        return redirect('games:dandi_mode_selection')
    request.session[DANDI_GAME_KEY] = new_match(
        setup['mode'], setup['difficulty'] if setup['mode'] == 'pvai' else '',
    )
    request.session[DANDI_MATCH_ID_KEY] = str(uuid.uuid4())
    request.session[DANDI_SETTLED_KEY] = False
    request.session[views.GAME_STARTED_KEY] = views.time.time()
    return redirect('games:dandi_play')


@login_required
def play(request):
    setup = _setup(request)
    if setup is None:
        return redirect('games:dandi_mode_selection')
    state = request.session.get(DANDI_GAME_KEY)
    if not validate_state(state):
        return redirect('games:dandi_versus')
    if state['phase'] == 'complete':
        return redirect('games:dandi_result')
    players = _players(setup)
    batter = state['current_player']
    fielder = 'O' if batter == 'X' else 'X'
    ai_batting = setup['mode'] == 'pvai' and batter == 'O'
    ai_fielding = setup['mode'] == 'pvai' and fielder == 'O'
    return render(request, 'games/dandibiyo_play.html', {
        'state': state,
        'players': players,
        'mode': setup['mode'],
        'difficulty_label': views.DIFFICULTY_LABELS.get(setup['difficulty']),
        'attempts_per_player': ATTEMPTS_PER_PLAYER,
        'batter': players[batter],
        'fielder': players[fielder],
        'ai_batting': ai_batting,
        'ai_fielding': ai_fielding,
        'action_url': reverse('games:dandi_action'),
        'result_url': reverse('games:dandi_result'),
    })


def _timing(payload, key):
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError('Timing must be a number.')
    try:
        value = float(value)
    except OverflowError as error:
        raise ValueError('Timing must be a finite number between 0 and 1.') from error
    if not math.isfinite(value) or value < 0 or value > 1:
        raise ValueError('Timing must be a finite number between 0 and 1.')
    return value


@login_required
@require_POST
def action(request):
    setup = _setup(request)
    if setup is None:
        return JsonResponse({'error': 'Start a Dandibiyo match first.'}, status=400)
    state = request.session.get(DANDI_GAME_KEY)
    if not validate_state(state):
        return JsonResponse({'error': 'The match state is invalid.'}, status=400)
    if state['phase'] == 'complete':
        return JsonResponse({'error': 'The match has already finished.'}, status=400)

    try:
        payload = json.loads(request.body)
    except (TypeError, ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'Invalid JSON.'}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({'error': 'Invalid action.'}, status=400)

    kind = payload.get('kind')
    if kind == 'flick' and state['phase'] == 'flick':
        if setup['mode'] == 'pvai' and state['current_player'] == 'O':
            return JsonResponse({'error': 'Wait for the AI batting turn.'}, status=400)
        try:
            timing = _timing(payload, 'timing')
        except ValueError as error:
            return JsonResponse({'error': str(error)}, status=400)
        quality, factor = flick_quality(timing)
        state['active']['flick_quality'] = quality
        state['active']['flick_factor'] = factor
        state['phase'] = 'strike'
        return_state = {'state': state, 'feedback': f'{quality.upper()} flick'}
    elif kind == 'strike' and state['phase'] == 'strike':
        if setup['mode'] == 'pvai' and state['current_player'] == 'O':
            return JsonResponse({'error': 'Wait for the AI batting turn.'}, status=400)
        try:
            timing = _timing(payload, 'timing')
        except ValueError as error:
            return JsonResponse({'error': str(error)}, status=400)
        quality = strike_quality(timing)
        state['active']['strike_quality'] = quality
        if quality == 'miss':
            state = resolve_attempt(state, caught=False)
            state['active']['catch_result'] = 'MISS'
            return_state = {'state': state, 'feedback': 'MISS'}
        else:
            flick_quality_name = state['active']['flick_quality']
            distance = projectile_distance(flick_quality_name, quality)
            trajectory = landing_trajectory(flick_quality_name, quality)
            state['active']['distance'] = distance
            state['active']['trajectory'] = trajectory
            state['phase'] = 'fielding'
            return_state = {'state': state, 'feedback': f'{quality.upper()} strike'}
    elif kind == 'ai_bat' and state['phase'] == 'flick':
        if setup['mode'] != 'pvai' or state['current_player'] != 'O':
            return JsonResponse({'error': 'AI batting is unavailable.'}, status=400)
        seed = f'{DANDI_MATCH_ID_KEY}:{request.session.get(DANDI_MATCH_ID_KEY)}:{state["completed_attempts"]}'
        flick_timing = ai_timing(setup['difficulty'], 'flick', seed + ':flick')
        flick_quality_name, factor = flick_quality(flick_timing)
        strike_timing = ai_timing(setup['difficulty'], 'strike', seed + ':strike')
        strike = strike_quality(strike_timing)
        state['active']['flick_quality'] = flick_quality_name
        state['active']['flick_factor'] = factor
        state['active']['strike_quality'] = strike
        if strike == 'miss':
            state = resolve_attempt(state, caught=False)
            state['active']['catch_result'] = 'MISS'
            return_state = {'state': state, 'feedback': 'AI missed the strike'}
        else:
            distance = projectile_distance(flick_quality_name, strike)
            trajectory = landing_trajectory(flick_quality_name, strike)
            state['active']['distance'] = distance
            state['active']['trajectory'] = trajectory
            state['phase'] = 'fielding'
            return_state = {'state': state, 'feedback': f'AI: {flick_quality_name.upper()} flick, {strike.upper()} strike'}
    elif kind == 'catch' and state['phase'] == 'fielding':
        if setup['mode'] == 'pvai' and state['current_player'] == 'X':
            return JsonResponse({'error': 'Wait for the AI to field.'}, status=400)
        try:
            timing = _timing(payload, 'timing')
        except ValueError as error:
            return JsonResponse({'error': str(error)}, status=400)
        result, factor = catch_quality(timing)
        caught = result == 'caught'
        state['active']['catch_result'] = 'CAUGHT' if caught else 'MISSED'
        state = resolve_attempt(state, caught=caught)
        return_state = {'state': state, 'feedback': 'CAUGHT — OUT' if caught else 'MISSED — distance retained'}
    elif kind == 'ai_field' and state['phase'] == 'fielding':
        if setup['mode'] != 'pvai' or state['current_player'] != 'X':
            return JsonResponse({'error': 'AI fielding is unavailable.'}, status=400)
        seed = f'{request.session.get(DANDI_MATCH_ID_KEY)}:{state["completed_attempts"]}'
        caught, _ = ai_catch(setup['difficulty'], state['active']['distance'], seed)
        state['active']['catch_result'] = 'CAUGHT' if caught else 'MISSED'
        state = resolve_attempt(state, caught=caught)
        return_state = {'state': state, 'feedback': 'AI caught the Biyo — OUT' if caught else 'AI missed — distance retained'}
    else:
        return JsonResponse({'error': 'Invalid action for the current phase.'}, status=400)

    request.session[DANDI_GAME_KEY] = state
    return JsonResponse(return_state)


@login_required
@require_POST
def play_again(request):
    setup = _setup(request)
    if setup is None:
        return redirect('games:dandi_mode_selection')
    state = request.session.get(DANDI_GAME_KEY)
    if not isinstance(state, dict) or state['phase'] != 'complete':
        return redirect('games:dandi_play')
    views._clear_round_state(request)
    request.session[views.GAME_TYPE_KEY] = MatchRecord.Game.DANDIBIYO
    request.session[views.SETUP_KEY] = setup
    request.session[views.MODE_KEY] = setup['mode']
    request.session[views.COUNTDOWN_KEY] = 'pending'
    return redirect('games:dandi_versus')


def _record_match(request, setup, state):
    try:
        match_id = uuid.UUID(str(request.session[DANDI_MATCH_ID_KEY]))
    except (KeyError, TypeError, ValueError, AttributeError):
        match_id = uuid.uuid4()
        request.session[DANDI_MATCH_ID_KEY] = str(match_id)

    if state['is_draw']:
        result = MatchRecord.Result.DRAW
    elif state['winner'] == 'X':
        result = MatchRecord.Result.WIN
    else:
        result = MatchRecord.Result.LOSS

    players = _players(setup)
    opponent = players['O']
    record_id = uuid.uuid5(
        uuid.NAMESPACE_URL,
        f'playroom-dandi:{match_id}:{request.user.pk}',
    )
    with transaction.atomic():
        record, created = MatchRecord.objects.get_or_create(
            match_id=record_id,
            defaults={
                'user': request.user,
                'game_slug': MatchRecord.Game.DANDIBIYO,
                'match_mode': setup['mode'],
                'difficulty': setup['difficulty'] or '',
                'player_score': state['scores']['X'],
                'opponent_score': state['scores']['O'],
                'opponent_name': opponent['name'],
                'player_character': setup['player1']['character_id'],
                'opponent_character': opponent['character'].slug,
                'result': result,
            },
        )
        if record.user_id != request.user.pk:
            raise views.Http404('The match record belongs to another player.')
        if created and result != MatchRecord.Result.DRAW:
            reference = f'dandibiyo:{match_id}:{request.user.pk}:reward'
            if result == MatchRecord.Result.WIN:
                credit(
                    request.user, 4, 'Dandibiyo match win',
                    match_record=record, reference=reference,
                )
            else:
                debit(
                    request.user, 2, 'Dandibiyo match loss',
                    match_record=record, reference=reference,
                )
    return record


@login_required
def result(request):
    setup = _setup(request)
    if setup is None:
        return redirect('games:dandi_mode_selection')
    state = request.session.get(DANDI_GAME_KEY)
    if not isinstance(state, dict) or state['phase'] != 'complete':
        return redirect('games:dandi_play')
    if not request.session.get(DANDI_SETTLED_KEY):
        try:
            _record_match(request, setup, state)
        except InsufficientFunds:
            messages.error(
                request,
                'Your PlayCoins balance changed during the match. Add at least 2 PlayCoins to settle the result.',
            )
        else:
            request.session[DANDI_SETTLED_KEY] = True

    players = _players(setup)
    winner = defeated = victory = None
    if not state['is_draw']:
        winner = players[state['winner']]
        defeated = players['O' if state['winner'] == 'X' else 'X']
        victory = CHARACTER_VICTORIES.get(
            winner['character'].slug,
            {
                'nepali_name': winner['character'].name,
                'quote': VICTORY_MESSAGE,
            },
        )

    if state['is_draw']:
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

    return render(request, 'games/result.html', {
        'game': state,
        'game_title': 'Dandibiyo',
        'players': players,
        'ordered_players': [players['X'], players['O']],
        'winner': winner,
        'defeated': defeated,
        'victory': victory,
        'victory_message': VICTORY_MESSAGE,
        'defeated_message': DEFEATED_MESSAGE,
        'draw_message': DRAW_MESSAGE,
        'result_outcome': result_outcome,
        'result_caption': result_caption,
        'mode_label': (
            f'PLAYER VS AI · {setup["difficulty"].upper()}'
            if setup['mode'] == 'pvai'
            else 'PLAYER VS PLAYER'
        ),
        'is_rps': False,
        'is_math': False,
        'is_dandibiyo': True,
        'result_scores': state['scores'],
        'play_again_url': reverse('games:dandi_play_again'),
    })
