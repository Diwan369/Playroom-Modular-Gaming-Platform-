import random

from .engine import InvalidMove, WINNING_LINES, play_move

DIFFICULTY_LEVELS = ('easy', 'medium', 'hard')


def choose_move(state, difficulty, *, rng=None):
    if difficulty not in DIFFICULTY_LEVELS:
        raise InvalidMove('Choose a valid AI difficulty.')

    board = state.get('board') if isinstance(state, dict) else None
    if not isinstance(board, list) or len(board) != 9:
        raise InvalidMove('The game board is invalid.')
    if state.get('current_player') != 'O':
        raise InvalidMove('It is not the AI turn.')

    legal_moves = [cell for cell, mark in enumerate(board) if mark is None]
    if not legal_moves:
        raise InvalidMove('There are no legal moves remaining.')
    play_move(state, legal_moves[0])

    chooser = rng or random
    if difficulty == 'easy':
        return chooser.choice(legal_moves)
    if difficulty == 'medium':
        return _choose_medium_move(board, legal_moves, chooser)
    return _choose_hard_move(board, legal_moves, chooser)


def _choose_medium_move(board, legal_moves, chooser):
    winning_move = _find_winning_move(board, 'O', legal_moves)
    if winning_move is not None:
        return winning_move

    blocking_move = _find_winning_move(board, 'X', legal_moves)
    if blocking_move is not None:
        return blocking_move

    best_score = float('-inf')
    best_moves = []
    for cell in legal_moves:
        candidate = board.copy()
        candidate[cell] = 'O'
        score = _opportunity_score(candidate)
        if score > best_score:
            best_score = score
            best_moves = [cell]
        elif score == best_score:
            best_moves.append(cell)
    return chooser.choice(best_moves)


def _choose_hard_move(board, legal_moves, chooser):
    best_score = float('-inf')
    best_moves = []
    for cell in legal_moves:
        candidate = board.copy()
        candidate[cell] = 'O'
        score = _minimax(
            candidate,
            'X',
            1,
            float('-inf'),
            float('inf'),
        )
        if score > best_score:
            best_score = score
            best_moves = [cell]
        elif score == best_score:
            best_moves.append(cell)
    return chooser.choice(best_moves)


def _find_winning_move(board, mark, legal_moves):
    for cell in legal_moves:
        candidate = board.copy()
        candidate[cell] = mark
        if _has_won(candidate, mark):
            return cell
    return None


def _opportunity_score(board):
    score = 0
    for line in WINNING_LINES:
        values = [board[cell] for cell in line]
        if 'X' in values:
            continue
        own_marks = values.count('O')
        if own_marks == 2:
            score += 100
        elif own_marks == 1:
            score += 10
    if board[4] == 'O':
        score += 3
    score += sum(2 for cell in (0, 2, 6, 8) if board[cell] == 'O')
    return score


def _minimax(board, current_player, depth, alpha, beta):
    if _has_won(board, 'O'):
        return 10 - depth
    if _has_won(board, 'X'):
        return depth - 10
    if all(mark is not None for mark in board):
        return 0

    if current_player == 'O':
        best_score = float('-inf')
        for cell, mark in enumerate(board):
            if mark is not None:
                continue
            candidate = board.copy()
            candidate[cell] = 'O'
            best_score = max(
                best_score,
                _minimax(candidate, 'X', depth + 1, alpha, beta),
            )
            alpha = max(alpha, best_score)
            if beta <= alpha:
                break
        return best_score

    best_score = float('inf')
    for cell, mark in enumerate(board):
        if mark is not None:
            continue
        candidate = board.copy()
        candidate[cell] = 'X'
        best_score = min(
            best_score,
            _minimax(candidate, 'O', depth + 1, alpha, beta),
        )
        beta = min(beta, best_score)
        if beta <= alpha:
            break
    return best_score


def _has_won(board, mark):
    return any(all(board[cell] == mark for cell in line) for line in WINNING_LINES)
