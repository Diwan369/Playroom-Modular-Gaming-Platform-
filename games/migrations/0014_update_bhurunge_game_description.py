from django.db import migrations


def update_bhurunge_description(apps, schema_editor):
    PublicGame = apps.get_model('games', 'PublicGame')
    PublicGame.objects.using(schema_editor.connection.alias).filter(
        slug='bhurunge',
    ).update(
        eyebrow='LOCAL · LONGEST SPIN WINS',
        description=(
            'Launch your Bhurung and outspin Player 2. '
            'The top spinning longest wins.'
        ),
    )


def restore_bhurunge_preview_description(apps, schema_editor):
    PublicGame = apps.get_model('games', 'PublicGame')
    PublicGame.objects.using(schema_editor.connection.alias).filter(
        slug='bhurunge',
    ).update(
        eyebrow='LOCAL · VISUAL PREVIEW',
        description=(
            'A local two-player visual prototype. '
            'Collision physics and match results are not implemented yet.'
        ),
    )


class Migration(migrations.Migration):

    dependencies = [
        ('games', '0013_add_bagh_dandi_bhurunge'),
    ]

    operations = [
        migrations.RunPython(
            update_bhurunge_description,
            restore_bhurunge_preview_description,
        ),
    ]
