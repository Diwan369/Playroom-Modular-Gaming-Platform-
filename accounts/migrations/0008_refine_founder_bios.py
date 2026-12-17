from django.db import migrations


_BIOS = (
    (
        'diwan-ghimire',
        'Diwan is a BCA student at Ambition Guru College, Kathmandu, whose curiosity about AI, machine learning, and data science keeps him building and learning. As a PLAYROOM co-founder, he turns ideas into practical software and enjoys shaping clear, welcoming web experiences as he works toward becoming an AI engineer.',
    ),
    (
        'bibhushan-karki',
        'Bibhushan is a creative professional with a love for graphic design, video editing, and visual storytelling. As a PLAYROOM co-founder, he brings ideas to life through thoughtful visuals and engaging web design, drawing on his experience at Ambition Guru and as a student mentor at Unnati.',
    ),
)

_PREVIOUS_BIOS = (
    (
        'diwan-ghimire',
        'Diwan is a BCA student at Ambition Guru College, Kathmandu, with a strong interest in artificial intelligence, machine learning, and data science. As a co-founder of PLAYROOM, he enjoys turning ideas into practical software and intelligent digital experiences while working toward his goal of becoming an AI engineer. He is also interested in web design.',
    ),
    (
        'bibhushan-karki',
        'Bibhushan is a creative professional focused on graphic design, video editing, and visual storytelling. His experience includes design and video work at Ambition Guru and student mentoring at Unnati; he brings a thoughtful visual perspective to PLAYROOM and its player experience. He is also interested in web design.',
    ),
)


def _update_bios(apps, schema_editor, bios):
    TeamMember = apps.get_model('accounts', 'TeamMember')
    database = schema_editor.connection.alias
    for slug, introduction in bios:
        TeamMember.objects.using(database).filter(slug=slug).update(
            introduction=introduction,
        )


def refine_founder_bios(apps, schema_editor):
    _update_bios(apps, schema_editor, _BIOS)


def restore_founder_bios(apps, schema_editor):
    _update_bios(apps, schema_editor, _PREVIOUS_BIOS)


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0007_add_founder_links_and_web_design'),
    ]

    operations = [
        migrations.RunPython(
            refine_founder_bios,
            restore_founder_bios,
        ),
    ]
