"""Reproducible cold-start and two-run determinism verifier across all loaded domains."""

from __future__ import annotations

import argparse
import difflib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402
from app.registry import resolve_default_data_dir, resolve_default_ml_dir  # noqa: E402
from ingest import ingest_file  # noqa: E402


def _strip_wall_clock_timings(obj: Any) -> Any:
    """Recursively normalize non-semantic wall-clock runtime duration fields only."""
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if k in {"processing_ms", "train_seconds_cpu"}:
                out[k] = 0.0
            elif k == "json" and isinstance(v, str) and v.lstrip().startswith("{"):
                try:
                    parsed = json.loads(v)
                    out[k] = json.dumps(_strip_wall_clock_timings(parsed), indent=2, ensure_ascii=False)
                except Exception:
                    out[k] = v
            else:
                out[k] = _strip_wall_clock_timings(v)
        return out
    if isinstance(obj, list):
        return [_strip_wall_clock_timings(x) for x in obj]
    return obj


def capture_full_pipeline_snapshot(
    *,
    data_dir: Path,
    ml_dir: Path,
    fixed_ts: str,
) -> dict[str, Any]:
    """Boot fresh app with fixed deterministic timestamp and snapshot every endpoint across all domains."""
    prev_ts = os.environ.get("INNOVEDAM_DETERMINISTIC_TIMESTAMP")
    os.environ["INNOVEDAM_DETERMINISTIC_TIMESTAMP"] = fixed_ts
    try:
        snapshot: dict[str, Any] = {}
        app_instance = create_app(
            data_dir=data_dir,
            enable_ml=True,
            ml_artifact_dir=ml_dir,
            unseen_dir=ml_dir.parent / f"{ml_dir.name}_unseen",
        )
        with TestClient(app_instance) as client:
            domains_resp = client.get("/api/domains")
            assert domains_resp.status_code == 200, domains_resp.text
            domains_body = domains_resp.json()
            snapshot["GET:/api/domains"] = _strip_wall_clock_timings(domains_body)

            for dom in domains_body["domains"]:
                did = dom["domain_id"]
                acts = dom["known_activities"]
                cases_body = client.get(
                    "/api/cases", params={"domain": did, "page": 1, "page_size": 200}
                ).json()
                first_cid = cases_body["items"][0]["case_id"]

                get_routes: list[tuple[str, dict[str, Any]]] = [
                    ("/api/kpis", {"domain": did}),
                    ("/api/process-graph", {"domain": did, "layer": "observed"}),
                    ("/api/process-graph", {"domain": did, "layer": "standard"}),
                    ("/api/process-graph", {"domain": did, "layer": "diff"}),
                    ("/api/bottlenecks", {"domain": did}),
                    ("/api/variants", {"domain": did}),
                    ("/api/deviations", {"domain": did}),
                    ("/api/cases", {"domain": did, "page": 1, "page_size": 200}),
                    (f"/api/cases/{first_cid}", {"domain": did}),
                    ("/api/health-radar", {"domain": did}),
                    ("/api/volume-heatmap", {"domain": did, "mode": "weekday_hour", "metric": "avg_wait"}),
                    ("/api/trends", {"domain": did}),
                    ("/api/assumptions", {"domain": did}),
                    ("/api/recommendations", {"domain": did}),
                    ("/api/sop/candidates", {"domain": did}),
                    ("/api/sop/versions", {"domain": did}),
                    ("/api/ml/status", {}),
                    ("/api/ml/scores", {"domain": did, "scope": "loaded"}),
                    ("/api/ml/validation", {"domain": did}),
                ]
                for path, params in get_routes:
                    r = client.get(path, params=params)
                    assert r.status_code == 200, f"{path} {params} -> {r.status_code}: {r.text}"
                    key = f"GET:{path}:{did}:{json.dumps(params, sort_keys=True)}"
                    snapshot[key] = _strip_wall_clock_timings(r.json())

                sim_r = client.post(
                    "/api/simulate",
                    params={"domain": did},
                    json={
                        "action": "scale",
                        "target_type": "activity",
                        "activity": acts[0],
                        "processing_speedup_pct": 50.0,
                        "random_seed": 42,
                    },
                )
                assert sim_r.status_code == 200, sim_r.text
                snapshot[f"POST:/api/simulate:{did}"] = _strip_wall_clock_timings(sim_r.json())

                cop_r = client.post(
                    "/api/copilot",
                    json={"question": "why is cycle time high?", "domain": did},
                )
                assert cop_r.status_code == 200, cop_r.text
                snapshot[f"POST:/api/copilot:{did}"] = _strip_wall_clock_timings(cop_r.json())

                wb_path = data_dir / dom["source_file"]
                ing = ingest_file(wb_path)
                held_cids = sorted(str(c) for c in ing.events["case_id"].unique())[-25:]
                ev_sub = ing.events[ing.events["case_id"].astype(str).isin(set(held_cids))].copy()
                csv_bytes = ev_sub.to_csv(index=False).encode("utf-8")
                unseen_r = client.post(
                    "/api/unseen/run",
                    data={"domain": did},
                    files={"file": ("heldout_25.csv", csv_bytes, "text/csv")},
                )
                assert unseen_r.status_code == 200, unseen_r.text
                snapshot[f"POST:/api/unseen/run:{did}"] = _strip_wall_clock_timings(unseen_r.json())

                ml_unseen = client.get("/api/ml/scores", params={"domain": did, "scope": "unseen"})
                assert ml_unseen.status_code == 200, ml_unseen.text
                snapshot[f"GET:/api/ml/scores:unseen:{did}"] = _strip_wall_clock_timings(ml_unseen.json())

        return snapshot
    finally:
        if prev_ts is None:
            os.environ.pop("INNOVEDAM_DETERMINISTIC_TIMESTAMP", None)
        else:
            os.environ["INNOVEDAM_DETERMINISTIC_TIMESTAMP"] = prev_ts


