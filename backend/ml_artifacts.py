"""Disk persistence helpers for frozen SequenceAutoencoderArtifact JSON files (outside engine)."""

from __future__ import annotations

from pathlib import Path

from engine.ml_autoencoder import SequenceAutoencoderArtifact


def save_ml_artifact(artifact: SequenceAutoencoderArtifact, path: str | Path) -> Path:
    """Persist frozen ML autoencoder weights, vocab, and cutoff deterministically to disk."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(artifact.to_json(indent=2) + "\n", encoding="utf-8")
    return out


def load_ml_artifact(path: str | Path) -> SequenceAutoencoderArtifact:
    """Load frozen ML autoencoder artifact cleanly from disk."""
    return SequenceAutoencoderArtifact.from_json(Path(path).read_text(encoding="utf-8"))
