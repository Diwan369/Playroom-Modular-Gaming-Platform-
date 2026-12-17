from django.core.exceptions import ValidationError
from django.db.models.fields.files import FieldFile

from PIL import Image

MAX_AVATAR_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_AVATAR_DIMENSION = 6000


def validate_avatar_upload(image):
    if image.size > MAX_AVATAR_UPLOAD_BYTES:
        raise ValidationError('Avatar images must be 5 MB or smaller.')

    is_stored_file = isinstance(image, FieldFile) and image._committed
    try:
        image.seek(0)
        with Image.open(image) as decoded_image:
            if decoded_image.format not in {'PNG', 'JPEG', 'WEBP'}:
                raise ValidationError('Use a PNG, JPEG, or WebP image.')
            if (
                decoded_image.width > MAX_AVATAR_DIMENSION
                or decoded_image.height > MAX_AVATAR_DIMENSION
            ):
                raise ValidationError(
                    'Avatar images must be no larger than 6000 × 6000 pixels.'
                )
    finally:
        if is_stored_file:
            image.close()
        else:
            image.seek(0)
