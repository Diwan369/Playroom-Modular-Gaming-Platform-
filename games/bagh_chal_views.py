import json
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from wallet.services import InsufficientFunds, credit, debit

from .celebration import (
    CHARACTER_VICTORIES,
    DEFEATED_MESSAGE,
    DRAW_MESSAGE,
    VICTORY_MESSAGE,
)
from .engines.bagh_chal import (
    GOAT,
    TIGER,
    apply_move,
    easy_move,
    hard_move,
    legal_moves,
    medium_move,
    new_game,
    validate_state,
)
from .models import MatchRecord
from . import views


BAGH_GAME_KEY = views.BAGH_GAME_KEY
BAGH_MATCH_ID_KEY = views.BAGH_MATCH_ID_KEY
BAGH_SETTLED_KEY = views.BAGH_SETTLED_KEY
BAGH_HUMAN_SIDE_KEY = views.BAGH_HUMAN_SIDE_KEY


def _setup(request):
    return views._get_setup(
        request,
        require_ready=True,
        game_slug=MatchRecord.Game.BAGH_CHAL,
    )


def _bagh_players(request, setup):
    setup_players = views._get_players(setup)
    if setup['mode'] == 'pvp':
        return {
            'X': {
                **setup_players['X'],
                'side': TIGER,
                'is_ai': False,
                'difficulty': None,
            },
            'O': {
                **setup_players['O'],
                'side': GOAT,
                'is_ai': False,
                'difficulty': None,
            },
        }

    human_side = request.session.get(BAGH_HUMAN_SIDE_KEY)
    tiger = setup_players['X'] if human_side == TIGER else setup_players['O']
    goat = setup_players['O'] if human_side == TIGER else setup_players['X']
    return {
        'X': {
            **tiger,
            'side': TIGER,
            'is_ai': human_side != TIGER,
            'difficulty': setup['difficulty'] if human_side != TIGER else None,
        },
        'O': {
            **goat,
            'side': GOAT,
            'is_ai': human_side == TIGER,
            'difficulty': setup['difficulty'] if human_side == TIGER else None,
        },
    }


@login_required
def mode_selection(request):
    if request.method == 'GET' and request.GET.get('new') == '1':
        views._clear_match_state(request)
        request.session[views.GAME_TYPE_KEY] = MatchRecord.Game.BAGH_CHAL
    elif request.session.get(views.GAME_TYPE_KEY) != MatchRecord.Game.BAGH_CHAL:
        views._clear_match_state(request)
        request.session[views.GAME_TYPE_KEY] = MatchRecord.Game.BAGH_CHAL

    error = None
    if request.method == 'POST':
        mode = request.POST.get('mode')
        if mode not in ('pvp', 'pvai'):
            error = 'Choose Player vs Player or Player vs AI.'
        elif mode == 'pvp':
            request.session.pop(BAGH_HUMAN_SIDE_KEY, None)
            request.session[views.MODE_KEY] = mode
            request.session[views.SETUP_KEY] = views._new_setup(
                request,
                mode,
                MatchRecord.Game.BAGH_CHAL,
            )
            return redirect('games:bagh_versus')
        else:
            human_side = request.POST.get('human_side')
            if human_side not in (TIGER, GOAT):
                error = 'Choose whether you play as Tigers or Goats.'
            else:
                request.session[views.MODE_KEY] = mode
                request.session[BAGH_HUMAN_SIDE_KEY] = human_side
                request.session[views.SETUP_KEY] = views._new_setup(
                    request,
                    mode,
                    MatchRecord.Game.BAGH_CHAL,
                )
                return redirect('games:bagh_difficulty_selection')

    return render(
        request,
        'games/bagh_chal_mode_selection.html',
        {
            'game_slug': MatchRecord.Game.BAGH_CHAL,
            'game_title': 'Bagh-Chal',
            'error': error,
        },
        status=400 if error else 200,
    )


