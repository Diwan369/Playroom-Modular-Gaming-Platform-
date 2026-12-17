from datetime import timedelta

from django.db import migrations, models
import django.db.models.deletion
from django.utils import timezone


TOURNAMENT_SLUGS = (
    'tic-tac-toe-crown-clash',
    'math-battle-blitz',
    'rock-paper-scissors-rumble',
)


def seed_tournaments(apps, schema_editor):
    PublicGame = apps.get_model('games', 'PublicGame')
    Tournament = apps.get_model('games', 'Tournament')
    database = schema_editor.connection.alias
    starts_at = timezone.now()
    tournaments = (
        (
            TOURNAMENT_SLUGS[0],
            'Tic-Tac-Toe Crown Clash',
            'tic-tac-toe',
            'Outthink the bracket and claim three in a row to take the crown.',
            7,
            'Single elimination · Best of 3',
            500,
            0,
        ),
        (
            TOURNAMENT_SLUGS[1],
            'Math Battle Blitz',
            'math-battle',
            'Solve under pressure in a fast-paced test of skill and accuracy.',
            14,
            'Head-to-head · 5 rounds',
            350,
            1,
        ),
        (
            TOURNAMENT_SLUGS[2],
            'Rock Paper Scissors Rumble',
            'rock-paper-scissors',
            'Read your rival, lock your choice, and fight through the arena.',
            21,
            'Single elimination · Best of 5',
            250,
            2,
        ),
    )
    for slug, name, game_slug, description, days, format_name, prize_pool, order in tournaments:
        Tournament.objects.using(database).get_or_create(
            slug=slug,
            defaults={
                'name': name,
                'game_id': game_slug,
                'description': description,
                'starts_at': starts_at + timedelta(days=days),
                'format': format_name,
                'prize_pool': prize_pool,
                'status': 'upcoming',
                'is_active': True,
                'sort_order': order,
            },
        )


def remove_seeded_tournaments(apps, schema_editor):
    Tournament = apps.get_model('games', 'Tournament')
    Tournament.objects.using(schema_editor.connection.alias).filter(
        slug__in=TOURNAMENT_SLUGS,
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('games', '0006_matchrecord_snapshot_image'),
    ]

    operations = [
        migrations.CreateModel(
            name='Tournament',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('slug', models.SlugField(max_length=80, unique=True)),
                ('name', models.CharField(max_length=120)),
                ('description', models.TextField()),
                ('starts_at', models.DateTimeField()),
                ('format', models.CharField(max_length=100)),
                ('prize_pool', models.PositiveIntegerField(default=0)),
                ('status', models.CharField(choices=[('upcoming', 'Upcoming'), ('live', 'Live now'), ('completed', 'Completed')], default='upcoming', max_length=12)),
                ('is_active', models.BooleanField(default=True)),
                ('sort_order', models.PositiveSmallIntegerField(default=0)),
                ('game', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='tournaments', to='games.publicgame')),
            ],
            options={
                'ordering': ('sort_order', 'starts_at'),
            },
        ),
        migrations.RunPython(seed_tournaments, remove_seeded_tournaments),
    ]
