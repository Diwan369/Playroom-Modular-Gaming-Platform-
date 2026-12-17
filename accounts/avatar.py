def update_profile_avatar(
    profile,
    *,
    selected_character=None,
    custom_avatar=None,
    avatar_animation=None,
):
    previous_avatar_name = profile.custom_avatar.name

    if custom_avatar is not None:
        profile.custom_avatar = custom_avatar
        profile.selected_character = ''
    elif selected_character:
        profile.selected_character = selected_character
        profile.custom_avatar = None

    if avatar_animation:
        profile.avatar_animation = avatar_animation

    profile.save()

    if (
        previous_avatar_name
        and previous_avatar_name != profile.custom_avatar.name
    ):
        profile.custom_avatar.storage.delete(previous_avatar_name)

    return profile
