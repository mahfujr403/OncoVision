"""Open uploaded images safely."""

from io import BytesIO

from PIL import Image

from app.constants.app import SUPPORTED_IMAGE_FORMATS


def open_supported_image(contents: bytes) -> Image.Image:
    """Open `contents` with the readers for the supported formats only.

    Raises `UnidentifiedImageError` for every other format.
    """
    return Image.open(BytesIO(contents), formats=tuple(SUPPORTED_IMAGE_FORMATS))
