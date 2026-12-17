from django.contrib import admin
from django.utils.html import format_html

from .models import Avatar, TeamMember, TeamSocialLink


@admin.register(Avatar)
class AvatarAdmin(admin.ModelAdmin):
    list_display = ('image_preview', 'slug', 'name', 'is_active', 'sort_order')
    list_editable = ('is_active', 'sort_order')
    readonly_fields = ('image_preview',)
    search_fields = ('slug', 'name', 'description')
    ordering = ('sort_order', 'name')

    @admin.display(description='Image preview')
    def image_preview(self, obj):
        if not obj.image:
            return 'No image uploaded'
        return format_html('<img src="{}" width="72" alt="">', obj.image.url)

    def has_delete_permission(self, request, obj=None):
        return False


class TeamSocialLinkInline(admin.TabularInline):
    model = TeamSocialLink
    extra = 0


@admin.register(TeamMember)
class TeamMemberAdmin(admin.ModelAdmin):
    list_display = ('name', 'role', 'is_active', 'sort_order')
    list_editable = ('is_active', 'sort_order')
    search_fields = ('slug', 'name', 'introduction')
    ordering = ('sort_order', 'name')
    inlines = (TeamSocialLinkInline,)


@admin.register(TeamSocialLink)
class TeamSocialLinkAdmin(admin.ModelAdmin):
    list_display = ('label', 'member', 'url', 'sort_order')
    list_filter = ('member',)
    search_fields = ('label', 'member__name', 'url')
