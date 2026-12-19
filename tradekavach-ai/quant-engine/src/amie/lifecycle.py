"""Controlled Continuous Learning: Champion/Challenger promotion gate & rollback registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ModelCandidateMetrics:
    model_version: str
    source_type: str  # REAL_MARKET | SYNTHETIC
    oos_rows: int
    log_loss: float
    brier_score: float
    ece: float
    all_leakage_checks_passed: bool


@dataclass
class ModelRegistryLifecycle:
    """Never auto-promotes unvalidated models; preserves full rollback history."""

    champion: Optional[ModelCandidateMetrics] = None
    history: List[Dict[str, Any]] = field(default_factory=list)
    previous_champions: List[ModelCandidateMetrics] = field(default_factory=list)

    def evaluate_promotion(
        self,
        challenger: ModelCandidateMetrics,
        *,
        min_oos_rows: int = 250,
        max_ece: float = 0.08,
        min_log_loss_improvement: float = 0.005,
        approved_by: Optional[str] = None,
    ) -> Dict[str, Any]:
        blockers: List[str] = []
        if challenger.source_type != "REAL_MARKET":
            blockers.append("Challenger trained on SYNTHETIC data (REAL_MARKET required).")
        if challenger.oos_rows < min_oos_rows:
            blockers.append(f"Insufficient OOS rows ({challenger.oos_rows} < {min_oos_rows}).")
        if not challenger.all_leakage_checks_passed:
            blockers.append("Walk-forward leakage checks failed.")
        if challenger.ece > max_ece:
            blockers.append(f"Calibration ECE {challenger.ece:.4f} exceeds max {max_ece:.4f}.")
        if not approved_by or not approved_by.strip():
            blockers.append("Explicit human/governance approval (`approved_by`) required.")
        if self.champion is not None:
            if challenger.log_loss > self.champion.log_loss - min_log_loss_improvement:
                blockers.append(
                    f"Challenger log_loss {challenger.log_loss:.4f} did not beat champion "
                    f"{self.champion.log_loss:.4f} by >= {min_log_loss_improvement:.4f}."
                )

        promoted = len(blockers) == 0
        if promoted:
            if self.champion is not None:
                self.previous_champions.append(self.champion)
            self.champion = challenger

        event = {
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "challenger": challenger.model_version,
            "promoted": promoted,
            "approved_by": approved_by,
            "blockers": blockers,
            "active_champion": self.champion.model_version if self.champion else None,
        }
        self.history.append(event)
        return event

    def rollback(self, *, reason: str) -> Dict[str, Any]:
        if not self.previous_champions:
            raise RuntimeError("No previous champion available for rollback.")
        current = self.champion
        restored = self.previous_champions.pop()
        self.champion = restored
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "event": "ROLLBACK",
            "from_version": current.model_version if current else None,
            "to_version": restored.model_version,
            "reason": reason,
        }
        self.history.append(event)
        return event
