from django.db import migrations


def expand_founder_bios(apps, schema_editor):
    TeamMember = apps.get_model('accounts', 'TeamMember')
    database = schema_editor.connection.alias
    introductions = (
        (
            'diwan-ghimire',
            'Diwan is a BCA student at Ambition Guru College, Kathmandu, with a strong interest in artificial intelligence, machine learning, and data science. As a co-founder of PLAYROOM, he enjoys turning ideas into practical software and intelligent digital experiences while working toward his goal of becoming an AI engineer.',
        ),
        (
            'bibhushan-karki',
            'Bibhushan is a creative professional focused on graphic design, video editing, and visual storytelling. His experience includes design and video work at Ambition Guru and student mentoring at Unnati; he brings a thoughtful visual perspective to PLAYROOM and its player experience.',
        ),
    )
    for slug, introduction in introductions:
        TeamMember.objects.using(database).filter(slug=slug).update(
            introduction=introduction,
        )


def restore_founder_bios(apps, schema_editor):
    TeamMember = apps.get_model('accounts', 'TeamMember')
    database = schema_editor.connection.alias
    introductions = (
        (
            'diwan-ghimire',
            'AI/ML enthusiast and BCA student at Ambition Guru College, focused on building practical software and intelligent solutions.',
        ),
        (
            'bibhushan-karki',
            'Creative professional interested in visual storytelling, motion design, and web design.',
        ),
    )
    for slug, introduction in introductions:
        TeamMember.objects.using(database).filter(slug=slug).update(
            introduction=introduction,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0005_update_founder_profiles'),
    ]

    operations = [
        migrations.RunPython(
            expand_founder_bios,
            restore_founder_bios,
        ),
    ]
