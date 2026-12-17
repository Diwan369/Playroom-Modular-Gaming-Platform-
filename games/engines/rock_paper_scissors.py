import random
from collections import Counter


CHOICES = ('rock', 'paper', 'scissors')
CHOICE_LABELS = {
    'rock': 'Rock',
    'paper': 'Paper',
    'scissors': 'Scissors',
}
AI_DIFFICULTIES = ('easy', 'medium', 'hard')
BEATS = {
    'rock': 'scissors',
    'paper': 'rock',
    'scissors': 'paper',
}
COUNTERS = {choice: next(option for option in CHOICES if BEATS[option] == choice)
            for choice in CHOICES}


class InvalidChoice(ValueError):
    """Raised when a Rock Paper Scissors action is not valid."""


def new_match(mode, difficulty=None, *, rng=None):
    if mode not in ('pvp', 'pvai'):
        raise InvalidChoice('Choose a valid match mode.')
    if mode == 'pvai' and difficulty not in AI_DIFFICULTIES:
        raise InvalidChoice('Choose a valid AI difficulty.')
    if mode == 'pvp' and difficulty is not None:
        raise InvalidChoice('Player vs Player matches do not use AI difficulty.')

    state = {
        'mode': mode,
        'difficulty': difficulty,
        'round_number': 1,
        'scores': {'X': 0, 'O': 0},
        'choices': {'X': None, 'O': None},
        'rounds': [],
        'round_result': None,
        'winner': None,
        'is_draw': False,
        'ai_choice': None,
    }
    if mode == 'pvai':
        state['ai_choice'] = choose_ai_choice(difficulty, (), rng=rng)
    return state


def lock_choice(state, player_mark, choice):
    _validate_state(state)
    if state['winner'] or state['is_draw'] or state['round_result'] is not None:
        raise InvalidChoice('This round is already complete.')
    if player_mark not in ('X', 'O'):
        raise InvalidChoice('Choose a valid player.')
    if state['mode'] == 'pvai' and player_mark == 'O':
        raise InvalidChoice('The AI chooses its own move.')
    if choice not in CHOICES:
        raise InvalidChoice('Choose Rock, Paper, or Scissors.')
    if state['choices'][player_mark] is not None:
        raise InvalidChoice('Your choice is already locked for this round.')

    updated = {
        **state,
        'scores': state['scores'].copy(),
        'choices': state['choices'].copy(),
        'rounds': list(state['rounds']),
    }
    updated['choices'][player_mark] = choice
    if state['mode'] == 'pvai':
        updated['choices']['O'] = state['ai_choice']

    if all(updated['choices'][mark] in CHOICES for mark in ('X', 'O')):
        winner = resolve_round(updated['choices']['X'], updated['choices']['O'])
        result = {
            'round_number': updated['round_number'],
            'choices': updated['choices'].copy(),
            'winner': winner,
            'is_draw': winner is None,
        }
        updated['round_result'] = result
        updated['rounds'].append(result)
        if winner is not None:
            updated['scores'][winner] += 1
            if updated['scores'][winner] == 2:
                updated['winner'] = winner
    return updated


def next_round(state, *, rng=None):
    _validate_state(state)
    if state['winner'] or state['is_draw']:
        raise InvalidChoice('The match is already complete.')
    if state['round_result'] is None:
        raise InvalidChoice('Both players must finish the current round first.')

    updated = {
        **state,
        'round_number': state['round_number'] + 1,
        'choices': {'X': None, 'O': None},
        'round_result': None,
        'rounds': list(state['rounds']),
    }
    if state['mode'] == 'pvai':
        history = tuple(round_result['choices']['X'] for round_result in state['rounds'])
        updated['ai_choice'] = choose_ai_choice(
            state['difficulty'],
            history,
            rng=rng,
        )
    return updated


def resolve_round(player_x_choice, player_o_choice):
    if player_x_choice not in CHOICES or player_o_choice not in CHOICES:
        raise InvalidChoice('Both players must choose Rock, Paper, or Scissors.')
    if player_x_choice == player_o_choice:
        return None
    return 'X' if BEATS[player_x_choice] == player_o_choice else 'O'


def choose_ai_choice(difficulty, player_history, *, rng=None):
    if difficulty not in AI_DIFFICULTIES:
        raise InvalidChoice('Choose a valid AI difficulty.')

    chooser = rng or random
    history = tuple(choice for choice in player_history if choice in CHOICES)
    if difficulty == 'easy' or not history:
        return chooser.choice(CHOICES)

    adaptation_chance = 0.45 if difficulty == 'medium' else 0.8
    if chooser.random() >= adaptation_chance:
        return chooser.choice(CHOICES)

    counts = Counter(history)
    most_common_count = max(counts.values())
    predicted_choices = [
        choice
        for choice in CHOICES
        if counts.get(choice, 0) == most_common_count
    ]
    predicted = chooser.choice(predicted_choices)
    return COUNTERS[predicted]


def _validate_state(state):
    if not isinstance(state, dict):
        raise InvalidChoice('The match state is invalid.')
    choices = state.get('choices')
    scores = state.get('scores')
    if (
        state.get('mode') not in ('pvp', 'pvai')
        or state.get('difficulty') not in (None, *AI_DIFFICULTIES)
        or not isinstance(choices, dict)
        or any(choices.get(mark) not in (None, *CHOICES) for mark in ('X', 'O'))
        or not isinstance(scores, dict)
        or any(
            isinstance(scores.get(mark), bool)
            or not isinstance(scores.get(mark), int)
            or scores[mark] < 0
            for mark in ('X', 'O')
        )
        or isinstance(state.get('round_number'), bool)
        or not isinstance(state.get('round_number'), int)
        or state['round_number'] < 1
        or not isinstance(state.get('rounds'), list)
    ):
        raise InvalidChoice('The match state is invalid.')
    if state['mode'] == 'pvai' and state.get('difficulty') not in AI_DIFFICULTIES:
        raise InvalidChoice('The match difficulty is invalid.')
    if state['mode'] == 'pvp' and state.get('difficulty') is not None:
        raise InvalidChoice('The match difficulty is invalid.')
