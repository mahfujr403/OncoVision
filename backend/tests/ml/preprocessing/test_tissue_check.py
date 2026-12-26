"""Pictures that are not stained tissue are refused before any model runs (P2-05).

A checkerboard once came back from the models as cancer with 99.80% confidence.

No patient picture is stored here. `REAL_TISSUE` holds only the 16 measured
numbers of real pictures that were kept out of the fitting: seven from LC25000
and seven from CRC-VAL-HE-7K. `drawn_tissue` is a drawing with similar colours
and grain, used where a test needs a whole file.
"""

import asyncio
import io
from unittest.mock import AsyncMock, Mock

import numpy as np
import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFilter
from starlette.datastructures import Headers

from app.api.v1.predictions.schemas import PredictionRequestSchema
from app.core.settings import Settings
from app.core.upload import UploadValidator
from app.database.session import get_db
from app.dependencies.auth import get_current_active_user
from app.main import app
from app.ml.preprocessing.exceptions import NotTissueImageError
from app.ml.preprocessing.image_preprocessor import ImagePreprocessor
from app.ml.preprocessing.tissue_check import TissueCheck, measure
from app.services.prediction_context import PredictionOptions
from app.services.prediction_service import PredictionService
from tests.admin.doubles import make_user

MESSAGE = (
    "This picture does not look like stained tissue, so it was not analysed. "
    "Please upload a colour image of an H&E stained slide."
)

REAL_TISSUE = [
    [
        1, 0.9994, -0.2288, 0, 0.995, 0.3864, 0.1525, 0.7454,
        0.1153, -4.2313, -3.8193, -3.4409, 0.2036, 0.0559, 0.2225, 2.5122,
    ],
    [
        1, 0.9998, -0.2423, 0, 0.9929, 0.5031, 0.168, 0.6437,
        0.131, -3.8128, -3.4444, -3.14, 0.398, 0.0599, 0.1184, 2.6448,
    ],
    [
        0.53, 0.9642, -0.0346, 0.2253, 0.9123, 0.2307, 0.2385, 0.709,
        0.132, -4.0916, -3.6425, -3.2745, 0.2392, 0.0647, 0.3555, 2.4128,
    ],
    [
        1, 1, -0.2187, 0, 0.9947, 0.4588, 0.1023, 0.6924,
        0.083, -4.3307, -4.1342, -3.9231, 0.1807, 0.0493, 0.1981, 2.1173,
    ],
    [
        1, 0.8946, -0.3386, 0.0006, 0.991, 0.4743, 0.1479, 0.6614,
        0.1166, -3.828, -3.4858, -3.239, 0.3627, 0.0424, 0.1378, 2.6247,
    ],
    [
        0.8999, 0.9833, -0.1145, 0.1813, 0.9316, 0.2645, 0.147, 0.7759,
        0.146, -3.1643, -2.9507, -2.9328, 0.6036, 0.0541, 0.0731, 2.8393,
    ],
    [
        0.8085, 0.9917, -0.0726, 0.2546, 0.9439, 0.2324, 0.1665, 0.8239,
        0.1319, -3.5064, -3.2119, -3.096, 0.4952, 0.0484, 0.1046, 2.6525,
    ],
    [
        0.9985, 0.9998, -0.2387, 0.0026, 0.9919, 0.7117, 0.1092, 0.6468,
        0.0921, -3.6316, -3.2943, -3.2278, 0.5325, 0.0198, 0.0802, 2.4926,
    ],
    [
        0.6025, 0.9997, 0.0715, 0.7964, 0.9672, 0.2724, 0.2667, 0.7202,
        0.2453, -3.3761, -3.0267, -2.8851, 0.4415, 0.1589, 0.332, 2.6848,
    ],
    [
        0.2641, 1, 0.0354, 0.9337, 0.9888, 0.0813, 0.1084, 0.8815,
        0.1151, -4.3402, -3.9614, -3.8897, 0.1099, 0.0567, 0.6518, 1.4304,
    ],
    [
        0.9899, 1, 0.029, 0.836, 0.9938, 0.3891, 0.1314, 0.5512,
        0.1764, -3.2406, -2.7271, -2.46, 0.6231, 0.0288, 0.0686, 3.0331,
    ],
    [
        0.9303, 1, 0.0463, 0.8627, 0.9897, 0.4427, 0.1597, 0.5181,
        0.1915, -3.7937, -3.3935, -3.1313, 0.4034, 0.1209, 0.1455, 2.963,
    ],
    [
        0.9768, 1, 0.0632, 0.955, 0.9924, 0.3855, 0.1277, 0.5997,
        0.1637, -3.1793, -2.8375, -2.7063, 0.6825, 0.0469, 0.0549, 3.0292,
    ],
    [
        0.8623, 1, -0.0187, 0.047, 0.9961, 0.1355, 0.0623, 0.8209,
        0.0839, -3.8169, -3.6672, -3.6576, 0.3747, 0.0299, 0.1574, 2.2263,
    ],
]


def drawn_tissue() -> Image.Image:
    random = np.random.default_rng(1)
    picture = Image.new("RGB", (256, 256), (232, 190, 218))
    pen = ImageDraw.Draw(picture)
    for _ in range(60):
        x, y = (int(v) for v in random.integers(-20, 256, 2))
        width, height = (int(v) for v in random.integers(30, 90, 2))
        colour = tuple(int(v) for v in random.integers((195, 130, 180), (240, 190, 225)))
        pen.ellipse((x, y, x + width, y + height), fill=colour)
    for _ in range(170):
        x, y = (int(v) for v in random.integers(0, 256, 2))
        size = int(random.integers(4, 9))
        colour = tuple(int(v) for v in random.integers((85, 45, 120), (135, 85, 165)))
        pen.ellipse((x - size, y - size, x + size, y + size + 2), fill=colour)
    picture = picture.filter(ImageFilter.GaussianBlur(1))
    grain = random.normal(0, 7, (256, 256, 1))
    return Image.fromarray(np.clip(np.asarray(picture, float) + grain, 0, 255).astype("uint8"))