@login_required
@require_POST
def start_game(request):
    setup = _setup(request)
    if setup is None:
        return redirect('games:bagh_mode_selection')
    started_at = request.session.get(views.GAME_STARTED_KEY)
    if views._valid_countdown_started_at(started_at):
        game = request.session.get(BAGH_GAME_KEY)
        if isinstance(game, dict):
            return redirect('games:bagh_play')

    if views.get_or_create_wallet(request.user).balance < views.MINIMUM_RPS_BALANCE:
        messages.error(
            request,
            'You need at least 2 PlayCoins to start a Bagh-Chal match.',
        )
        return redirect('games:bagh_mode_selection')
    countdown_started_at = request.session.get(views.COUNTDOWN_KEY)
    if not views._valid_countdown_started_at(countdown_started_at):
        messages.error(request, 'The match countdown has not started yet.')
        return redirect('games:bagh_versus')
    if views.time.time() < countdown_started_at + views.COUNTDOWN_SECONDS:
        messages.info(request, 'Wait for the countdown to finish before playing.')
        return redirect('games:bagh_versus')

    request.session[BAGH_GAME_KEY] = new_game()
    request.session[BAGH_MATCH_ID_KEY] = str(uuid.uuid4())
    request.session[BAGH_SETTLED_KEY] = False
    request.session[views.GAME_STARTED_KEY] = views.time.time()
    return redirect('games:bagh_play')


