from datetime import timedelta

from django.db import migrations, models
import django.db.models.deletion
from django.utils import timezone


TOURNAMENT_SLUG = 'sudoku-speedrun-open'


def seed_sudoku_tournament(apps, schema_editor):
    PublicGame = apps.get_model('games', 'PublicGame')
    Tournament = apps.get_model('games', 'Tournament')
    database = schema_editor.connection.alias
    game = PublicGame.objects.using(database).get(pk='sudoku')
    Tournament.objects.using(database).get_or_create(
        slug=TOURNAMENT_SLUG,
        defaults={
            'name': 'Sudoku Speedrun Open',
            'game': game,
            'description': 'Post your fastest completed puzzle. Clean solves rank ahead of equal-time runs.',
            'starts_at': timezone.now() + timedelta(days=7),
            'format': 'Solo leaderboard · Fastest time, then fewest mistakes and hints',
            'prize_pool': 200,
            'status': 'live',
            'max_players': 8,
            'is_active': True,
            'sort_order': 3,
        },
    )


def remove_sudoku_tournament(apps, schema_editor):
    Tournament = apps.get_model('games', 'Tournament')
    Tournament.objects.using(schema_editor.connection.alias).filter(
        slug=TOURNAMENT_SLUG,
    ).delete()


def activate_head_to_head_tournaments(apps, schema_editor):
    Tournament = apps.get_model('games', 'Tournament')
    Tournament.objects.using(schema_editor.connection.alias).filter(
        slug__in=('math-battle-blitz', 'rock-paper-scissors-rumble'),
    ).update(status='live')
    Tournament.objects.using(schema_editor.connection.alias).filter(
        slug__in=('math-battle-blitz', 'rock-paper-scissors-rumble'),
    ).update(format='Single elimination · Best of 3')


def restore_head_to_head_tournaments(apps, schema_editor):
    Tournament = apps.get_model('games', 'Tournament')
    Tournament.objects.using(schema_editor.connection.alias).filter(
        slug='math-battle-blitz',
    ).update(
        status='upcoming',
        format='Head-to-head · 5 rounds',
    )
    Tournament.objects.using(schema_editor.connection.alias).filter(
        slug='rock-paper-scissors-rumble',
    ).update(
        status='upcoming',
        format='Single elimination · Best of 5',
    )


class Migration(migrations.Migration):

    dependencies = [
        ('games', '0009_tournament_play'),
    ]

    operations = [
        migrations.AddField(
            model_name='sudokucompletion',
            name='tournament',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='sudoku_completions', to='games.tournament'),
        ),
        migrations.RunPython(
            seed_sudoku_tournament,
            remove_sudoku_tournament,
        ),
        migrations.RunPython(
            activate_head_to_head_tournaments,
            restore_head_to_head_tournaments,
        ),
    ]
