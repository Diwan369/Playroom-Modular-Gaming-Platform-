from django.urls import path

from . import views
from . import bagh_chal_views, bhurunge_views, dandibiyo_views
from . import sudoku_views

app_name = 'games'

urlpatterns = [
    path('', views.public_games, name='public_games'),
    path('library/', views.library, name='library'),
    path('tournaments/', views.tournaments, name='tournaments'),
    path(
        'bagh-chal/mode/',
        bagh_chal_views.mode_selection,
        name='bagh_mode_selection',
    ),
    path(
        'bagh-chal/difficulty/',
        views.difficulty_selection,
        {'game_slug': 'bagh-chal'},
        name='bagh_difficulty_selection',
    ),
    path(
        'bagh-chal/characters/',
        views.character_selection,
        {'game_slug': 'bagh-chal'},
        name='bagh_character_selection',
    ),
    path(
        'bagh-chal/versus/',
        views.versus,
        {'game_slug': 'bagh-chal'},
        name='bagh_versus',
    ),
    path(
        'bagh-chal/start/',
        bagh_chal_views.start_game,
        name='bagh_start_game',
    ),
    path('bagh-chal/play/', bagh_chal_views.play, name='bagh_play'),
    path('bagh-chal/move/', bagh_chal_views.move, name='bagh_move'),
    path(
        'bagh-chal/play-again/',
        bagh_chal_views.play_again,
        name='bagh_play_again',
    ),
    path('bagh-chal/result/', bagh_chal_views.result, name='bagh_result'),
    path(
        'dandibiyo/mode/',
        dandibiyo_views.mode_selection,
        name='dandi_mode_selection',
    ),
    path(
        'dandibiyo/difficulty/',
        dandibiyo_views.difficulty_selection,
        name='dandi_difficulty_selection',
    ),
    path(
        'dandibiyo/characters/',
        views.character_selection,
        {'game_slug': 'dandibiyo'},
        name='dandi_character_selection',
    ),
    path(
        'dandibiyo/versus/',
        dandibiyo_views.versus,
        name='dandi_versus',
    ),
    path(
        'dandibiyo/start/',
        dandibiyo_views.start_game,
        name='dandi_start_game',
    ),
    path('dandibiyo/play/', dandibiyo_views.play, name='dandi_play'),
    path('dandibiyo/action/', dandibiyo_views.action, name='dandi_action'),
    path(
        'dandibiyo/play-again/',
        dandibiyo_views.play_again,
        name='dandi_play_again',
    ),
    path('dandibiyo/result/', dandibiyo_views.result, name='dandi_result'),
    path(
        'bhurunge/mode/',
        bhurunge_views.mode_selection,
        name='bhurunge_mode_selection',
    ),
    path(
        'bhurunge/characters/',
        views.character_selection,
        {'game_slug': 'bhurunge'},
        name='bhurunge_character_selection',
    ),
    path(
        'bhurunge/versus/',
        bhurunge_views.versus,
        name='bhurunge_versus',
    ),
    path(
        'bhurunge/start/',
        bhurunge_views.start_game,
        name='bhurunge_start_game',
    ),
    path(
        'bhurunge/result/',
        bhurunge_views.result,
        name='bhurunge_result',
    ),
    path(
        'bhurunge/play-again/',
        bhurunge_views.play_again,
        name='bhurunge_play_again',
    ),
    path(
        'bhurunge/board/',
        bhurunge_views.board,
        name='bhurunge_board',
    ),
    path(
        'tournaments/<slug:slug>/register/',
        views.register_tournament,
        name='tournament_register',
    ),
    path(
        'tournaments/<slug:slug>/play/',
        views.tournament_event_play,
        name='tournament_event_play',
    ),
    path(
        'tournaments/<slug:tournament_slug>/matches/<int:match_id>/play/',
        views.tournament_match_play,
        name='tournament_match_play',
    ),
    path('sudoku/', sudoku_views.sudoku_start, name='sudoku_start'),
    path('sudoku/play/', sudoku_views.sudoku_play, name='sudoku_play'),
    path('sudoku/result/', sudoku_views.sudoku_result, name='sudoku_result'),
    path('sudoku/action/', sudoku_views.sudoku_action, name='sudoku_action'),
    path(
        'tic-tac-toe/mode/',
        views.mode_selection,
        name='mode_selection',
    ),
    path(
        'rock-paper-scissors/mode/',
        views.mode_selection,
        {'game_slug': 'rock-paper-scissors'},
        name='rps_mode_selection',
    ),
    path(
        'tic-tac-toe/difficulty/',
        views.difficulty_selection,
        name='difficulty_selection',
    ),
    path(
        'rock-paper-scissors/difficulty/',
        views.difficulty_selection,
        {'game_slug': 'rock-paper-scissors'},
        name='rps_difficulty_selection',
    ),
    path(
        'math-battle/mode/',
        views.mode_selection,
        {'game_slug': 'math-battle'},
        name='math_mode_selection',
    ),
    path(
        'math-battle/difficulty/',
        views.difficulty_selection,
        {'game_slug': 'math-battle'},
        name='math_difficulty_selection',
    ),
    path(
        'tic-tac-toe/characters/',
        views.character_selection,
        name='character_selection',
    ),
    path(
        'rock-paper-scissors/characters/',
        views.character_selection,
        {'game_slug': 'rock-paper-scissors'},
        name='rps_character_selection',
    ),
    path(
        'math-battle/characters/',
        views.character_selection,
        {'game_slug': 'math-battle'},
        name='math_character_selection',
    ),
    path('tic-tac-toe/versus/', views.versus, name='versus'),
    path(
        'rock-paper-scissors/versus/',
        views.versus,
        {'game_slug': 'rock-paper-scissors'},
        name='rps_versus',
    ),
    path(
        'math-battle/versus/',
        views.versus,
        {'game_slug': 'math-battle'},
        name='math_versus',
    ),
    path('tic-tac-toe/start/', views.start_game, name='start_game'),
    path(
        'rock-paper-scissors/start/',
        views.start_game,
        {'game_slug': 'rock-paper-scissors'},
        name='rps_start_game',
    ),
    path(
        'math-battle/start/',
        views.start_game,
        {'game_slug': 'math-battle'},
        name='math_start_game',
    ),
    path('tic-tac-toe/play-again/', views.play_again, name='play_again'),
    path(
        'rock-paper-scissors/play-again/',
        views.play_again,
        {'game_slug': 'rock-paper-scissors'},
        name='rps_play_again',
    ),
    path(
        'math-battle/play-again/',
        views.play_again,
        {'game_slug': 'math-battle'},
        name='math_play_again',
    ),
    path('tic-tac-toe/play/', views.play, name='play'),
    path(
        'rock-paper-scissors/play/',
        views.play,
        {'game_slug': 'rock-paper-scissors'},
        name='rps_play',
    ),
    path(
        'math-battle/play/',
        views.play,
        {'game_slug': 'math-battle'},
        name='math_play',
    ),
    path('tic-tac-toe/move/', views.make_move, name='make_move'),
    path(
        'rock-paper-scissors/move/',
        views.rps_move,
        name='rps_move',
    ),
    path(
        'math-battle/move/',
        views.math_move,
        name='math_move',
    ),
    path(
        'math-battle/resolve/',
        views.math_resolve,
        name='math_resolve',
    ),
    path(
        'math-battle/next/',
        views.math_next_question,
        name='math_next_question',
    ),
    path('tic-tac-toe/result/', views.result, name='result'),
    path(
        'rock-paper-scissors/result/',
        views.result,
        {'game_slug': 'rock-paper-scissors'},
        name='rps_result',
    ),
    path(
        'math-battle/result/',
        views.result,
        {'game_slug': 'math-battle'},
        name='math_result',
    ),
]