def verify_cold_start_and_determinism(
    *,
    data_dir: Path | None = None,
    cold_start_wipe: bool = True,
) -> tuple[bool, int, str]:
    """Delete ML caches if cold_start_wipe=True, run pipeline twice cleanly, and diff canonical JSON."""
    target_data = data_dir or resolve_default_data_dir()
    fixed_ts = "2026-06-01T00:00:00+00:00"

    if cold_start_wipe:
        default_ml_dir = resolve_default_ml_dir()
        if default_ml_dir.exists():
            shutil.rmtree(default_ml_dir)

    with tempfile.TemporaryDirectory(prefix="innovedam_det_") as tmp:
        tmp_root = Path(tmp)
        snap1 = capture_full_pipeline_snapshot(
            data_dir=target_data,
            ml_dir=tmp_root / "run1_ml",
            fixed_ts=fixed_ts,
        )
        snap2 = capture_full_pipeline_snapshot(
            data_dir=target_data,
            ml_dir=tmp_root / "run2_ml",
            fixed_ts=fixed_ts,
        )

    txt1 = json.dumps(snap1, indent=2, sort_keys=True, ensure_ascii=False).splitlines()
    txt2 = json.dumps(snap2, indent=2, sort_keys=True, ensure_ascii=False).splitlines()
    diff_lines = list(
        difflib.unified_diff(txt1, txt2, fromfile="run_1_cold.json", tofile="run_2_cold.json", n=3)
    )
    if diff_lines:
        return False, len(snap1), "\n".join(diff_lines[:80])
    return True, len(snap1), ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify cold start & full-pipeline determinism.")
    parser.add_argument("--no-wipe", action="store_true", help="Keep default ML artifact dir.")
    args = parser.parse_args()

    ok, n_endpoints, diff_text = verify_cold_start_and_determinism(cold_start_wipe=not args.no_wipe)
    if not ok:
        print(f"DETERMINISM CHECK FAILED across {n_endpoints} snapshots:\n{diff_text}")
        return 1
    print(f"DETERMINISM & COLD-START PASSED: 0 diffs across {n_endpoints} endpoint snapshots (4 domains).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