@login_required
def play(request):
    setup = _setup(request)
    if setup is None:
        return redirect('games:bagh_mode_selection')
    if not views._valid_countdown_started_at(request.session.get(views.GAME_STARTED_KEY)):
        return redirect('games:bagh_versus')
    state = request.session.get(BAGH_GAME_KEY)
    if not validate_state(state) or not isinstance(state, dict):
        return redirect('games:bagh_versus')
    if state.get('winner') is not None:
        return redirect('games:bagh_result')

    players = _bagh_players(request, setup)
    human_side = request.session.get(BAGH_HUMAN_SIDE_KEY)
    if setup['mode'] == 'pvai' and human_side not in (TIGER, GOAT):
        return redirect('games:bagh_mode_selection')
    can_move = setup['mode'] == 'pvp'
    if setup['mode'] == 'pvai':
        can_move = state['turn'] == human_side

    return render(
        request,
        'games/bagh_chal_play.html',
        {
            'game': state,
            'players': players,
            'mode': setup['mode'],
            'difficulty_label': views.DIFFICULTY_LABELS.get(setup['difficulty']),
            'can_move': can_move,
            'human_side': human_side,
            'move_url': reverse('games:bagh_move'),
            'play_again_url': reverse('games:bagh_play_again'),
            'legal_moves': legal_moves(state, state['turn']) if can_move else [],
            'goats_remaining': 20 - state['goats_placed'],
            'points': [
                {
                    'index': position,
                    'row': position // 5,
                    'column': position % 5,
                    'left': 10 + (position % 5) * 20,
                    'top': 10 + (position // 5) * 20,
                }
                for position in range(25)
            ],
        },
    )


@login_required
@require_POST
def move(request):
    setup = _setup(request)
    if setup is None:
        return JsonResponse({'error': 'Start a Bagh-Chal match first.'}, status=400)
    if not views._valid_countdown_started_at(request.session.get(views.GAME_STARTED_KEY)):
        return JsonResponse({'error': 'Moves are unavailable until the countdown ends.'}, status=400)
    state = request.session.get(BAGH_GAME_KEY)
    if not validate_state(state):
        return JsonResponse({'error': 'The current match state is invalid.'}, status=400)
    if state.get('winner') is not None:
        return JsonResponse({'error': 'The match has already finished.'}, status=400)

    human_side = request.session.get(BAGH_HUMAN_SIDE_KEY)
    if setup['mode'] == 'pvai' and state['turn'] != human_side:
        return JsonResponse({'error': 'It is the AI’s turn.'}, status=400)

    try:
        payload = json.loads(request.body)
    except (TypeError, ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'The move must be valid JSON.'}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({'error': 'The move must be an object.'}, status=400)

    kind = payload.get('kind')
    if kind == 'place':
        destination = payload.get('to')
        if not isinstance(destination, int) or isinstance(destination, bool):
            return JsonResponse({'error': 'Choose a valid destination intersection.'}, status=400)
    else:
        source = payload.get('from')
        destination = payload.get('to')
        if not isinstance(source, int) or isinstance(source, bool):
            return JsonResponse({'error': 'Choose a valid starting intersection.'}, status=400)
        if not isinstance(destination, int) or isinstance(destination, bool):
            return JsonResponse({'error': 'Choose a valid destination intersection.'}, status=400)

    matches = []
    for legal in legal_moves(state, state['turn']):
        if kind == 'place':
            if legal['kind'] == 'place' and legal['to'] == payload.get('to'):
                matches.append(legal)
        elif legal['kind'] == kind and legal['from'] == payload.get('from') and legal['to'] == payload.get('to'):
            matches.append(legal)
    if not matches:
        return JsonResponse({'error': 'Illegal move. Use one of the highlighted intersections.'}, status=400)

    try:
        state = apply_move(state, matches[0])
    except ValueError as error:
        return JsonResponse({'error': str(error)}, status=400)

    if setup['mode'] == 'pvai' and state['winner'] is None:
        ai_side = GOAT if human_side == TIGER else TIGER
        if state['turn'] == ai_side:
            if setup['difficulty'] == 'easy':
                ai_move = easy_move(state)
            elif setup['difficulty'] == 'medium':
                ai_move = medium_move(state)
            else:
                ai_move = hard_move(state)
            if ai_move is not None:
                state = apply_move(state, ai_move)

    request.session[BAGH_GAME_KEY] = state
    if state['winner'] is not None:
        return JsonResponse({
            'state': state,
            'legal_destinations': [],
            'winner': state['winner'],
            'redirect': reverse('games:bagh_result'),
        })
    return JsonResponse({
        'state': state,
        'legal_destinations': [
            move for move in legal_moves(
                state,
                state['turn'] if setup['mode'] == 'pvp' else state['turn'],
            )
        ],
        'winner': None,
    })


@login_required
@require_POST
def play_again(request):
    setup = _setup(request)
    if setup is None:
        return redirect('games:bagh_mode_selection')
    state = request.session.get(BAGH_GAME_KEY)
    if not isinstance(state, dict) or state.get('winner') is None:
        return redirect('games:bagh_play')
    views._clear_round_state(request)
    request.session[views.GAME_TYPE_KEY] = MatchRecord.Game.BAGH_CHAL
    request.session[views.SETUP_KEY] = setup
    request.session[views.MODE_KEY] = setup['mode']
    request.session[BAGH_HUMAN_SIDE_KEY] = (
        request.session.get(BAGH_HUMAN_SIDE_KEY)
        if setup['mode'] == 'pvai'
        else None
    )
    request.session[views.COUNTDOWN_KEY] = 'pending'
    return redirect('games:bagh_versus')


def _record_bagh_match(request, setup, state):
    try:
        match_id = uuid.UUID(str(request.session[BAGH_MATCH_ID_KEY]))
    except (KeyError, TypeError, ValueError, AttributeError):
        match_id = uuid.uuid4()
        request.session[BAGH_MATCH_ID_KEY] = str(match_id)

    winner = state['winner']
    human_side = request.session.get(BAGH_HUMAN_SIDE_KEY)
    if setup['mode'] == 'pvp':
        human_side = TIGER
    human_mark = 'X' if human_side == TIGER else 'O'
    ai_mark = 'O' if human_mark == 'X' else 'X'
    if winner == TIGER:
        winner_mark = 'X'
    else:
        winner_mark = 'O'
    result = (
        MatchRecord.Result.WIN
        if winner_mark == human_mark
        else MatchRecord.Result.LOSS
    )

    players = _bagh_players(request, setup)
    opponent = players[ai_mark if setup['mode'] == 'pvai' else 'O']
    player = players[human_mark]

    with transaction.atomic():
        record, created = MatchRecord.objects.get_or_create(
            match_id=match_id,
            defaults={
                'user': request.user,
                'game_slug': MatchRecord.Game.BAGH_CHAL,
                'match_mode': setup['mode'],
                'difficulty': setup['difficulty'] or '',
                'player_score': 5 if winner == TIGER else 0,
                'opponent_score': state['goats_captured'],
                'opponent_name': opponent['name'],
                'player_character': player['character'].slug,
                'opponent_character': opponent['character'].slug,
                'result': result,
            },
        )
        if record.user_id != request.user.pk:
            raise views.Http404('The match record belongs to another player.')
        if created:
            reference = f'bagh-chal:{match_id}:{request.user.pk}:reward'
            if result == MatchRecord.Result.WIN:
                credit(
                    request.user,
                    4,
                    'Bagh-Chal match win',
                    match_record=record,
                    reference=reference,
                )
            else:
                debit(
                    request.user,
                    2,
                    'Bagh-Chal match loss',
                    match_record=record,
                    reference=reference,
                )
    return record


@login_required
def result(request):
    setup = _setup(request)
    if setup is None:
        return redirect('games:bagh_mode_selection')
    if not views._valid_countdown_started_at(request.session.get(views.GAME_STARTED_KEY)):
        return redirect('games:bagh_versus')
    state = request.session.get(BAGH_GAME_KEY)
    if not validate_state(state) or state.get('winner') is None:
        return redirect('games:bagh_play')

    if not request.session.get(BAGH_SETTLED_KEY):
        try:
            _record_bagh_match(request, setup, state)
        except InsufficientFunds:
            messages.error(
                request,
                'Your PlayCoins balance changed during the match. Add at least 2 PlayCoins to settle the result.',
            )
        else:
            request.session[BAGH_SETTLED_KEY] = True

    players = _bagh_players(request, setup)
    winner_mark = 'X' if state['winner'] == TIGER else 'O'
    winner = players[winner_mark]
    defeated_mark = 'O' if winner_mark == 'X' else 'X'
    defeated = players[defeated_mark]
    victory = CHARACTER_VICTORIES.get(
        winner['character'].slug,
        {
            'nepali_name': winner['character'].name,
            'quote': VICTORY_MESSAGE,
        },
    )
    if setup['mode'] == 'pvai':
        result_outcome = 'loss' if winner['is_ai'] else 'win'
        result_caption = 'AI VICTORIOUS' if winner['is_ai'] else 'PLAYER VICTORIOUS'
    else:
        result_outcome = 'win' if winner_mark == 'X' else 'loss'
        result_caption = (
            'PLAYER VICTORIOUS'
            if winner_mark == 'X'
            else 'PLAYER 2 VICTORIOUS'
        )

    return render(
        request,
        'games/result.html',
        {
            'game': state,
            'players': players,
            'ordered_players': (players['X'], players['O']),
            'winner': winner,
            'defeated': defeated,
            'victory': victory,
            'victory_message': VICTORY_MESSAGE,
            'defeated_message': DEFEATED_MESSAGE,
            'draw_message': DRAW_MESSAGE,
            'game_slug': MatchRecord.Game.BAGH_CHAL,
            'game_title': 'Bagh-Chal',
            'result_outcome': result_outcome,
            'result_caption': result_caption,
            'mode_label': (
                f'PLAYER VS AI · {setup["difficulty"].upper()}'
                if setup['mode'] == 'pvai'
                else 'PLAYER VS PLAYER'
            ),
            'is_rps': False,
            'is_math': False,
            'is_bagh': True,
            'rps_rounds': [],
            'play_again_url': reverse('games:bagh_play_again'),
        },
    )
