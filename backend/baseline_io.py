"""Disk persistence helpers for frozen BaselineStats artifacts (outside engine)."""

from __future__ import annotations

from pathlib import Path

from engine.conformance import BaselineStats


def save_baseline(baseline: BaselineStats, path: str | Path) -> Path:
    """Persist fitted BaselineStats JSON deterministically to disk."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(baseline.to_json(indent=2) + "\n", encoding="utf-8")
    return out


def load_baseline(path: str | Path) -> BaselineStats:
    """Load frozen BaselineStats JSON artifact from disk."""
    return BaselineStats.from_json(Path(path).read_text(encoding="utf-8"))
