from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from .models import MatchRecord


_WIDTH = 1200
_HEIGHT = 900
_BACKGROUND = '#0b1020'
_SURFACE = '#151c2d'
_CELL = '#1c2639'
_BORDER = '#3a465e'
_TEXT = '#f2f4f8'
_MUTED = '#a6afc2'
_GOLD = '#f4bd3d'
_CYAN = '#68d7e5'


def render_match_snapshot(game_slug, game, player_name, opponent_name):
    if not isinstance(game, dict):
        raise ValueError('A completed match state is required.')

    player_name = _snapshot_name(player_name, 'X')
    opponent_name = _snapshot_name(opponent_name, 'O')
    image = Image.new('RGB', (_WIDTH, _HEIGHT), _BACKGROUND)
    draw = ImageDraw.Draw(image)
    fonts = {
        'small': ImageFont.load_default(size=20),
        'medium': ImageFont.load_default(size=28),
        'large': ImageFont.load_default(size=42),
    }

    draw.rounded_rectangle(
        (24, 24, _WIDTH - 24, _HEIGHT - 24),
        radius=28,
        fill=_SURFACE,
        outline=_BORDER,
        width=2,
    )
    draw.text(
        (70, 72),
        'PLAYROOM  /  FINAL MATCH SNAPSHOT',
        fill=_GOLD,
        font=fonts['small'],
    )

    title = {
        MatchRecord.Game.TIC_TAC_TOE: 'TIC-TAC-TOE',
        MatchRecord.Game.ROCK_PAPER_SCISSORS: 'ROCK PAPER SCISSORS',
        MatchRecord.Game.MATH_BATTLE: 'MATH BATTLE',
    }.get(game_slug)
    if title is None:
        raise ValueError('The completed game has no snapshot renderer.')

    outcome = _outcome_label(game, player_name, opponent_name)
    draw.text((70, 132), title, fill=_TEXT, font=fonts['large'])
    draw.text(
        (_WIDTH - 70, 145),
        outcome,
        fill=_GOLD if not game.get('is_draw') else _MUTED,
        font=_fit_font(draw, outcome, 420, 28),
        anchor='rm',
    )
    draw.line((70, 190, _WIDTH - 70, 190), fill=_BORDER, width=2)

    if game_slug == MatchRecord.Game.TIC_TAC_TOE:
        _draw_tic_tac_toe(draw, game, player_name, opponent_name)
    elif game_slug == MatchRecord.Game.ROCK_PAPER_SCISSORS:
        _draw_rock_paper_scissors(draw, fonts, game, player_name, opponent_name)
    else:
        _draw_math_battle(draw, fonts, game, player_name, opponent_name)

    output = BytesIO()
    image.save(output, format='PNG', optimize=True)
    return output.getvalue()


def _outcome_label(game, player_name, opponent_name):
    if game.get('is_draw') is True:
        return 'MATCH DRAW'
    winner = game.get('winner')
    if winner not in ('X', 'O'):
        raise ValueError('The completed match has no valid winner.')
    winner_name = player_name if winner == 'X' else opponent_name
    return f'{winner_name} WINS'


def _draw_tic_tac_toe(draw, game, player_name, opponent_name):
    board = game.get('board')
    if (
        not isinstance(board, list)
        or len(board) != 9
        or any(mark not in (None, 'X', 'O') for mark in board)
    ):
        raise ValueError('The completed Tic-Tac-Toe board is invalid.')

    cell_size = 164
    gap = 14
    board_size = cell_size * 3 + gap * 2
    left = (_WIDTH - board_size) // 2
    top = 236
    winning_cells = set(game.get('winning_line', []))

    for index, mark in enumerate(board):
        row, column = divmod(index, 3)
        x = left + column * (cell_size + gap)
        y = top + row * (cell_size + gap)
        is_winning_cell = index in winning_cells
        draw.rounded_rectangle(
            (x, y, x + cell_size, y + cell_size),
            radius=20,
            fill='#263044' if is_winning_cell else _CELL,
            outline=_GOLD if is_winning_cell else _BORDER,
            width=3 if is_winning_cell else 2,
        )
        if mark == 'X':
            inset = 47
            draw.line(
                (x + inset, y + inset, x + cell_size - inset, y + cell_size - inset),
                fill=_GOLD,
                width=14,
            )
            draw.line(
                (x + cell_size - inset, y + inset, x + inset, y + cell_size - inset),
                fill=_GOLD,
                width=14,
            )
        elif mark == 'O':
            inset = 42
            draw.ellipse(
                (x + inset, y + inset, x + cell_size - inset, y + cell_size - inset),
                outline=_CYAN,
                width=14,
            )

    draw.text(
        (360, 812),
        f'X  {player_name}',
        fill=_GOLD,
        font=_fit_font(draw, f'X  {player_name}', 400, 20),
        anchor='mm',
    )
    draw.text(
        (840, 812),
        f'O  {opponent_name}',
        fill=_CYAN,
        font=_fit_font(draw, f'O  {opponent_name}', 400, 20),
        anchor='mm',
    )


