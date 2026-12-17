from django.db import migrations


TOURNAMENT_SLUGS = (
    'math-battle-blitz',
    'rock-paper-scissors-rumble',
    'sudoku-speedrun-open',
)


def set_only_tic_tac_toe_live(apps, schema_editor):
    Tournament = apps.get_model('games', 'Tournament')
    database = schema_editor.connection.alias
    Tournament.objects.using(database).filter(
        slug='tic-tac-toe-crown-clash',
    ).update(status='live')
    Tournament.objects.using(database).filter(
        slug__in=TOURNAMENT_SLUGS,
    ).update(status='upcoming')


def restore_other_tournaments_live(apps, schema_editor):
    Tournament = apps.get_model('games', 'Tournament')
    Tournament.objects.using(schema_editor.connection.alias).filter(
        slug__in=TOURNAMENT_SLUGS,
    ).update(status='live')


class Migration(migrations.Migration):

    dependencies = [
        ('games', '0010_sudoku_tournament'),
    ]

    operations = [
        migrations.RunPython(
            set_only_tic_tac_toe_live,
            restore_other_tournaments_live,
        ),
    ]
