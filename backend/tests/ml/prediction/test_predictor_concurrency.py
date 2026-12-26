"""Requests that arrive together share one loaded model. Their results must not mix."""

import asyncio
import threading
import time

import numpy as np

from app.ml.prediction.predictor import ModelPredictor
from app.ml.schemas import ModelManifestEntry

CLASSES = 5
STEP_SECONDS = 0.005


class SharedInterpreter:
    """Keeps one input and one output, like a TensorFlow Lite interpreter."""

    def __init__(self, on_invoke=None) -> None:
        self._input = np.zeros((1, CLASSES), dtype=np.float32)
        self._output = np.zeros((1, CLASSES), dtype=np.float32)
        self._on_invoke = on_invoke

    def get_input_details(self):
        return [{"index": 0, "dtype": np.float32, "shape": [1, CLASSES]}]

    def get_output_details(self):
        return [{"index": 0}]

    def set_tensor(self, _index, tensor) -> None:
        self._input = tensor
        time.sleep(STEP_SECONDS)

    def invoke(self) -> None:
        if self._on_invoke:
            self._on_invoke()
        self._output = self._input.copy()
        time.sleep(STEP_SECONDS)

    def get_tensor(self, _index):
        return self._output.copy()


def _entry(model_id: str) -> ModelManifestEntry:
    return ModelManifestEntry(
        id=model_id,
        display_name=model_id,
        version="1",
        framework="tensorflow",
        format="tflite",
        repository="example/example",
        filename="model.tflite",
        priority=1,
        ensemble_weight=0.5,
        input_size=224,
        num_classes=CLASSES,
        class_labels=[f"class_{i}" for i in range(CLASSES)],
        sha256="0" * 64,
        description="Stand-in model",
    )


def _image_of(class_index: int) -> np.ndarray:
    return np.eye(CLASSES, dtype=np.float32)[[class_index]]


async def _predict_together(entry, model, count):
    # A new predictor for each request, as in the app
    return await asyncio.gather(
        *(ModelPredictor().predict(entry, model, _image_of(i % CLASSES)) for i in range(count))
    )


def test_requests_sharing_a_model_get_their_own_result():
    results = asyncio.run(_predict_together(_entry("shared"), SharedInterpreter(), 20))

    assert [r.predicted_class_index for r in results] == [i % CLASSES for i in range(20)]


def test_the_reported_time_does_not_include_waiting_for_other_requests():
    results = asyncio.run(_predict_together(_entry("timed"), SharedInterpreter(), 20))

    assert min(r.inference_time_ms for r in results) >= STEP_SECONDS * 1000
    # Twenty requests in a row take at least 200 ms. One request takes about 10 ms.
    assert sorted(r.inference_time_ms for r in results)[10] < 100


def test_two_different_models_can_still_run_together():
    both_running = threading.Barrier(2, timeout=5)

    async def run():
        return await asyncio.gather(
            *(
                ModelPredictor().predict(
                    _entry(name), SharedInterpreter(both_running.wait), _image_of(1)
                )
                for name in ("first", "second")
            )
        )

    assert len(asyncio.run(run())) == 2


def test_a_failed_prediction_does_not_block_the_next_one():
    calls = []

    def fail_once():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("broken")

    model, entry = SharedInterpreter(fail_once), _entry("fails_once")

    async def run():
        first = await asyncio.gather(
            ModelPredictor().predict(entry, model, _image_of(0)), return_exceptions=True
        )
        second = await asyncio.wait_for(ModelPredictor().predict(entry, model, _image_of(2)), 5)
        return first[0], second

    first, second = asyncio.run(run())
    assert isinstance(first, Exception)
    assert second.predicted_class_index == 2