def _draw_rock_paper_scissors(draw, fonts, game, player_name, opponent_name):
    rounds = game.get('rounds')
    if not isinstance(rounds, list) or not rounds:
        raise ValueError('The completed match has no final round to snapshot.')
    choices = rounds[-1].get('choices')
    scores = game.get('scores')
    if (
        not isinstance(choices, dict)
        or not isinstance(scores, dict)
        or any(
            choices.get(mark) not in ('rock', 'paper', 'scissors')
            for mark in ('X', 'O')
        )
    ):
        raise ValueError('The completed Rock Paper Scissors round is invalid.')

    players = (('X', player_name), ('O', opponent_name))
    for index, (mark, name) in enumerate(players):
        left = 120 + index * 510
        draw.rounded_rectangle(
            (left, 270, left + 450, 640),
            radius=24,
            fill=_CELL,
            outline=_BORDER,
            width=2,
        )
        draw.text(
            (left + 225, 325),
            name,
            fill=_MUTED,
            font=_fit_font(draw, name, 400, 20),
            anchor='mm',
        )
        draw.text(
            (left + 225, 440),
            choices[mark].upper(),
            fill=_GOLD if mark == 'X' else _CYAN,
            font=fonts['large'],
            anchor='mm',
        )
        draw.text(
            (left + 225, 555),
            f"MATCH SCORE  {scores.get(mark, 0)}",
            fill=_TEXT,
            font=fonts['medium'],
            anchor='mm',
        )

    draw.text(
        (_WIDTH // 2, 455),
        'VS',
        fill=_GOLD,
        font=fonts['medium'],
        anchor='mm',
    )


def _draw_math_battle(draw, fonts, game, player_name, opponent_name):
    rounds = game.get('rounds')
    scores = game.get('scores')
    if (
        not isinstance(rounds, list)
        or not rounds
        or not isinstance(scores, dict)
    ):
        raise ValueError('The completed Math Battle state is invalid.')

    final_round = rounds[-1]
    question = final_round.get('question')
    if not isinstance(question, dict):
        raise ValueError('The completed match has no final question to snapshot.')

    draw.rounded_rectangle(
        (120, 260, _WIDTH - 120, 660),
        radius=24,
        fill=_CELL,
        outline=_BORDER,
        width=2,
    )
    draw.text(
        (_WIDTH // 2, 330),
        'FINAL QUESTION',
        fill=_MUTED,
        font=fonts['small'],
        anchor='mm',
    )
    prompt = str(question.get('prompt', ''))
    draw.text(
        (_WIDTH // 2, 425),
        prompt,
        fill=_TEXT,
        font=_fit_font(draw, prompt, _WIDTH - 320, 42),
        anchor='mm',
    )
    draw.text(
        (_WIDTH // 2, 500),
        f"CORRECT ANSWER  {final_round.get('correct_answer', '')}",
        fill=_GOLD,
        font=fonts['medium'],
        anchor='mm',
    )
    score_text = (
        f"{player_name}  {scores.get('X', 0)}  -  "
        f"{scores.get('O', 0)}  {opponent_name}"
    )
    draw.text(
        (_WIDTH // 2, 590),
        score_text,
        fill=_CYAN,
        font=_fit_font(
            draw,
            score_text,
            _WIDTH - 320,
            28,
        ),
        anchor='mm',
    )


def _snapshot_name(name, mark):
    display_name = str(name).strip() or f'Player {mark}'
    if len(display_name) > 24:
        return f'{display_name[:21]}...'
    return display_name


def _fit_font(draw, text, max_width, size):
    font = ImageFont.load_default(size=size)
    while size > 18 and draw.textbbox((0, 0), text, font=font)[2] > max_width:
        size -= 2
        font = ImageFont.load_default(size=size)
    return font
