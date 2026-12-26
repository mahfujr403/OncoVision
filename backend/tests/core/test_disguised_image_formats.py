"""A file is read only as JPEG, PNG or TIFF, whatever its name and type say.

Pillow knows dozens of formats, and several of its security problems are in
readers for formats that this app never needs.
"""

import asyncio
from io import BytesIO

import pytest
from fastapi import UploadFile
from PIL import Image
from starlette.datastructures import Headers

from app.core.upload import CorruptedImageException, UploadValidator
from app.ml.prediction.exceptions import CorruptedImageError
from app.ml.prediction.validator import ImageValidator
from app.ml.preprocessing.exceptions import UnreadableImageError
from app.ml.preprocessing.validators import PreprocessingReadabilityValidator


def picture(image_format: str) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (300, 300), "white").save(buffer, format=image_format)
    return buffer.getvalue()


def upload(contents: bytes) -> UploadFile:
    return UploadFile(
        BytesIO(contents), filename="scan.jpg", headers=Headers({"content-type": "image/jpeg"})
    )


@pytest.mark.parametrize("image_format", ["GIF", "BMP", "PCX", "TGA"])
def test_other_formats_are_never_read(image_format) -> None:
    contents = picture(image_format)

    with pytest.raises(CorruptedImageException):
        asyncio.run(UploadValidator().validate(upload(contents)))
    with pytest.raises(UnreadableImageError):
        PreprocessingReadabilityValidator().validate_readable(contents)
    with pytest.raises(CorruptedImageError):
        ImageValidator().validate(contents)


@pytest.mark.parametrize("image_format", ["JPEG", "PNG", "TIFF"])
def test_supported_formats_still_work(image_format) -> None:
    contents = picture(image_format)

    assert asyncio.run(UploadValidator().validate(upload(contents))).width == 300
    assert PreprocessingReadabilityValidator().validate_readable(contents).size == (300, 300)
    assert ImageValidator().validate(contents).size == (300, 300)
