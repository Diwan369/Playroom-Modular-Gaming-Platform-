import math
import random

ATTEMPTS_PER_PLAYER = 5
GRAVITY = 9.8

DIFFICULTIES = ('easy', 'medium', 'hard')


def flick_quality(timing):
    distance = abs(float(timing) - 0.50)
    if distance <= 0.08:
        return 'perfect', 1.0
    if distance <= 0.22:
        return 'good', 0.72
    if timing < 0.50:
        return 'early', 0.42
    return 'late', 0.42


def strike_quality(timing):
    distance = abs(float(timing) - 0.50)
    if distance <= 0.07:
        return 'perfect'
    if distance <= 0.20:
        return 'good'
    return 'miss'


def projectile_distance(flick_quality_name, strike):
    if strike == 'miss':
        return 0
    base_speed = {'perfect': 31.0, 'good': 23.0, 'early': 17.0, 'late': 17.0}
    strike_scale = {'perfect': 1.18, 'good': 0.92}
    speed = base_speed[flick_quality_name] * strike_scale[strike]
    angle = math.radians(46)
    vx = speed * math.cos(angle)
    vy = speed * math.sin(angle)
    flight_time = (2 * vy) / GRAVITY
    return round(max(0.0, vx * flight_time), 1)


def landing_trajectory(flick_quality_name, strike):
    distance = projectile_distance(flick_quality_name, strike)
    speed = distance / 3.8 if distance else 0
    return {
        'distance': distance,
        'duration': 2.0 + min(distance / 18.0, 1.8),
        'speed': round(speed, 3),
    }


def catch_quality(timing):
    distance = abs(float(timing) - 0.50)
    if distance <= 0.11:
        return 'caught', 1.0
    if distance <= 0.20:
        return 'caught', 0.75
    return 'missed', 0.0


def ai_timing(difficulty, phase, seed):
    rng = random.Random(seed)
    settings = {
        'easy': (0.16, 0.28),
        'medium': (0.08, 0.13),
        'hard': (0.025, 0.065),
    }
    deviation, miss_chance = settings[difficulty]
    if rng.random() < miss_chance:
        return 0.08 if rng.random() < 0.5 else 0.92
    value = rng.gauss(0.50, deviation)
    return max(0.0, min(1.0, value))


def ai_catch(difficulty, landing_distance, seed):
    rng = random.Random(f'{seed}:{landing_distance:.1f}')
    window = {'easy': 0.10, 'medium': 0.16, 'hard': 0.23}[difficulty]
    reaction_error = {
        'easy': rng.uniform(-0.15, 0.15),
        'medium': rng.uniform(-0.08, 0.08),
        'hard': rng.uniform(-0.035, 0.035),
    }[difficulty]
    decision = 0.50 + reaction_error
    caught = abs(decision - 0.50) <= window
    return caught, decision


def new_match(match_mode, difficulty=''):
    return {
        'phase': 'flick',
        'match_mode': match_mode,
        'difficulty': difficulty,
        'current_player': 'X',
        'attempt_in_player': 1,
        'completed_attempts': 0,
        'scores': {'X': 0, 'O': 0},
        'attempts': [],
        'best_distance': {'X': 0.0, 'O': 0.0},
        'active': {
            'flick_quality': None,
            'strike_quality': None,
            'distance': 0.0,
            'trajectory': None,
            'catch_result': None,
        },
        'winner': None,
        'is_draw': False,
    }


def validate_state(state):
    if not isinstance(state, dict):
        return False
    required = ('phase', 'scores', 'attempts', 'current_player')
    return all(key in state for key in required)


def resolve_attempt(state, caught=False):
    active = state['active']
    strike = active['strike_quality']
    distance = active['distance'] if strike != 'miss' else 0.0
    if caught:
        distance = 0.0
        outcome = 'OUT'
    elif strike == 'miss':
        outcome = 'MISS'
    else:
        outcome = f'{distance:.1f} points'
        state['scores'][state['current_player']] += int(round(distance))

    state['attempts'].append({
        'player': state['current_player'],
        'attempt': state['attempt_in_player'],
        'flick': active['flick_quality'],
        'strike': strike,
        'distance': distance,
        'outcome': outcome,
    })
    if distance:
        state['best_distance'][state['current_player']] = max(
            state['best_distance'][state['current_player']],
            distance,
        )

    state['completed_attempts'] += 1
    state['active'] = {
        'flick_quality': None,
        'strike_quality': None,
        'distance': 0.0,
        'trajectory': None,
        'catch_result': None,
    }

    if state['completed_attempts'] >= ATTEMPTS_PER_PLAYER * 2:
        x_score = state['scores']['X']
        o_score = state['scores']['O']
        if x_score == o_score:
            state['is_draw'] = True
        else:
            state['winner'] = 'X' if x_score > o_score else 'O'
        state['phase'] = 'complete'
        return state

    if state['current_player'] == 'X':
        state['current_player'] = 'O'
    else:
        state['current_player'] = 'X'
        state['attempt_in_player'] += 1
    state['phase'] = 'flick'
    return state
