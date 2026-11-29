"""Shared pytest fixtures keeping unseen-run persistence isolated per test."""

from __future__ import annotations

from pathlib import Path
import pytest


@pytest.fixture(autouse=True)
def _isolate_unseen_persistence_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Isolate persisted unseen runs inside per-test temp storage cleanly."""
    monkeypatch.setenv("INNOVEDAM_UNSEEN_DIR", str(tmp_path / "unseen_runs"))