def checkerboard(first=(0, 0, 0), second=(255, 255, 255)) -> Image.Image:
    squares = (np.indices((256, 256)) // 32).sum(0) % 2
    return Image.fromarray(np.where(squares[..., None], second, first).astype("uint8"))


def document() -> Image.Image:
    page = Image.new("RGB", (600, 800), "white")
    pen = ImageDraw.Draw(page)
    for line in range(40):
        pen.text((30, 20 + line * 19), "Report of the patient visit " * 3, fill="black")
    return page


def landscape() -> Image.Image:
    rows = np.linspace(0, 1, 256)[:, None, None]
    sky, grass = np.array([90, 150, 230.0]), np.array([60, 130, 40.0])
    noise = np.random.default_rng(2).normal(0, 12, (256, 256, 3))
    picture = np.where(rows < 0.55, sky + 60 * rows, grass) + noise
    return Image.fromarray(np.clip(picture, 0, 255).astype("uint8"))


NOT_TISSUE = {
    "checkerboard": checkerboard(),
    "purple and pink checkerboard": checkerboard((120, 60, 150), (230, 170, 205)),
    "blank": Image.new("RGB", (256, 256), "white"),
    "plain pink": Image.new("RGB", (256, 256), (225, 150, 190)),
    "document": document(),
    "landscape": landscape(),
    "colour noise": Image.fromarray(
        np.random.default_rng(3).integers(0, 255, (256, 256, 3), dtype="uint8")
    ),
    "grey copy of tissue": drawn_tissue().convert("L").convert("RGB"),
}


def png(picture: Image.Image) -> bytes:
    buffer = io.BytesIO()
    picture.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.mark.parametrize("numbers", REAL_TISSUE)
def test_real_tissue_is_accepted(numbers) -> None:
    check = TissueCheck()

    assert check.score_of(np.array(numbers)) > check.limit


@pytest.mark.parametrize("name", NOT_TISSUE)
def test_other_pictures_are_refused(name) -> None:
    with pytest.raises(NotTissueImageError) as refused:
        TissueCheck().require_tissue(NOT_TISSUE[name])

    assert refused.value.status_code == 400
    assert refused.value.message == MESSAGE


@pytest.mark.parametrize("size", [(64, 64), (768, 768), (1600, 1200)])
def test_the_size_of_the_picture_does_not_matter(size) -> None:
    TissueCheck().require_tissue(drawn_tissue().resize(size))


def test_the_measurement_gives_the_numbers_the_limit_was_set_for() -> None:
    """A changed measurement would make the stored weights meaningless without any error."""
    assert measure(drawn_tissue()) == pytest.approx([
        1, 1, -0.013, 0.4709, 0.9338, 0.3578, 0.1502, 0.6469,
        0.1626, -3.7008, -3.4002, -2.9296, 0.4447, 0.0524, 0.1114, 2.6441,
    ], abs=0.01)


def test_the_preprocessor_refuses_before_it_builds_the_model_input() -> None:
    preprocessor = ImagePreprocessor(settings=Settings(), tissue_check=TissueCheck())

    with pytest.raises(NotTissueImageError):
        preprocessor.preprocess(png(checkerboard()))
    assert preprocessor.preprocess(png(drawn_tissue())).preprocessing_success


def test_no_model_runs_and_nothing_is_saved_for_a_refused_picture() -> None:
    runtime, history = Mock(), AsyncMock()
    service = PredictionService(
        upload_validator=UploadValidator(),
        image_preprocessor=ImagePreprocessor(settings=Settings(), tissue_check=TissueCheck()),
        runtime_validator=runtime,
        prediction_engine=runtime,
    )
    upload = UploadFile(
        io.BytesIO(png(checkerboard())), filename="scan.png",
        headers=Headers({"content-type": "image/png"}),
    )

    options = PredictionOptions.from_request(PredictionRequestSchema())

    with pytest.raises(NotTissueImageError):
        asyncio.run(service.predict(image=upload, current_user=make_user(), options=options, history_service=history))

    assert runtime.mock_calls == []
    assert history.mock_calls == []


@pytest.fixture
def website():
    app.dependency_overrides[get_db] = lambda: AsyncMock()
    app.dependency_overrides[get_current_active_user] = make_user
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def test_the_visitor_reads_why_the_picture_was_refused(website) -> None:
    answer = website.post(
        "/api/v1/predictions", files={"image": ("scan.png", png(checkerboard()), "image/png")}
    )

    assert answer.status_code == 400
    assert answer.json()["message"] == MESSAGE


def test_a_tissue_picture_goes_on_to_the_models(website) -> None:
    """No model file exists in the tests, so the request stops one step later."""
    answer = website.post(
        "/api/v1/predictions", files={"image": ("scan.png", png(drawn_tissue()), "image/png")}
    )

    assert answer.json()["message"] != MESSAGE


def test_the_check_can_be_switched_off(monkeypatch) -> None:
    from app.dependencies import services

    monkeypatch.setattr(services, "get_settings", lambda: Settings(TISSUE_CHECK_ENABLED=False))
    services.get_image_preprocessor.cache_clear()
    try:
        assert services.get_image_preprocessor().preprocess(png(checkerboard()))
    finally:
        services.get_image_preprocessor.cache_clear()
