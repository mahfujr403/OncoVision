"""Single-model inference execution.

`ModelPredictor` runs inference for exactly one already-loaded model
instance. Per ADR-007, it never loads, downloads, or unloads models
itself; it only consumes an instance already provided by the
`AIRuntimeManager`.
"""

import asyncio
import threading
import time
from typing import Any

import numpy as np

from app.core.logging import get_logger
from app.ml.prediction.confidence import ConfidenceCalculator
from app.ml.prediction.exceptions import PredictionExecutionError
from app.ml.prediction.prediction_result import IndividualPrediction
from app.ml.schemas import ModelManifestEntry

logger = get_logger(__name__)

# One lock per model ID. All requests share one loaded instance of each model,
# and an interpreter holds the input and output of only one request at a time.
_MODEL_LOCKS: dict[str, threading.Lock] = {}


class ModelPredictor:
    """Executes inference for a single loaded model and formats its result."""

    def __init__(self, confidence_calculator: ConfidenceCalculator | None = None) -> None:
        self._confidence_calculator = confidence_calculator or ConfidenceCalculator()

    async def predict(
        self,
        entry: ModelManifestEntry,
        model: Any,
        input_tensor: np.ndarray,
    ) -> IndividualPrediction:
        """Run inference for one model and return its formatted individual prediction.

        Raises:
            PredictionExecutionError: If TensorFlow inference fails for any reason.
        """
        try:
            output, inference_time_ms = await asyncio.to_thread(
                self._run_inference, entry, model, input_tensor
            )
        except Exception as exc:
            logger.error("Inference failed for model '%s'.", entry.id, exc_info=True)
            raise PredictionExecutionError(
                f"Model '{entry.id}' failed during inference."
            ) from exc

        confidence = self._confidence_calculator.compute(
            probabilities=output,
            class_labels=entry.class_labels,
        )

        return IndividualPrediction(
            model_id=entry.id,
            model_name=entry.display_name,
            model_version=entry.version,
            predicted_label=confidence.top_class,
            predicted_class_index=confidence.top_class_index,
            confidence=confidence,
            probability_vector=confidence.raw_probabilities,
            inference_time_ms=inference_time_ms,
        )

    @staticmethod
    def _run_inference(
        entry: ModelManifestEntry, model: Any, input_tensor: np.ndarray
    ) -> tuple[np.ndarray, float]:
        """Run the blocking forward pass and return its output and time in ms.

        Executed inside `asyncio.to_thread` so a slow model never blocks the
        event loop. The lock is held in the thread, not in the event loop, so
        it stays held if the request is cancelled while the model still runs.
        The time does not include waiting for the lock.
        """
        with _MODEL_LOCKS.setdefault(entry.id, threading.Lock()):
            started_at = time.perf_counter()
            if entry.format == "tflite":
                output = ModelPredictor._run_tflite_inference(model, input_tensor)
            else:
                output = np.asarray(model.predict(input_tensor, verbose=0)[0])
            return output, round((time.perf_counter() - started_at) * 1000, 2)

    @staticmethod
    def _run_tflite_inference(interpreter: Any, input_tensor: np.ndarray) -> np.ndarray:
        """Run a forward pass through an already-allocated TFLite Interpreter."""
        input_details = interpreter.get_input_details()
        output_details = interpreter.get_output_details()

        tensor = input_tensor.astype(input_details[0]["dtype"], copy=False)

        if list(input_details[0]["shape"]) != list(tensor.shape):
            interpreter.resize_tensor_input(input_details[0]["index"], tensor.shape)
            interpreter.allocate_tensors()
            input_details = interpreter.get_input_details()
            output_details = interpreter.get_output_details()

        interpreter.set_tensor(input_details[0]["index"], tensor)
        interpreter.invoke()
        output = interpreter.get_tensor(output_details[0]["index"])
        return np.asarray(output[0])
