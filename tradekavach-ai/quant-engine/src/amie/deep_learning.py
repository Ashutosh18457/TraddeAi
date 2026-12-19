"""Deep Learning Engine — extensible protocol & honest optional-dependency registry.

Never fabricates deep learning predictions when PyTorch/TensorFlow is not installed.
"""

from __future__ import annotations

import importlib.util
from typing import Any, Dict, List, Protocol

import numpy as np

SUPPORTED_ARCHITECTURES: List[str] = ["LSTM", "GRU", "TFT", "TRANSFORMER"]


class DeepLearningUnavailableError(RuntimeError):
    """Raised when a deep-learning backend (e.g. PyTorch) is not installed."""


class DeepModelProtocol(Protocol):
    """Standard interface for future sequence/time-series deep learning models."""

    architecture: str

    def fit(self, X_seq: np.ndarray, y: np.ndarray) -> None:
        ...

    def predict_proba(self, X_seq: np.ndarray) -> np.ndarray:
        ...


def deep_learning_status() -> Dict[str, Any]:
    torch_ok = importlib.util.find_spec("torch") is not None
    tf_ok = importlib.util.find_spec("tensorflow") is not None
    return {
        "available": torch_ok or tf_ok,
        "torch_installed": torch_ok,
        "tensorflow_installed": tf_ok,
        "registered_architectures": SUPPORTED_ARCHITECTURES,
        "note": (
            "Deep learning backend available."
            if (torch_ok or tf_ok)
            else "No deep-learning runtime installed; classical/GBDT baselines remain active (zero fake DL outputs)."
        ),
    }


def require_deep_learning_backend(architecture: str) -> None:
    if architecture.upper() not in SUPPORTED_ARCHITECTURES:
        raise ValueError(f"Unsupported architecture {architecture!r}. Supported: {SUPPORTED_ARCHITECTURES}")
    status = deep_learning_status()
    if not status["available"]:
        raise DeepLearningUnavailableError(
            f"Architecture '{architecture}' requires PyTorch or TensorFlow, which is not installed."
        )
