WINNING_LINES = (
    (0, 1, 2),
    (3, 4, 5),
    (6, 7, 8),
    (0, 3, 6),
    (1, 4, 7),
    (2, 5, 8),
    (0, 4, 8),
    (2, 4, 6),
)


class InvalidMove(ValueError):
    """Raised when a Tic-Tac-Toe move is not legal."""


def new_game():
    return {
        'board': [None] * 9,
        'current_player': 'X',
        'winner': None,
        'winning_line': [],
        'is_draw': False,
    }


def play_move(state, cell):
    if not isinstance(state, dict):
        raise InvalidMove('The game state is invalid.')
    board = state.get('board')
    if (
        not isinstance(board, list)
        or len(board) != 9
        or any(mark not in (None, 'X', 'O') for mark in board)
    ):
        raise InvalidMove('The game board is invalid.')
    if state.get('winner') or state.get('is_draw'):
        raise InvalidMove('This game has already finished.')
    if isinstance(cell, bool) or not isinstance(cell, int) or not 0 <= cell < 9:
        raise InvalidMove('Choose a valid board cell.')
    if board[cell] is not None:
        raise InvalidMove('That cell is already occupied.')

    current_player = state.get('current_player')
    if current_player not in ('X', 'O'):
        raise InvalidMove('The current player is invalid.')

    updated_board = board.copy()
    updated_board[cell] = current_player
    winning_line = next(
        (
            line
            for line in WINNING_LINES
            if all(updated_board[position] == current_player for position in line)
        ),
        None,
    )
    is_draw = winning_line is None and all(mark is not None for mark in updated_board)

    return {
        'board': updated_board,
        'current_player': current_player if winning_line or is_draw else (
            'O' if current_player == 'X' else 'X'
        ),
        'winner': current_player if winning_line else None,
        'winning_line': list(winning_line) if winning_line else [],
        'is_draw': is_draw,
    }
