"""Tests verifying ML second opinion runtime, fit/apply isolation, and byte-identical feature-flag isolation."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import time

from fastapi.testclient import TestClient
import pandas as pd

from app.main import create_app
import app.registry as registry_mod
from engine import (
    ConformanceAssumptions,
    SequenceAutoencoderConfig,
    apply_baseline,
    fit_baseline,
    fit_sequence_autoencoder,
    reconstruct_log,
    score_traces_with_frozen_ae,
)
from engine.views import ViewAssumptions
from ingest import ingest_file
from ml_artifacts import load_ml_artifact, save_ml_artifact
from profile import infer_missing_profile_fields, load_domain_profile

BACKEND_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BACKEND_DIR.parent / "data"


def _load_real_domain_bundles() -> list[tuple[str, object, object, list, list]]:
    workbooks = sorted(
        p for p in DATA_DIR.glob("*.xlsx") if p.is_file() and not p.name.startswith("~$")
    )
    assert len(workbooks) >= 4
    bundles = []
    for wb_path in workbooks:
        ing = ingest_file(wb_path)
        raw_prof = ing.profile if ing.profile is not None else load_domain_profile(wb_path)
        prof = infer_missing_profile_fields(raw_prof, wb_path)
        domain_id = prof.domain_id or wb_path.stem
        traces = reconstruct_log(ing.events, prof, cases=ing.cases)
        va = ViewAssumptions()
        conf_cfg = ConformanceAssumptions(
            approval_activities=list(va.approval_activities),
            allow_missing_approval_activities=va.allow_missing_approval_activities,
            wait_delay_percentile=va.wait_delay_percentile,
            min_transition_samples=va.min_transition_samples,
            baseline_median_scope=va.baseline_median_scope,
        )
        bl = fit_baseline(traces, prof, fitted_at_utc="2026-06-01T00:00:00+00:00")
        confs = apply_baseline(traces, bl, prof, cases=ing.cases, assumptions=conf_cfg)
        bundles.append((domain_id, prof, ing, traces, confs))
    return bundles


def test_ml_training_speed_capacity_determinism_all_domains(tmp_path: Path) -> None:
    """Every domain fits deterministically on CPU well under 60s with compact parameter budget."""
    cfg = SequenceAutoencoderConfig()
    for domain_id, _prof, _ing, traces, confs in _load_real_domain_bundles():
        art_a, scores_a = fit_sequence_autoencoder(
            traces,
            confs,
            domain_id=domain_id,
            fitted_at_utc="2026-06-01T00:00:00+00:00",
            config=cfg,
        )
        art_b, scores_b = fit_sequence_autoencoder(
            traces,
            confs,
            domain_id=domain_id,
            fitted_at_utc="2026-06-01T00:00:00+00:00",
            config=cfg,
        )

        # Budget & regularization sanity checks for N=125 cohort
        assert art_a.training_summary["train_seconds_cpu"] < 60.0
        assert art_a.training_summary["n_parameters"] < 2000
        assert art_a.training_summary["n_normal_train_cases"] < len(traces)

        # Strict determinism of fitted weights, frozen threshold, OOF distribution, and per-case scores
        assert art_a.state_dict_lists == art_b.state_dict_lists
        assert art_a.frozen_threshold == art_b.frozen_threshold
        assert art_a.oof_normal_scores == art_b.oof_normal_scores
        assert scores_a == scores_b

        # Disk artifact save/load roundtrip preserves exact frozen inference
        artifact_file = save_ml_artifact(art_a, tmp_path / domain_id / "ae_v1.json")
        reloaded = load_ml_artifact(artifact_file)
        assert reloaded.state_dict_lists == art_a.state_dict_lists
        assert reloaded.frozen_threshold == art_a.frozen_threshold
        rescored = score_traces_with_frozen_ae(reloaded, traces)
        assert rescored == scores_a

        # Structural deviations detected while timing/queue blind spot stays visible in metrics
        oof_vs_all = art_a.validation_summary["oof_calibrated_vs_rules"]["vs_all_findings"]
        assert oof_vs_all["metrics"]["precision"] >= 0.70
        per_find = oof_vs_all["per_finding_detection"]
        for finding_key, stats in per_find.items():
            if "QUEUE" in finding_key:
                # Timing-only anomalies cannot be detected reliably from activity sequences alone
                assert stats["recall"] < 0.75


def test_ml_strict_fit_apply_split_and_heldout_stability() -> None:
    """Frozen autoencoder threshold and weights never change when applied to 1 or 25 unseen traces."""
    domain_id, prof, ing, traces, _confs = _load_real_domain_bundles()[0]
    sorted_traces = sorted(traces, key=lambda t: t.case_id)
    pub_traces = sorted_traces[:100]
    unseen_traces = sorted_traces[100:125]

    va = ViewAssumptions()
    conf_cfg = ConformanceAssumptions(
        approval_activities=list(va.approval_activities),
        allow_missing_approval_activities=va.allow_missing_approval_activities,
        wait_delay_percentile=va.wait_delay_percentile,
        min_transition_samples=va.min_transition_samples,
        baseline_median_scope=va.baseline_median_scope,
    )
    pub_bl = fit_baseline(pub_traces, prof, fitted_at_utc="2026-06-01T00:00:00+00:00")
    pub_confs = apply_baseline(pub_traces, pub_bl, prof, assumptions=conf_cfg)
    art, _ = fit_sequence_autoencoder(
        pub_traces,
        pub_confs,
        domain_id=domain_id,
        fitted_at_utc="2026-06-01T00:00:00+00:00",
    )
    saved_threshold = art.frozen_threshold

    batch_25 = score_traces_with_frozen_ae(art, unseen_traces)
    assert len(batch_25) == len(unseen_traces)
    assert art.frozen_threshold == saved_threshold

    # Scoring a single unseen case in isolation matches its score inside batch_25 bit-for-bit
    single_target = unseen_traces[0]
    batch_1 = score_traces_with_frozen_ae(art, [single_target])
    in_25 = next(r for r in batch_25 if r["case_id"] == single_target.case_id)
    assert batch_1[0] == in_25

    # Synthetic unseen trace with novel out-of-vocab token produces elevated reconstruction error
    novel_step = "UNSEEN_NOVEL_BYPASS_STEP"
    synthetic_trace = replace(
        single_target,
        case_id=f"{single_target.case_id}_NOVEL",
        ordered_path=[single_target.ordered_path[0], novel_step, single_target.ordered_path[-1]],
    )
    novel_res = score_traces_with_frozen_ae(art, [synthetic_trace])[0]
    assert novel_res["recon_error"] > art.training_summary["oof_normal_median"]
    assert novel_res["frozen_threshold"] == round(saved_threshold, 6)
    assert any(st["activity"] == novel_step for st in novel_res["top_anomalous_steps"])
    assert novel_res["epistemic_type"] == "computed statistic"
    assert novel_res["experimental"] is True


def test_ml_feature_flag_off_vs_on_byte_identical_benchmarks(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """All benchmark endpoints return strictly byte-identical HTTP payloads with ML flag off vs on."""
    monkeypatch.setattr(registry_mod, "_utc_now_iso", lambda: "2026-06-01T00:00:00+00:00")
    tick_values = iter(float(i) for i in range(1, 50000))
    monkeypatch.setattr(registry_mod.time, "perf_counter", lambda: next(tick_values))

    app_off = create_app(enable_ml=False, ml_artifact_dir=tmp_path / "ml_off")
    app_on = create_app(enable_ml=True, ml_artifact_dir=tmp_path / "ml_on")

    bundles = _load_real_domain_bundles()

    with TestClient(app_off) as c_off, TestClient(app_on) as c_on:
        # Feature flag status routes behave as expected
        st_off = c_off.get("/api/ml/status")
        assert st_off.status_code == 200
        assert st_off.json()["enabled"] is False
        assert st_off.json()["experimental"] is True
        assert st_off.json()["loaded_domains"] == []

        st_on = c_on.get("/api/ml/status")
        assert st_on.status_code == 200
        assert st_on.json()["enabled"] is True
        assert st_on.json()["experimental"] is True
        assert len(st_on.json()["loaded_domains"]) == len(bundles)

        first_domain = bundles[0][0]
        assert c_off.get("/api/ml/scores", params={"domain": first_domain}).status_code == 404
        assert c_off.get("/api/ml/validation", params={"domain": first_domain}).status_code == 404

        assert c_off.get("/api/domains").content == c_on.get("/api/domains").content

        for domain_id, _prof, ing, traces, _confs in bundles:
            sorted_cids = sorted(t.case_id for t in traces)
            sample_cid = sorted_cids[0]
            known_act = sorted(ing.events["activity"].astype(str).unique())[0]

            # Build deterministic 25-case CSV bytes for unseen run verification
            subset_cids = set(sorted_cids[-25:])
            ev_sub = ing.events[ing.events["case_id"].astype(str).isin(subset_cids)].copy()
            csv_bytes = ev_sub.to_csv(index=False).encode("utf-8")

            get_calls = [
                ("/api/kpis", {"domain": domain_id}),
                ("/api/variants", {"domain": domain_id}),
                ("/api/deviations", {"domain": domain_id}),
                ("/api/bottlenecks", {"domain": domain_id}),
                ("/api/process-graph", {"domain": domain_id, "layer": "diff"}),
                ("/api/cases", {"domain": domain_id, "page": 1, "page_size": 200}),
                (f"/api/cases/{sample_cid}", {"domain": domain_id}),
                ("/api/recommendations", {"domain": domain_id}),
            ]
            for path, params in get_calls:
                r_off = c_off.get(path, params=params)
                r_on = c_on.get(path, params=params)
                assert r_off.status_code == 200, f"{path} failed: {r_off.text}"
                assert r_off.content == r_on.content, f"Mismatch on GET {path} for {domain_id}"

            sim_payload = {
                "action": "scale",
                "target_type": "activity",
                "activity": known_act,
                "processing_speedup_pct": 50.0,
                "random_seed": 42,
            }
            sim_off = c_off.post("/api/simulate", params={"domain": domain_id}, json=sim_payload)
            sim_on = c_on.post("/api/simulate", params={"domain": domain_id}, json=sim_payload)
            assert sim_off.status_code == 200
            assert sim_off.content == sim_on.content

            unseen_off = c_off.post(
                "/api/unseen/run",
                data={"domain": domain_id},
                files={"file": ("heldout_25.csv", csv_bytes, "text/csv")},
            )
            unseen_on = c_on.post(
                "/api/unseen/run",
                data={"domain": domain_id},
                files={"file": ("heldout_25.csv", csv_bytes, "text/csv")},
            )
            assert unseen_off.status_code == 200
            # Synchronize only single counter differences if unseen calls interleaved differently
            body_off = unseen_off.json()
            body_on = unseen_on.json()
            assert body_off == body_on

            # Verify ML endpoints work when enabled and cover both loaded + unseen scopes cleanly
            ml_loaded = c_on.get("/api/ml/scores", params={"domain": domain_id, "scope": "loaded"})
            assert ml_loaded.status_code == 200
            ml_loaded_json = ml_loaded.json()
            assert ml_loaded_json["experimental"] is True
            assert len(ml_loaded_json["scores"]) == len(traces)

            ml_unseen = c_on.get("/api/ml/scores", params={"domain": domain_id, "scope": "unseen"})
            assert ml_unseen.status_code == 200
            ml_unseen_json = ml_unseen.json()
            assert len(ml_unseen_json["scores"]) == len(subset_cids)
            assert ml_unseen_json["frozen_threshold"] == ml_loaded_json["frozen_threshold"]

            ml_val = c_on.get("/api/ml/validation", params={"domain": domain_id})
            assert ml_val.status_code == 200
            assert ml_val.json()["experimental"] is True
