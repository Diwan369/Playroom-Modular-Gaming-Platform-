import random


DIFFICULTIES = ('easy', 'medium', 'hard')
CATEGORIES = (
    'addition',
    'subtraction',
    'multiplication',
    'division',
    'mixed',
    'pattern',
    'logic',
)
AI_SETTINGS = {
    'easy': {'accuracy': 0.35, 'delay_min': 12.0, 'delay_max': 18.0},
    'medium': {'accuracy': 0.65, 'delay_min': 8.0, 'delay_max': 12.0},
    'hard': {'accuracy': 0.85, 'delay_min': 4.0, 'delay_max': 7.0},
}
QUESTION_TIME_LIMIT = 30


class InvalidMathState(ValueError):
    pass


def generate_question(difficulty, *, rng=None, previous_prompts=None):
    if difficulty not in DIFFICULTIES:
        raise InvalidMathState('Choose a valid Math Battle difficulty.')

    chooser = rng or random
    previous_prompts = set(previous_prompts or ())
    for _ in range(40):
        question = _generate_question_once(difficulty, chooser)
        if question['prompt'] not in previous_prompts:
            return question
    return _generate_question_once(difficulty, chooser)


def new_match(mode, difficulty, *, rng=None):
    if mode not in ('pvp', 'pvai'):
        raise InvalidMathState('Choose a valid Math Battle mode.')
    if difficulty not in DIFFICULTIES:
        raise InvalidMathState('Choose a valid Math Battle difficulty.')

    state = {
        'mode': mode,
        'difficulty': difficulty,
        'scores': {'X': 0, 'O': 0},
        'question_number': 1,
        'question': None,
        'question_started_at': None,
        'deadline': None,
        'answers': {'X': None, 'O': None},
        'ai_answer': None,
        'ai_answer_at': None,
        'resolved': False,
        'round_result': None,
        'rounds': [],
        'winner': None,
        'is_draw': False,
    }
    state = present_question(state, rng=rng)
    return state


def present_question(state, *, rng=None):
    _validate_state(state)
    chooser = rng or random
    previous_prompts = [
        round_result['question']['prompt']
        for round_result in state['rounds']
        if isinstance(round_result.get('question'), dict)
    ]
    question = generate_question(
        state['difficulty'],
        rng=chooser,
        previous_prompts=previous_prompts,
    )
    import time

    started_at = time.time()
    updated = {
        **state,
        'scores': state['scores'].copy(),
        'answers': {'X': None, 'O': None},
        'resolved': False,
        'round_result': None,
        'rounds': list(state['rounds']),
        'question': question,
        'question_started_at': started_at,
        'deadline': started_at + QUESTION_TIME_LIMIT,
        'ai_answer': None,
        'ai_answer_at': None,
    }
    if state['mode'] == 'pvai':
        settings = AI_SETTINGS[state['difficulty']]
        if chooser.random() <= settings['accuracy']:
            ai_answer = question['correct_index']
        else:
            wrong_indexes = [
                index
                for index, _ in enumerate(question['options'])
                if index != question['correct_index']
            ]
            ai_answer = chooser.choice(wrong_indexes)
        delay = chooser.uniform(settings['delay_min'], settings['delay_max'])
        updated['ai_answer'] = ai_answer
        updated['ai_answer_at'] = started_at + delay
    return updated


def lock_answer(state, player_mark, answer_index):
    _validate_state(state)
    if state['winner'] or state['is_draw']:
        raise InvalidMathState('The match is already complete.')
    if state['resolved']:
        raise InvalidMathState('This question has already been resolved.')
    if player_mark not in ('X', 'O'):
        raise InvalidMathState('Choose a valid player.')
    if state['mode'] == 'pvai' and player_mark == 'O':
        raise InvalidMathState('The AI answer is selected automatically.')
    if isinstance(answer_index, bool) or not isinstance(answer_index, int):
        raise InvalidMathState('Choose one of the answer options.')
    if not 0 <= answer_index < 4:
        raise InvalidMathState('Choose one of the answer options.')
    if state['answers'][player_mark] is not None:
        raise InvalidMathState('This player’s answer is already locked.')

    updated = {
        **state,
        'scores': state['scores'].copy(),
        'answers': state['answers'].copy(),
        'rounds': list(state['rounds']),
    }
    updated['answers'][player_mark] = answer_index
    return updated


def resolve_if_ready(state, now=None):
    _validate_state(state)
    if state['resolved'] or state['winner'] or state['is_draw']:
        return state

    if now is None:
        import time
        now = time.time()

    ready = False
    if state['mode'] == 'pvp':
        ready = (
            state['answers']['X'] is not None
            and state['answers']['O'] is not None
        )
    else:
        ready = (
            state['answers']['X'] is not None
            and state['ai_answer_at'] is not None
            and now >= state['ai_answer_at']
        )

    if now >= state['deadline']:
        ready = True

    if not ready:
        return state

    question = state['question']
    correct_index = question['correct_index']
    answers = state['answers'].copy()

    if state['mode'] == 'pvai':
        if now >= state['deadline']:
            answers['O'] = None
        elif state['ai_answer_at'] is not None and now >= state['ai_answer_at']:
            answers['O'] = state['ai_answer']
        else:
            answers['O'] = None

    x_correct = answers['X'] == correct_index
    o_correct = answers['O'] == correct_index
    scores = state['scores'].copy()
    if x_correct:
        scores['X'] += 1
    if o_correct:
        scores['O'] += 1

    round_result = {
        'question_number': state['question_number'],
        'question': question,
        'correct_answer': question['options'][correct_index],
        'answers': answers,
        'x_correct': x_correct,
        'o_correct': o_correct,
        'scores': scores.copy(),
    }

    winner = None
    is_draw = False
    if scores['X'] >= 10 and scores['O'] >= 10:
        is_draw = True
    elif scores['X'] >= 10:
        winner = 'X'
    elif scores['O'] >= 10:
        winner = 'O'

    updated = {
        **state,
        'scores': scores,
        'answers': answers,
        'resolved': True,
        'round_result': round_result,
        'rounds': list(state['rounds']) + [round_result],
        'winner': winner,
        'is_draw': is_draw,
    }
    return updated


