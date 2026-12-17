from django.conf import settings
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .validators import validate_avatar_upload


AVATAR_ANIMATION_CHOICES = (
    ('idle', 'Idle'),
    ('run', 'Run'),
    ('power', 'Power pose'),
)


class PlayerProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='playroom_profile',
    )
    avatar = models.ForeignKey(
        'Avatar',
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        related_name='player_profiles',
    )
    custom_avatar = models.ImageField(
        upload_to='avatars/',
        blank=True,
        validators=[validate_avatar_upload],
    )
    avatar_animation = models.CharField(
        max_length=8,
        choices=AVATAR_ANIMATION_CHOICES,
        default='idle',
    )

    def __str__(self):
        return f'{self.user} profile'

    @property
    def selected_character(self):
        return self.avatar_id or ''

    @selected_character.setter
    def selected_character(self, value):
        self.avatar_id = getattr(value, 'slug', value) or None


class Avatar(models.Model):
    slug = models.SlugField(max_length=32, primary_key=True)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=255)
    image = models.ImageField(
        upload_to='avatars/catalog/',
        validators=[validate_avatar_upload],
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('sort_order', 'name')

    @property
    def id(self):
        return self.slug

    def __str__(self):
        return self.name


class TeamMember(models.Model):
    slug = models.SlugField(max_length=80, primary_key=True)
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=80)
    introduction = models.TextField()
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('sort_order', 'name')

    def __str__(self):
        return self.name


class TeamSocialLink(models.Model):
    member = models.ForeignKey(
        TeamMember,
        on_delete=models.CASCADE,
        related_name='social_links',
    )
    label = models.CharField(max_length=40)
    url = models.URLField(max_length=500)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('sort_order', 'label')

    def __str__(self):
        return f'{self.label} — {self.member.name}'


@receiver(post_delete, sender=PlayerProfile)
def delete_profile_avatar_file(sender, instance, **kwargs):
    if instance.custom_avatar:
        instance.custom_avatar.delete(save=False)
