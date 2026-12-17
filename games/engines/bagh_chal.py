import copy
import random


TIGER = 'T'
GOAT = 'G'
EMPTY = None
BOARD_SIZE = 5
CAPTURE_LIMIT = 5
GOAT_LIMIT = 20


def index(row, column):
    if not (0 <= row < BOARD_SIZE and 0 <= column < BOARD_SIZE):
        raise ValueError('Board intersection is outside the 5x5 board.')
    return row * BOARD_SIZE + column


def coordinates(position):
    return divmod(position, BOARD_SIZE)


def build_connections():
    connections = [[] for _ in range(BOARD_SIZE * BOARD_SIZE)]
    for row in range(BOARD_SIZE):
        for column in range(BOARD_SIZE):
            position = index(row, column)
            for row_delta, column_delta in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                destination_row = row + row_delta
                destination_column = column + column_delta
                if 0 <= destination_row < BOARD_SIZE and 0 <= destination_column < BOARD_SIZE:
                    connections[position].append(index(destination_row, destination_column))

            # Traditional Bagh-Chal diagonals exist on even-parity
            # intersections and form the board's characteristic diamond.
            if (row + column) % 2 == 0:
                for row_delta, column_delta in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
                    destination_row = row + row_delta
                    destination_column = column + column_delta
                    if 0 <= destination_row < BOARD_SIZE and 0 <= destination_column < BOARD_SIZE:
                        connections[position].append(index(destination_row, destination_column))

    for position in range(len(connections)):
        connections[position] = tuple(sorted(set(connections[position])))
    return tuple(tuple(values) for values in connections)


CONNECTIONS = build_connections()


class InvalidMove(ValueError):
    pass


def new_game():
    board = [EMPTY] * 25
    board[index(0, 0)] = TIGER
    board[index(0, 4)] = TIGER
    board[index(4, 0)] = TIGER
    board[index(4, 4)] = TIGER
    return {
        'board': board,
        'turn': GOAT,
        'phase': 'placement',
        'goats_placed': 0,
        'goats_captured': 0,
        'winner': None,
        'is_draw': False,
    }


def validate_state(state):
    if not isinstance(state, dict):
        return False
    board = state.get('board')
    if not isinstance(board, list) or len(board) != 25:
        return False
    if any(piece not in (EMPTY, TIGER, GOAT) for piece in board):
        return False
    tigers = board.count(TIGER)
    goats = board.count(GOAT)
    goats_placed = state.get('goats_placed')
    goats_captured = state.get('goats_captured')
    if tigers != 4 or tigers + goats > 24:
        return False
    if not isinstance(goats_placed, int) or isinstance(goats_placed, bool):
        return False
    if not isinstance(goats_captured, int) or isinstance(goats_captured, bool):
        return False
    if not 0 <= goats_placed <= GOAT_LIMIT:
        return False
    if not 0 <= goats_captured <= CAPTURE_LIMIT:
        return False
    if goats_placed != goats + goats_captured:
        return False
    if state.get('turn') not in (TIGER, GOAT):
        return False
    if state.get('phase') not in ('placement', 'movement'):
        return False
    if goats_placed == GOAT_LIMIT:
        if state['phase'] != 'movement':
            return False
    elif state['phase'] != 'placement':
        return False
    if state.get('winner') not in (None, TIGER, GOAT):
        return False
    return True


def legal_tiger_moves(state):
    board = state['board']
    moves = []
    for source, piece in enumerate(board):
        if piece != TIGER:
            continue
        for destination in CONNECTIONS[source]:
            if board[destination] == EMPTY:
                moves.append({'kind': 'move', 'from': source, 'to': destination, 'capture': None})
            else:
                middle = destination
                source_row, source_column = coordinates(source)
                middle_row, middle_column = coordinates(middle)
                row_delta = middle_row - source_row
                column_delta = middle_column - source_column
                landing_row = middle_row + row_delta
                landing_column = middle_column + column_delta
                if not (0 <= landing_row < BOARD_SIZE and 0 <= landing_column < BOARD_SIZE):
                    continue
                landing = index(landing_row, landing_column)
                if landing not in CONNECTIONS[middle]:
                    continue
                if board[middle] == GOAT and board[landing] == EMPTY:
                    moves.append({
                        'kind': 'capture',
                        'from': source,
                        'to': landing,
                        'capture': middle,
                    })
    return moves


def legal_goat_moves(state):
    board = state['board']
    moves = []
    if state['phase'] == 'placement':
        for destination, piece in enumerate(board):
            if piece == EMPTY:
                moves.append({'kind': 'place', 'to': destination})
        return moves
    for source, piece in enumerate(board):
        if piece != GOAT:
            continue
        for destination in CONNECTIONS[source]:
            if board[destination] == EMPTY:
                moves.append({'kind': 'move', 'from': source, 'to': destination})
    return moves


def legal_moves(state, side=None):
    side = side or state['turn']
    if side == TIGER:
        return legal_tiger_moves(state)
    if side == GOAT:
        return legal_goat_moves(state)
    return []


