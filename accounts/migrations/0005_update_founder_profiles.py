from django.db import migrations


def update_founder_profiles(apps, schema_editor):
    TeamMember = apps.get_model('accounts', 'TeamMember')
    database = schema_editor.connection.alias
    founders = (
        (
            'diwan-ghimire',
            'Co-Founder | AI/ML Enthusiast',
            'AI/ML enthusiast and BCA student at Ambition Guru College, focused on building practical software and intelligent solutions.',
        ),
        (
            'bibhushan-karki',
            'Co-Founder | Graphic Designer / Video Editor',
            'Creative professional interested in visual storytelling, motion design, and web design.',
        ),
    )
    for slug, role, introduction in founders:
        TeamMember.objects.using(database).filter(slug=slug).update(
            role=role,
            introduction=introduction,
        )


def restore_founder_profiles(apps, schema_editor):
    TeamMember = apps.get_model('accounts', 'TeamMember')
    database = schema_editor.connection.alias
    founders = (
        (
            'diwan-ghimire',
            'A core builder behind PLAYROOM, helping shape the platform into a welcoming modular gaming experience.',
        ),
        (
            'bibhushan-karki',
            'A core builder behind PLAYROOM, helping design and develop the games and experiences that bring the platform to life.',
        ),
    )
    for slug, introduction in founders:
        TeamMember.objects.using(database).filter(slug=slug).update(
            role='Founder',
            introduction=introduction,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0004_alter_avatar_image'),
    ]

    operations = [
        migrations.RunPython(
            update_founder_profiles,
            restore_founder_profiles,
        ),
    ]
