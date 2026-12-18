"""Independent ML classifier factories (RandomForestClassifier & XGBClassifier)."""

from __future__ import annotations

from amie.config import ModelName


class ModelUnavailableError(RuntimeError):
    """Raised when a requested ML backend dependency cannot be imported or loaded."""


def build_classifier(name: ModelName, seed: int = 42):
    """Instantiate a fresh, deterministic classifier for a single symbol and fold."""
    if name == "random_forest":
        try:
            from sklearn.ensemble import RandomForestClassifier
        except (ImportError, OSError) as exc:
            raise ModelUnavailableError(
                "scikit-learn is required for RandomForestClassifier."
            ) from exc

        return RandomForestClassifier(
            n_estimators=100,
            max_depth=5,
            min_samples_leaf=5,
            random_state=seed,
            n_jobs=1,
        )

    if name == "xgboost":
        try:
            from xgboost import XGBClassifier
        except (ImportError, OSError, ValueError) as exc:
            raise ModelUnavailableError(
                "XGBoost could not load. Verify xgboost and OpenMP runtime installation."
            ) from exc

        return XGBClassifier(
            n_estimators=80,
            max_depth=3,
            learning_rate=0.05,
            subsample=1.0,
            colsample_bytree=1.0,
            random_state=seed,
            n_jobs=1,
            eval_metric="logloss",
            tree_method="hist",
        )

    raise ValueError(f"Unsupported model name: {name!r}")
