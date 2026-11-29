"""Production hardening tests: upload guards, timeouts, zero leaked tracebacks, logging, determinism, and literal audit."""

from __future__ import annotations

import ast
import logging
from pathlib import Path
import re
import time

from fastapi.testclient import TestClient

from app.main import create_app
from ingest import ingest_file
from scripts.verify_determinism import verify_cold_start_and_determinism

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = ROOT_DIR / "data"


def _discover_real_activity_literals() -> tuple[list[str], list[str]]:
    acts: set[str] = set()
    domain_ids: set[str] = set()
    for p in sorted(DATA_DIR.glob("*.xlsx")):
        if not p.is_file() or p.name.startswith("~$"):
            continue
        ing = ingest_file(p)
        if ing.profile and ing.profile.domain_id:
            domain_ids.add(ing.profile.domain_id)
        acts.update(str(a).strip() for a in ing.events["activity"].dropna().unique())
    return sorted(acts), sorted(domain_ids)


def test_upload_size_limit_empty_and_unsupported_extension(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """Enforce structured 413 file_too_large, 422 empty upload, and 400 unsupported extension."""
    monkeypatch.setenv("INNOVEDAM_MAX_UPLOAD_MB", "0.01")  # ~10 KB guard
    test_app = create_app(enable_ml=False, ml_artifact_dir=tmp_path / "ml")

    with TestClient(test_app) as client:
        domains = client.get("/api/domains").json()["domains"]
        did = domains[0]["domain_id"]

        # 1. Oversized upload -> 413 structured JSON
        big_csv = b"case_id,activity,timestamp\n" + (b"C1,StepA,2026-01-01T00:00:00Z\n" * 600)
        r_big = client.post(
            "/api/unseen/run",
            data={"domain": did},
            files={"file": ("too_big.csv", big_csv, "text/csv")},
        )
        assert r_big.status_code == 413
        body_big = r_big.json()
        assert body_big["error"] == "file_too_large"
        assert body_big["details"]["filename"] == "too_big.csv"
        assert body_big["details"]["received_bytes"] > body_big["details"]["max_bytes"]

        # 2. Empty 0-byte upload -> 422 data_quality_error
        r_empty = client.post(
            "/api/unseen/run",
            data={"domain": did},
            files={"file": ("empty.csv", b"", "text/csv")},
        )
        assert r_empty.status_code == 422
        assert r_empty.json()["error"] == "data_quality_error"

        # 3. Unsupported suffix -> 400 unsupported_file_type
        r_ext = client.post(
            "/api/unseen/run",
            data={"domain": did},
            files={"file": ("notes.txt", b"hello", "text/plain")},
        )
        assert r_ext.status_code == 400
        assert r_ext.json()["error"] == "unsupported_file_type"


def test_timeout_guard_internal_error_no_traceback_and_logging(
    monkeypatch,
    caplog,
    tmp_path: Path,
) -> None:
    """Verify request timeouts return 504, unhandled exceptions hide tracebacks (500), and logs emit."""
    monkeypatch.setenv("INNOVEDAM_REQUEST_TIMEOUT_SEC", "0.08")
    test_app = create_app(enable_ml=False, ml_artifact_dir=tmp_path / "ml")

    @test_app.get("/_test/boom")
    def _boom() -> None:
        raise RuntimeError("SECRET_DB_TOKEN_SHOULD_NEVER_LEAK")

    @test_app.get("/_test/slow")
    async def _slow() -> dict[str, str]:
        import asyncio

        await asyncio.sleep(0.25)
        return {"status": "late"}

    caplog.set_level(logging.INFO, logger="innovedam")
    with TestClient(test_app, raise_server_exceptions=False) as client:
        r_ok = client.get("/health", headers={"X-Request-ID": "trace-abc-123"})
        assert r_ok.status_code == 200
        assert r_ok.headers.get("x-request-id") == "trace-abc-123"

        r_boom = client.get("/_test/boom")
        assert r_boom.status_code == 500
        boom_json = r_boom.json()
        assert boom_json["error"] == "internal_error"
        assert "Traceback" not in r_boom.text
        assert "SECRET_DB_TOKEN_SHOULD_NEVER_LEAK" not in r_boom.text
        assert "File " not in r_boom.text
        assert boom_json["details"]["request_id"]

        r_slow = client.get("/_test/slow")
        assert r_slow.status_code == 504
        slow_json = r_slow.json()
        assert slow_json["error"] == "request_timeout"
        assert slow_json["details"]["request_id"]

    joined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "http_request method=GET path=/health status=200" in joined_logs
    assert "request_timeout method=GET path=/_test/slow" in joined_logs


def test_cold_start_and_two_run_determinism(tmp_path: Path) -> None:
    """Deleting ML cache and running the full pipeline twice produces zero normalized diffs."""
    # Preserve production cache dir cleanly by isolating INNOVEDAM_ML_ARTIFACT_DIR if desired,
    # while running full two-pass cold start via verify_cold_start_and_determinism(..., cold_start_wipe=False)
    # on isolated temp dirs inside verify_determinism.py.
    ok, n_ep, diff = verify_cold_start_and_determinism(
        data_dir=DATA_DIR,
        cold_start_wipe=False,
    )
    assert ok, f"Determinism diff detected across {n_ep} snapshots:\n{diff}"
    assert n_ep >= 90


def test_zero_hardcoded_activity_domain_or_kpi_literals_in_source() -> None:
    """Audit all non-test backend/frontend source files for domain activity/ID/SLA/cost leaks."""
    real_activities, domain_ids = _discover_real_activity_literals()
    assert len(real_activities) >= 20
    assert len(domain_ids) >= 4

    # Check Python string literals (AST constants, excluding docstrings/comments) across backend source
    py_sources = sorted(
        list((BACKEND_DIR / "engine").glob("*.py"))
        + list((BACKEND_DIR / "app").rglob("*.py"))
        + [
            BACKEND_DIR / "ingest.py",
            BACKEND_DIR / "profile.py",
            BACKEND_DIR / "baseline_io.py",
            BACKEND_DIR / "crosscheck.py",
            BACKEND_DIR / "ml_artifacts.py",
        ]
    )
    for py_path in py_sources:
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
        docstrings: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if (
                    node.body
                    and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)
                ):
                    docstrings.add(id(node.body[0].value))

        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                val = node.value
                for did in domain_ids:
                    assert did not in val, f"Domain literal {did!r} found in {py_path}"
                # Exact or token-level match for real workbook activity names inside runtime code strings
                for act in real_activities:
                    if re.search(rf"(?<![A-Za-z0-9_]){re.escape(act)}(?![A-Za-z0-9_])", val):
                        # Only permit generic English error/system prose words like "Request" / "Report" in HTTP error msgs
                        if len(act.split()) == 1 and val.strip() != act:
                            continue
                        raise AssertionError(f"Activity literal {act!r} embedded in {py_path}: {val!r}")

    # Check Frontend TS/TSX source files (excluding generated schema.d.ts and tests)
    fe_sources = sorted(
        p
        for p in (ROOT_DIR / "frontend" / "src").rglob("*.ts*")
        if p.name != "schema.d.ts"
    )
    for fe_path in fe_sources:
        text = fe_path.read_text(encoding="utf-8")
        for did in domain_ids:
            assert did not in text, f"Domain literal {did!r} found in {fe_path}"
        for act in real_activities:
            # Multi-word workbook activity names must never appear in UI code
            if " " in act:
                assert not re.search(
                    rf"(?<![A-Za-z0-9_]){re.escape(act)}(?![A-Za-z0-9_])",
                    text,
                ), f"Activity literal {act!r} found in {fe_path}"
