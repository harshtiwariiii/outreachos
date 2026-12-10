"""Signal weights edited in the UI, stored in the database.

The scorer reads weights from memory (agents.heuristics). They are reloaded from
the database before every analysis, so every server process agrees on them.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from .. import models
from ..agents import heuristics

WEIGHTS_KEY = "signal_weights"


def load(db: Session) -> dict[str, int]:
    row = db.get(models.AppSetting, WEIGHTS_KEY)
    heuristics.set_weight_overrides(row.value if row and isinstance(row.value, dict) else None)
    return heuristics.weight_overrides()


def save(db: Session, weights: dict[str, int]) -> dict[str, int]:
    heuristics.set_weight_overrides(weights)
    overrides = heuristics.weight_overrides()
    row = db.get(models.AppSetting, WEIGHTS_KEY)
    if row is None:
        db.add(models.AppSetting(key=WEIGHTS_KEY, value=overrides))
    else:
        row.value = overrides
    db.commit()
    return overrides


def reset(db: Session) -> None:
    row = db.get(models.AppSetting, WEIGHTS_KEY)
    if row is not None:
        db.delete(row)
        db.commit()
    heuristics.set_weight_overrides(None)
