from django.db import migrations


_INTRODUCTION = (
    "Bibhushan is a BCA student at Ambition Guru College, Kathmandu, and "
    "Diwan's classmate, with a creative passion for graphic design, video "
    "editing, and visual storytelling. As a PLAYROOM co-founder, he brings "
    "ideas to life through thoughtful visuals and engaging web design, "
    "drawing on his experience at Ambition Guru and his work as a student "
    "mentor at Unnati."
)

_PREVIOUS_INTRODUCTION = (
    'Bibhushan is a creative professional with a love for graphic design, '
    'video editing, and visual storytelling. As a PLAYROOM co-founder, he '
    'brings ideas to life through thoughtful visuals and engaging web '
    'design, drawing on his experience at Ambition Guru and as a student '
    'mentor at Unnati.'
)


def update_classmate_bio(apps, schema_editor):
    TeamMember = apps.get_model('accounts', 'TeamMember')
    TeamMember.objects.using(schema_editor.connection.alias).filter(
        slug='bibhushan-karki',
    ).update(introduction=_INTRODUCTION)


def restore_previous_bio(apps, schema_editor):
    TeamMember = apps.get_model('accounts', 'TeamMember')
    TeamMember.objects.using(schema_editor.connection.alias).filter(
        slug='bibhushan-karki',
    ).update(introduction=_PREVIOUS_INTRODUCTION)


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0008_refine_founder_bios'),
    ]

    operations = [
        migrations.RunPython(
            update_classmate_bio,
            restore_previous_bio,
        ),
    ]
