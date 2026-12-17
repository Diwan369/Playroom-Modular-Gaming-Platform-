from django.db import migrations


_FOUNDER_BIOS = (
    (
        'diwan-ghimire',
        'Diwan is a BCA student at Ambition Guru College, Kathmandu, with a strong interest in artificial intelligence, machine learning, and data science. As a co-founder of PLAYROOM, he enjoys turning ideas into practical software and intelligent digital experiences while working toward his goal of becoming an AI engineer. He is also interested in web design.',
    ),
    (
        'bibhushan-karki',
        'Bibhushan is a creative professional focused on graphic design, video editing, and visual storytelling. His experience includes design and video work at Ambition Guru and student mentoring at Unnati; he brings a thoughtful visual perspective to PLAYROOM and its player experience. He is also interested in web design.',
    ),
)

_FOUNDER_LINKS = (
    ('diwan-ghimire', 'LinkedIn', 'https://www.linkedin.com/in/diwan-ghimire-54963a322/'),
    ('bibhushan-karki', 'GitHub', 'https://github.com/bibhushan-labs'),
    ('bibhushan-karki', 'LinkedIn', 'https://www.linkedin.com/in/bibhushan-karki-3ba27a32b/'),
)


def update_founder_profiles(apps, schema_editor):
    TeamMember = apps.get_model('accounts', 'TeamMember')
    TeamSocialLink = apps.get_model('accounts', 'TeamSocialLink')
    database = schema_editor.connection.alias

    for slug, introduction in _FOUNDER_BIOS:
        TeamMember.objects.using(database).filter(slug=slug).update(
            introduction=introduction,
        )

    for member_slug, label, url in _FOUNDER_LINKS:
        TeamSocialLink.objects.using(database).update_or_create(
            member_id=member_slug,
            label=label,
            defaults={'url': url},
        )


def restore_founder_profiles(apps, schema_editor):
    TeamMember = apps.get_model('accounts', 'TeamMember')
    TeamSocialLink = apps.get_model('accounts', 'TeamSocialLink')
    database = schema_editor.connection.alias
    previous_bios = (
        (
            'diwan-ghimire',
            'Diwan is a BCA student at Ambition Guru College, Kathmandu, with a strong interest in artificial intelligence, machine learning, and data science. As a co-founder of PLAYROOM, he enjoys turning ideas into practical software and intelligent digital experiences while working toward his goal of becoming an AI engineer.',
        ),
        (
            'bibhushan-karki',
            'Bibhushan is a creative professional focused on graphic design, video editing, and visual storytelling. His experience includes design and video work at Ambition Guru and student mentoring at Unnati; he brings a thoughtful visual perspective to PLAYROOM and its player experience.',
        ),
    )
    for slug, introduction in previous_bios:
        TeamMember.objects.using(database).filter(slug=slug).update(
            introduction=introduction,
        )

    for member_slug, label, url in _FOUNDER_LINKS:
        TeamSocialLink.objects.using(database).filter(
            member_id=member_slug,
            label=label,
            url=url,
        ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0006_expand_founder_bios'),
    ]

    operations = [
        migrations.RunPython(
            update_founder_profiles,
            restore_founder_profiles,
        ),
    ]
