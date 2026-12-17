from django.db import migrations, models
import django.db.models.deletion


def set_tournament_play_formats(apps, schema_editor):
    Tournament = apps.get_model('games', 'Tournament')
    database = schema_editor.connection.alias
    Tournament.objects.using(database).filter(
        slug='tic-tac-toe-crown-clash',
    ).update(
        play_format='solo_ai',
        format='Solo vs AI · Wins, draws and losses',
        description='Take on the PLAYROOM AI, rack up wins, and claim the crown.',
    )
    Tournament.objects.using(database).filter(
        slug='sudoku-speedrun-open',
    ).update(play_format='solo_score')


def restore_bracket_play_formats(apps, schema_editor):
    Tournament = apps.get_model('games', 'Tournament')
    database = schema_editor.connection.alias
    Tournament.objects.using(database).filter(
        slug='tic-tac-toe-crown-clash',
    ).update(
        play_format='bracket',
        format='Single elimination · Best of 3',
        description='Outthink the bracket and claim three in a row to take the crown.',
    )
    Tournament.objects.using(database).filter(
        slug='sudoku-speedrun-open',
    ).update(play_format='bracket')


class Migration(migrations.Migration):

    dependencies = [
        ('games', '0011_only_tic_tac_toe_live'),
    ]

    operations = [
        migrations.AddField(
            model_name='tournament',
            name='play_format',
            field=models.CharField(
                choices=[
                    ('bracket', 'Head-to-head bracket'),
                    ('solo_ai', 'Solo vs AI'),
                    ('solo_score', 'Solo score'),
                ],
                default='bracket',
                max_length=12,
            ),
        ),
        migrations.AddField(
            model_name='matchrecord',
            name='tournament',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='event_match_records',
                to='games.tournament',
            ),
        ),
        migrations.RunPython(
            set_tournament_play_formats,
            restore_bracket_play_formats,
        ),
    ]