def next_question(state, *, rng=None):
    _validate_state(state)
    if not state['resolved']:
        raise InvalidMathState('Resolve the current question first.')
    if state['winner'] or state['is_draw']:
        raise InvalidMathState('The match is already complete.')
    updated = {
        **state,
        'question_number': state['question_number'] + 1,
    }
    return present_question(updated, rng=rng)


def _generate_question_once(difficulty, chooser):
    if difficulty == 'easy':
        category = chooser.choice(('addition', 'subtraction', 'multiplication', 'pattern'))
    elif difficulty == 'medium':
        category = chooser.choice(
            ('addition', 'subtraction', 'multiplication', 'division', 'mixed', 'pattern')
        )
    else:
        category = chooser.choice(
            ('multiplication', 'division', 'mixed', 'pattern', 'logic')
        )

    if category == 'addition':
        a = chooser.randint(12, 99) if difficulty != 'easy' else chooser.randint(3, 30)
        b = chooser.randint(12, 99) if difficulty == 'hard' else chooser.randint(3, 50)
        answer = a + b
        prompt = f'{a} + {b} = ?'
        explanation = f'{a} plus {b} equals {answer}.'
    elif category == 'subtraction':
        a = chooser.randint(25, 150) if difficulty != 'easy' else chooser.randint(10, 50)
        b = chooser.randint(12, a) if difficulty == 'hard' else chooser.randint(3, a)
        answer = a - b
        prompt = f'{a} − {b} = ?'
        explanation = f'{a} minus {b} equals {answer}.'
    elif category == 'multiplication':
        a = chooser.randint(6, 20) if difficulty == 'hard' else chooser.randint(2, 12)
        b = chooser.randint(6, 20) if difficulty != 'easy' else chooser.randint(2, 10)
        answer = a * b
        prompt = f'{a} × {b} = ?'
        explanation = f'{a} multiplied by {b} equals {answer}.'
    elif category == 'division':
        b = chooser.randint(3, 12)
        answer = chooser.randint(3, 15) if difficulty == 'medium' else chooser.randint(5, 25)
        a = b * answer
        prompt = f'{a} ÷ {b} = ?'
        explanation = f'{a} divided by {b} equals {answer}.'
    elif category == 'mixed':
        a = chooser.randint(5, 25)
        b = chooser.randint(2, 10)
        c = chooser.randint(2, 12)
        if difficulty == 'hard':
            answer = (a * b) - c
            prompt = f'({a} × {b}) − {c} = ?'
            explanation = f'{a} × {b} = {a * b}, then subtract {c} to get {answer}.'
        else:
            answer = (a + b) * c
            prompt = f'({a} + {b}) × {c} = ?'
            explanation = f'{a} + {b} = {a + b}, then multiply by {c} to get {answer}.'
    elif category == 'pattern':
        step = chooser.randint(2, 9) if difficulty == 'easy' else chooser.randint(3, 12)
        start = chooser.randint(1, 12)
        sequence = [start + step * index for index in range(4)]
        answer = start + step * 4
        prompt = f'What comes next: {", ".join(map(str, sequence))}, ...?'
        explanation = f'The pattern adds {step} each time, so the next number is {answer}.'
    else:
        first = chooser.randint(2, 9)
        second = chooser.randint(2, 9)
        answer = first * 2 + second
        prompt = f'If A = {first} and B = {second}, what is 2A + B?'
        explanation = f'2 × {first} + {second} = {answer}.'

    options = _make_options(answer, chooser)
    correct_index = options.index(answer)
    return {
        'category': category,
        'prompt': prompt,
        'options': options,
        'correct_index': correct_index,
        'explanation': explanation,
    }


def _make_options(answer, chooser):
    choices = {answer}
    while len(choices) < 4:
        offset = chooser.randint(1, max(10, abs(answer) // 3 or 10))
        candidate = answer + (offset if chooser.random() < 0.5 else -offset)
        if candidate >= 0:
            choices.add(candidate)
    options = list(choices)
    chooser.shuffle(options)
    return options


def _validate_state(state):
    if not isinstance(state, dict):
        raise InvalidMathState('The match state is invalid.')
    if state.get('mode') not in ('pvp', 'pvai'):
        raise InvalidMathState('The match mode is invalid.')
    if state.get('difficulty') not in DIFFICULTIES:
        raise InvalidMathState('The match difficulty is invalid.')