def tiger_can_move_after_state(state):
    if state['goats_captured'] >= CAPTURE_LIMIT:
        return False
    return bool(legal_tiger_moves(state))


def apply_move(state, move):
    state = copy.deepcopy(state)
    if not validate_state(state):
        raise InvalidMove('The match state is invalid.')
    if state['winner'] is not None:
        raise InvalidMove('The match has already finished.')

    side = state['turn']
    if not isinstance(move, dict):
        raise InvalidMove('Choose a valid Bagh-Chal move.')

    valid_moves = legal_moves(state, side)
    matches = [
        legal
        for legal in valid_moves
        if legal['kind'] == move.get('kind')
        and legal.get('from') == move.get('from')
        and legal.get('to') == move.get('to')
        if move.get('kind') == 'place'
        or legal.get('to') == move.get('to')
    ]
    if move.get('kind') == 'place':
        matches = [
            legal
            for legal in valid_moves
            if legal['kind'] == 'place'
            and legal['to'] == move.get('to')
        ]
    if not matches:
        raise InvalidMove('That move is not connected or is not legal.')
    move = matches[0]

    board = state['board']
    if side == GOAT:
        if move['kind'] == 'place':
            destination = move['to']
            board[destination] = GOAT
            state['goats_placed'] += 1
            if state['goats_placed'] == GOAT_LIMIT:
                state['phase'] = 'movement'
        else:
            board[move['from']] = EMPTY
            board[move['to']] = GOAT
        state['turn'] = TIGER
    else:
        board[move['from']] = EMPTY
        board[move['to']] = TIGER
        if move['kind'] == 'capture':
            board[move['capture']] = EMPTY
            state['goats_captured'] += 1
            if state['goats_captured'] >= CAPTURE_LIMIT:
                state['winner'] = TIGER
        state['turn'] = GOAT

    if state['winner'] is None and state['turn'] == TIGER:
        if not legal_tiger_moves(state):
            state['winner'] = GOAT
    if state['winner'] is not None:
        state['is_draw'] = False
    return state


def easy_move(state, rng=None):
    rng = rng or random.SystemRandom()
    moves = legal_moves(state)
    if not moves:
        return None

    side = state['turn']
    if side == TIGER:
        captures = [move for move in moves if move['kind'] == 'capture']
        if captures and rng.random() < 0.65:
            return rng.choice(captures)
    return rng.choice(moves)


def medium_move(state, rng=None):
    rng = rng or random.SystemRandom()
    moves = legal_moves(state)
    if not moves:
        return None
    side = state['turn']

    if side == TIGER:
        captures = [move for move in moves if move['kind'] == 'capture']
        if captures:
            return rng.choice(captures)

    ranked = []
    for move in moves:
        next_state = apply_move(state, move)
        score = 0
        if side == TIGER:
            score += 40 * next_state['goats_captured']
            score += 8 * len(legal_goat_moves(next_state))
            if next_state['winner'] == TIGER:
                score += 10000
            if next_state['winner'] == GOAT:
                score -= 10000
        else:
            if next_state['winner'] == GOAT:
                score += 10000
            score += 20 * len(CONNECTIONS[move['to']]) if move.get('to') is not None else 0
            score -= 3 * len(legal_tiger_moves(next_state))
            if not legal_tiger_moves(next_state):
                score += 5000
        ranked.append((score + rng.random(), move))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return ranked[0][1]


def evaluate(state):
    if state['winner'] == TIGER:
        return 100000 + 100 * state['goats_captured']
    if state['winner'] == GOAT:
        return -100000
    score = 20 * state['goats_captured']
    score += 3 * len(legal_goat_moves(state))
    score -= 4 * len(legal_tiger_moves(state))
    score -= 25 * sum(1 for piece in state['board'] if piece == GOAT)
    score += 12 * sum(len(CONNECTIONS[position]) for position, piece in enumerate(state['board']) if piece == TIGER)
    return score


def hard_move(state, rng=None, depth=3):
    rng = rng or random.SystemRandom()
    moves = legal_moves(state)
    if not moves:
        return None
    rng.shuffle(moves)
    maximizing = state['turn'] == TIGER
    best_move = moves[0]
    best_score = -10**9 if maximizing else 10**9

    for move in moves:
        next_state = apply_move(state, move)
        score = _minimax(next_state, depth - 1, -10**9, 10**9, not maximizing)
        if maximizing and score > best_score:
            best_score = score
            best_move = move
        elif not maximizing and score < best_score:
            best_score = score
            best_move = move
    return best_move


def _minimax(state, depth, alpha, beta, maximizing):
    if state['winner'] is not None or depth <= 0:
        return evaluate(state)
    moves = legal_moves(state)
    if not moves:
        return evaluate(state)

    if maximizing:
        value = -10**9
        for move in moves:
            value = max(value, _minimax(apply_move(state, move), depth - 1, alpha, beta, False))
            alpha = max(alpha, value)
            if alpha >= beta:
                break
        return value

    value = 10**9
    for move in moves:
        value = min(value, _minimax(apply_move(state, move), depth - 1, alpha, beta, True))
        beta = min(beta, value)
        if alpha >= beta:
            break
    return value
