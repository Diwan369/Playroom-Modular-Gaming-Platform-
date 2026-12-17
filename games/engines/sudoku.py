import random


GRID_SIZE = 9
CELL_COUNT = GRID_SIZE * GRID_SIZE
DIFFICULTY_CLUES = {
    'easy': 38,
    'medium': 31,
    'hard': 25,
}

# A known 17-clue puzzle is used only if randomized generation cannot reach
# the requested clue count. Its uniqueness is checked before it is trusted.
FALLBACK_PUZZLE = tuple(
    int(value)
    for value in (
        '000000010400000000020000000000050407008000300001090000'
        '300400200050100000000806000'
    )
)


class InvalidPuzzle(ValueError):
    pass


def _candidates(board, index):
    row, column = divmod(index, GRID_SIZE)
    used = set(board[row * GRID_SIZE:(row + 1) * GRID_SIZE])
    used.update(board[column::GRID_SIZE])
    box_row = row // 3 * 3
    box_column = column // 3 * 3
    used.update(
        board[(box_row + offset_row) * GRID_SIZE + box_column + offset_column]
        for offset_row in range(3)
        for offset_column in range(3)
    )
    return [digit for digit in range(1, 10) if digit not in used]


def count_solutions(board, limit=2):
    """Count solutions up to ``limit``; stop as soon as the limit is reached."""
    if len(board) != CELL_COUNT or limit < 1:
        raise InvalidPuzzle('A Sudoku board must contain 81 cells.')
    working = list(board)
    count = 0

    def search():
        nonlocal count
        if count >= limit:
            return

        best_index = None
        best_candidates = None
        for index, value in enumerate(working):
            if value:
                continue
            candidates = _candidates(working, index)
            if not candidates:
                return
            if best_candidates is None or len(candidates) < len(best_candidates):
                best_index = index
                best_candidates = candidates
                if len(candidates) == 1:
                    break

        if best_index is None:
            count += 1
            return

        for digit in best_candidates:
            working[best_index] = digit
            search()
            working[best_index] = 0
            if count >= limit:
                return

    if any(
        not isinstance(value, int)
        or isinstance(value, bool)
        or value not in range(10)
        for value in working
    ):
        raise InvalidPuzzle('Sudoku cells must be between 0 and 9.')
    if not _givens_are_valid(working):
        return 0
    search()
    return count


def _givens_are_valid(board):
    for row in range(GRID_SIZE):
        values = [value for value in board[row * GRID_SIZE:(row + 1) * GRID_SIZE] if value]
        if len(values) != len(set(values)):
            return False
    for column in range(GRID_SIZE):
        values = [board[row * GRID_SIZE + column] for row in range(GRID_SIZE) if board[row * GRID_SIZE + column]]
        if len(values) != len(set(values)):
            return False
    for box_row in range(0, GRID_SIZE, 3):
        for box_column in range(0, GRID_SIZE, 3):
            values = [
                board[(box_row + row) * GRID_SIZE + box_column + column]
                for row in range(3)
                for column in range(3)
                if board[(box_row + row) * GRID_SIZE + box_column + column]
            ]
            if len(values) != len(set(values)):
                return False
    return True


def _solve_one(board, rng):
    working = list(board)

    def search():
        best_index = None
        best_candidates = None
        for index, value in enumerate(working):
            if value:
                continue
            candidates = _candidates(working, index)
            if not candidates:
                return False
            if best_candidates is None or len(candidates) < len(best_candidates):
                best_index = index
                best_candidates = candidates
                if len(candidates) == 1:
                    break

        if best_index is None:
            return True

        rng.shuffle(best_candidates)
        for digit in best_candidates:
            working[best_index] = digit
            if search():
                return True
            working[best_index] = 0
        return False

    if not _givens_are_valid(working) or not search():
        return None
    return working


def _carve_puzzle(solution, clue_count, rng):
    puzzle = list(solution)
    cells = list(range(CELL_COUNT))
    rng.shuffle(cells)
    clues = CELL_COUNT
    for index in cells:
        if clues <= clue_count:
            break
        previous = puzzle[index]
        puzzle[index] = 0
        if count_solutions(puzzle, limit=2) == 1:
            clues -= 1
        else:
            puzzle[index] = previous
    return puzzle if clues == clue_count else None


def generate_puzzle(difficulty, rng=None):
    """Return (puzzle, solution) with a unique solution and target clue count."""
    if difficulty not in DIFFICULTY_CLUES:
        raise InvalidPuzzle('Choose Easy, Medium, or Hard.')
    rng = rng or random.SystemRandom()
    clue_count = DIFFICULTY_CLUES[difficulty]

    for _ in range(3):
        solution = _solve_one([0] * CELL_COUNT, rng)
        puzzle = _carve_puzzle(solution, clue_count, rng)
        if (
            puzzle is not None
            and count_solutions(puzzle, limit=2) == 1
            and all(value == 0 or value == solution[index] for index, value in enumerate(puzzle))
        ):
            return puzzle, solution

    fallback_solution = _solve_one(FALLBACK_PUZZLE, random.Random(0))
    if (
        fallback_solution is None
    ):
        raise InvalidPuzzle('A unique Sudoku puzzle could not be generated.')
    fallback = _carve_puzzle(fallback_solution, clue_count, random.Random(difficulty))
    if fallback is None or count_solutions(fallback, limit=2) != 1:
        raise InvalidPuzzle('A unique Sudoku puzzle could not be generated.')
    return fallback, fallback_solution


def conflicting_cells(board, index, value):
    """Return other filled cells that conflict with an attempted entry."""
    row, column = divmod(index, GRID_SIZE)
    related = set(range(row * GRID_SIZE, (row + 1) * GRID_SIZE))
    related.update(row_index * GRID_SIZE + column for row_index in range(GRID_SIZE))
    box_row = row // 3 * 3
    box_column = column // 3 * 3
    related.update(
        (box_row + offset_row) * GRID_SIZE + box_column + offset_column
        for offset_row in range(3)
        for offset_column in range(3)
    )
    return sorted(
        other_index
        for other_index in related
        if other_index != index and board[other_index] == value
    )


def is_complete(board, solution):
    return len(board) == CELL_COUNT and list(board) == list(solution)
