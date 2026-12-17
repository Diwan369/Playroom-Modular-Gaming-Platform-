import secrets
import time
import uuid

MULTIPLIERS = (1, 2, 3, 4, 5)
ROTATIONS = ('clockwise', 'anticlockwise')
DIRECTIONS = ('left', 'straight', 'right')
DIRECTION_ANGLES = {
    'X': {'left': 315, 'straight': 0, 'right': 45},
    'O': {'left': 135, 'straight': 180, 'right': 225},
}
SELECTION_SECONDS = 15
LAUNCH_COUNTDOWN_SECONDS = 3
SPIN_BASE_SECONDS = 5
SPIN_SECONDS_PER_POWER = 4


def new_bhurunge_state(now=None):
    if now is None:
        now = time.time()
    return {
        'rules_version': 1,
        'match_id': str(uuid.uuid4()),
        'phase': 'selection',
        'selection_started_at': now,
        'launch_countdown_started_at': None,
        'spin_durations': {},
        'winner': None,
        'is_draw': False,
        'selections': {
            mark: {
                'multiplier': None,
                'rotation': None,
                'direction': None,
                'angle': None,
                'confirmed': False,
            }
            for mark in ('X', 'O')
        },
    }


def spin_duration(multiplier):
    if (
        isinstance(multiplier, bool)
        or not isinstance(multiplier, int)
        or multiplier not in MULTIPLIERS
    ):
        raise ValueError('Choose a multiplier from 1X to 5X.')
    return SPIN_BASE_SECONDS + multiplier * SPIN_SECONDS_PER_POWER


def longest_spin_winner(spin_durations):
    if not isinstance(spin_durations, dict):
        raise ValueError('Both spin durations are required.')
    durations = [spin_durations.get(mark) for mark in ('X', 'O')]
    if any(
        isinstance(duration, bool)
        or not isinstance(duration, int)
        or duration <= 0
        for duration in durations
    ):
        raise ValueError('Both spin durations must be positive whole seconds.')
    if durations[0] == durations[1]:
        return None
    return 'X' if durations[0] > durations[1] else 'O'


def selections_complete(selections):
    if not isinstance(selections, dict):
        return False
    for mark in ('X', 'O'):
        player = selections.get(mark)
        if not isinstance(player, dict) or player.get('confirmed') is not True:
            return False
        if (
            player.get('multiplier') not in MULTIPLIERS
            or player.get('rotation') not in ROTATIONS
            or not valid_player_direction(mark, player.get('direction'))
            or player.get('angle') != direction_angle(mark, player.get('direction'))
        ):
            return False
    return True


def finalize_selections(selections):
    if not isinstance(selections, dict):
        raise ValueError('Player selections are required.')

    finalized = {}
    for mark in ('X', 'O'):
        player = selections.get(mark)
        if not isinstance(player, dict):
            raise ValueError('Both players need selection data.')

        multiplier = player.get('multiplier')
        if multiplier is None:
            multiplier = 1
        if isinstance(multiplier, bool) or multiplier not in MULTIPLIERS:
            raise ValueError('Choose a multiplier from 1X to 5X.')

        rotation = player.get('rotation')
        if rotation is None:
            rotation = secrets.choice(ROTATIONS)
        if rotation not in ROTATIONS:
            raise ValueError('Choose a valid spin rotation.')

        direction = player.get('direction')
        if direction is None:
            direction = secrets.choice(DIRECTIONS)
        if not valid_player_direction(mark, direction):
            raise ValueError('Choose left, straight, or right toward the opposing Bhurunge.')

        finalized[mark] = {
            'multiplier': multiplier,
            'rotation': rotation,
            'direction': direction,
            'angle': direction_angle(mark, direction),
            'confirmed': True,
        }
    return finalized


def valid_player_direction(player, direction):
    return (
        isinstance(player, str)
        and player in DIRECTION_ANGLES
        and isinstance(direction, str)
        and direction in DIRECTION_ANGLES[player]
    )


def direction_angle(player, direction):
    if not valid_player_direction(player, direction):
        raise ValueError('Choose a valid direction for this player.')
    return DIRECTION_ANGLES[player][direction]
