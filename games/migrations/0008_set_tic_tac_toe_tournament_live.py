from django.db import migrations


def set_tournament_live(apps, schema_editor):
    Tournament = apps.get_model('games', 'Tournament')
    Tournament.objects.using(schema_editor.connection.alias).filter(
        slug='tic-tac-toe-crown-clash',
    ).update(status='live')


def set_tournament_upcoming(apps, schema_editor):
    Tournament = apps.get_model('games', 'Tournament')
    Tournament.objects.using(schema_editor.connection.alias).filter(
        slug='tic-tac-toe-crown-clash',
    ).update(status='upcoming')


class Migration(migrations.Migration):

    dependencies = [
        ('games', '0007_tournament'),
    ]

    operations = [
        migrations.RunPython(set_tournament_live, set_tournament_upcoming),
    ]
