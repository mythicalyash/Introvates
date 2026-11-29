"""Zero-I/O PyTorch CPU Denoising GRU Sequence Autoencoder for secondary anomaly detection.

Never alters conformance classifications, KPIs, bottlenecks, or benchmark outputs.
Trained strictly on public conformant sequences with out-of-fold calibration,
persisted via serialized frozen weights and baseline cutoff percentile, and
applied frozen to unseen traces.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
import time
from typing import Any

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F

from engine.conformance import CaseConformance
from engine.reconstruct import CaseTrace

PAD_TOKEN = "<PAD>"
BOS_TOKEN = "<BOS>"
EOS_TOKEN = "<EOS>"
UNK_TOKEN = "<UNK>"
PAD_ID = 0
BOS_ID = 1
EOS_ID = 2
UNK_ID = 3


@dataclass(frozen=True)
class SequenceAutoencoderConfig:
    """Hyperparameters tailored specifically for small public cohorts (N ~ 125 cases)."""

    emb_dim: int = 8
    hidden_dim: int = 8
    dropout: float = 0.20
    mask_prob: float = 0.15
    weight_decay: float = 1e-3
    lr: float = 0.025
    max_epochs: int = 60
    patience: int = 8
    batch_size: int = 16
    threshold_percentile: float = 0.90
    cv_folds: int = 5
    seed: int = 42
    artifact_version: str = "ae_gru_v1"

    def config_digest(self) -> str:
        raw = json.dumps(asdict(self), sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


class DenoisingSequenceAE(nn.Module):
    """Tiny 1-layer Denoising GRU Sequence Autoencoder (~1,277 parameters)."""

    def __init__(self, vocab_size: int, emb_dim: int, hidden_dim: int, dropout: float) -> None:
        super().__init__()
        self.emb = nn.Embedding(vocab_size, emb_dim, padding_idx=PAD_ID)
        self.drop = nn.Dropout(p=dropout)
        self.enc_gru = nn.GRU(emb_dim, hidden_dim, num_layers=1, batch_first=True)
        self.dec_gru = nn.GRU(emb_dim + hidden_dim, hidden_dim, num_layers=1, batch_first=True)
        self.head = nn.Linear(hidden_dim, vocab_size)

    def forward(self, enc_ids: torch.Tensor, dec_in_ids: torch.Tensor, enc_lengths: torch.Tensor) -> torch.Tensor:
        """Encode input token sequence into bottleneck z and reconstruct shifted target logits."""
        e_in = self.drop(self.emb(enc_ids))
        packed = nn.utils.rnn.pack_padded_sequence(
            e_in, enc_lengths.cpu(), batch_first=True, enforce_sorted=False
        )
        _, h_last = self.enc_gru(packed)  # [1, B, H]
        z = self.drop(h_last.squeeze(0))  # [B, H]

        e_dec = self.drop(self.emb(dec_in_ids))  # [B, T, E]
        z_rep = z.unsqueeze(1).expand(-1, e_dec.size(1), -1)  # [B, T, H]
        dec_inp = torch.cat([e_dec, z_rep], dim=-1)  # [B, T, E + H]
        dec_out, _ = self.dec_gru(dec_inp)
        return self.head(self.drop(dec_out))


@dataclass
class SequenceAutoencoderArtifact:
    """Frozen domain ML model artifact serializable cleanly to/from JSON."""

    domain_id: str
    artifact_version: str
    fitted_at_utc: str
    vocab: dict[str, int]
    max_seq_len: int
    config: SequenceAutoencoderConfig
    state_dict_lists: dict[str, Any]
    frozen_threshold: float
    oof_normal_scores: list[float]
    training_summary: dict[str, Any]
    validation_summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "domain_id": self.domain_id,
            "artifact_version": self.artifact_version,
            "fitted_at_utc": self.fitted_at_utc,
            "vocab": dict(self.vocab),
            "max_seq_len": self.max_seq_len,
            "config": asdict(self.config),
            "state_dict_lists": self.state_dict_lists,
            "frozen_threshold": float(self.frozen_threshold),
            "oof_normal_scores": list(self.oof_normal_scores),
            "training_summary": dict(self.training_summary),
            "validation_summary": dict(self.validation_summary),
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> SequenceAutoencoderArtifact:
        return cls(
            domain_id=str(payload["domain_id"]),
            artifact_version=str(payload["artifact_version"]),
            fitted_at_utc=str(payload["fitted_at_utc"]),
            vocab={str(k): int(v) for k, v in payload["vocab"].items()},
            max_seq_len=int(payload["max_seq_len"]),
            config=SequenceAutoencoderConfig(**payload["config"]),
            state_dict_lists=dict(payload["state_dict_lists"]),
            frozen_threshold=float(payload["frozen_threshold"]),
            oof_normal_scores=[float(x) for x in payload.get("oof_normal_scores", [])],
            training_summary=dict(payload.get("training_summary", {})),
            validation_summary=dict(payload.get("validation_summary", {})),
        )

    @classmethod
    def from_json(cls, raw_json: str) -> SequenceAutoencoderArtifact:
        return cls.from_dict(json.loads(raw_json))


def _build_vocab(traces: list[CaseTrace]) -> dict[str, int]:
    """Construct domain-agnostic token vocabulary deterministically from public traces."""
    acts = sorted({act for tr in traces for act in tr.ordered_path if act})
    vocab = {
        PAD_TOKEN: PAD_ID,
        BOS_TOKEN: BOS_ID,
        EOS_TOKEN: EOS_ID,
        UNK_TOKEN: UNK_ID,
    }
    for idx, act in enumerate(acts, start=4):
        vocab[act] = idx
    return vocab


def _encode_sequence(path: list[str], vocab: dict[str, int], max_seq_len: int) -> tuple[list[int], list[int], int]:
    """Encode activity path into (enc_ids, dec_in_ids/target_ids, length)."""
    max_body = max(1, max_seq_len - 2)
    body = [vocab.get(act, UNK_ID) for act in path[:max_body]]
    enc = [BOS_ID] + body + [EOS_ID]
    length = len(enc)
    padded_enc = enc + [PAD_ID] * (max_seq_len - length)
    dec_in = [BOS_ID] + body + [EOS_ID] + [PAD_ID] * max(0, max_seq_len - length)
    return padded_enc[:max_seq_len], dec_in[:max_seq_len], length


def _prepare_tensors(
    traces: list[CaseTrace], vocab: dict[str, int], max_seq_len: int
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    """Convert sorted CaseTraces to fixed padded CPU LongTensors."""
    enc_rows: list[list[int]] = []
    dec_in_rows: list[list[int]] = []
    tgt_rows: list[list[int]] = []
    lengths: list[int] = []

    for tr in traces:
        enc_seq, _, seq_len = _encode_sequence(tr.ordered_path, vocab, max_seq_len)
        dec_in = [BOS_ID] + enc_seq[1:-1]
        if len(dec_in) < max_seq_len - 1:
            dec_in = dec_in + [PAD_ID] * ((max_seq_len - 1) - len(dec_in))
        tgt = enc_seq[1:]
        enc_rows.append(enc_seq)
        dec_in_rows.append(dec_in[: max_seq_len - 1])
        tgt_rows.append(tgt[: max_seq_len - 1])
        lengths.append(seq_len)

    return (
        torch.tensor(enc_rows, dtype=torch.long),
        torch.tensor(dec_in_rows, dtype=torch.long),
        torch.tensor(tgt_rows, dtype=torch.long),
        torch.tensor(lengths, dtype=torch.long),
    )


def _apply_denoising_mask(
    enc_ids: torch.Tensor, lengths: torch.Tensor, mask_prob: float, generator: torch.Generator
) -> torch.Tensor:
    """Mask interior activity tokens randomly with UNK_ID during training only."""
    if mask_prob <= 0.0:
        return enc_ids
    masked = enc_ids.clone()
    probs = torch.rand(enc_ids.shape, generator=generator)
    for row_i in range(enc_ids.size(0)):
        seq_l = int(lengths[row_i].item())
        for col_j in range(1, max(1, seq_l - 1)):
            if probs[row_i, col_j].item() < mask_prob:
                masked[row_i, col_j] = UNK_ID
    return masked


def _init_adamw_state(params: list[torch.Tensor]) -> tuple[list[torch.Tensor], list[torch.Tensor]]:
    """Initialize first and second AdamW moment buffers cleanly on CPU without _dynamo hooks."""
    return [torch.zeros_like(p) for p in params], [torch.zeros_like(p) for p in params]


def _adamw_step(
    params: list[torch.Tensor],
    m_buf: list[torch.Tensor],
    v_buf: list[torch.Tensor],
    *,
    step_idx: int,
    lr: float,
    weight_decay: float,
    beta1: float = 0.9,
    beta2: float = 0.999,
    eps: float = 1e-8,
) -> None:
    """Apply one decoupled AdamW update using PyTorch CPU autograd gradients."""
    bc1 = 1.0 - beta1**step_idx
    bc2 = 1.0 - beta2**step_idx
    with torch.no_grad():
        for p, m, v in zip(params, m_buf, v_buf):
            if p.grad is None:
                continue
            g = p.grad
            if weight_decay > 0.0:
                p.mul_(1.0 - lr * weight_decay)
            m.mul_(beta1).add_(g, alpha=1.0 - beta1)
            v.mul_(beta2).addcmul_(g, g, value=1.0 - beta2)
            m_hat = m / bc1
            v_hat = v / bc2
            p.addcdiv_(m_hat, v_hat.sqrt().add_(eps), value=-lr)
            g.zero_()


def _train_single_model(
    train_traces: list[CaseTrace],
    val_traces: list[CaseTrace],
    vocab: dict[str, int],
    max_seq_len: int,
    config: SequenceAutoencoderConfig,
    seed_offset: int = 0,
) -> tuple[DenoisingSequenceAE, dict[str, Any]]:
    """Train one compact DenoisingSequenceAE deterministically on CPU."""
    torch.manual_seed(config.seed + seed_offset)
    gen = torch.Generator().manual_seed(config.seed + seed_offset)

    model = DenoisingSequenceAE(
        vocab_size=len(vocab),
        emb_dim=config.emb_dim,
        hidden_dim=config.hidden_dim,
        dropout=config.dropout,
    )
    params = [p for p in model.parameters() if p.requires_grad]
    m_buf, v_buf = _init_adamw_state(params)
    step_num = 0

    enc_tr, dec_tr, tgt_tr, len_tr = _prepare_tensors(train_traces, vocab, max_seq_len)
    has_val = len(val_traces) > 0
    if has_val:
        enc_va, dec_va, tgt_va, len_va = _prepare_tensors(val_traces, vocab, max_seq_len)

    best_loss = float("inf")
    best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
    stale_epochs = 0
    epochs_ran = 0
    n_tr = enc_tr.size(0)

    for epoch in range(1, config.max_epochs + 1):
        epochs_ran = epoch
        model.train()
        perm = torch.randperm(n_tr, generator=gen)
        for start in range(0, n_tr, config.batch_size):
            idx = perm[start : start + config.batch_size]
            b_enc = _apply_denoising_mask(enc_tr[idx], len_tr[idx], config.mask_prob, gen)
            b_dec = dec_tr[idx]
            b_tgt = tgt_tr[idx]
            b_len = len_tr[idx]

            logits = model(b_enc, b_dec, b_len)
            loss = F.cross_entropy(
                logits.reshape(-1, logits.size(-1)),
                b_tgt.reshape(-1),
                ignore_index=PAD_ID,
            )
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            step_num += 1
            _adamw_step(
                params,
                m_buf,
                v_buf,
                step_idx=step_num,
                lr=config.lr,
                weight_decay=config.weight_decay,
            )

        model.eval()
        with torch.no_grad():
            eval_enc, eval_dec, eval_tgt, eval_len = (
                (enc_va, dec_va, tgt_va, len_va) if has_val else (enc_tr, dec_tr, tgt_tr, len_tr)
            )
            v_logits = model(eval_enc, eval_dec, eval_len)
            v_loss = float(
                F.cross_entropy(
                    v_logits.reshape(-1, v_logits.size(-1)),
                    eval_tgt.reshape(-1),
                    ignore_index=PAD_ID,
                ).item()
            )
        if v_loss < best_loss - 1e-4:
            best_loss = v_loss
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
            stale_epochs = 0
        else:
            stale_epochs += 1
            if stale_epochs >= config.patience:
                break

    model.load_state_dict(best_state)
    model.eval()
    n_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    return model, {
        "epochs_ran": epochs_ran,
        "best_val_loss": round(best_loss, 6),
        "n_parameters": int(n_params),
    }


def _score_with_model(
    model: DenoisingSequenceAE,
    traces: list[CaseTrace],
    vocab: dict[str, int],
    max_seq_len: int,
    *,
    threshold: float,
    baseline_scores: list[float],
) -> list[dict[str, Any]]:
    """Evaluate per-case reconstruction cross-entropy and highest step-level residuals cleanly."""
    if not traces:
        return []
    inv_vocab = {idx: tok for tok, idx in vocab.items()}
    enc_t, dec_t, tgt_t, len_t = _prepare_tensors(traces, vocab, max_seq_len)

    model.eval()
    with torch.no_grad():
        logits = model(enc_t, dec_t, len_t)  # [N, T-1, V]
        token_losses = F.cross_entropy(
            logits.reshape(-1, logits.size(-1)),
            tgt_t.reshape(-1),
            ignore_index=PAD_ID,
            reduction="none",
        ).reshape(tgt_t.size(0), tgt_t.size(1))
        probs = F.softmax(logits, dim=-1)

    base_arr = np.asarray(baseline_scores, dtype=np.float64) if baseline_scores else np.asarray([0.0])
    results: list[dict[str, Any]] = []
    for i, tr in enumerate(traces):
        seq_len = int(len_t[i].item()) - 1  # target positions excluding initial BOS
        valid_len = max(1, min(seq_len, token_losses.size(1)))
        per_step = token_losses[i, :valid_len]
        mean_nll = float(per_step.mean().item())

        # Percentile rank against frozen public normal OOF distribution
        pct_rank = float((base_arr <= mean_nll).mean())
        flagged = mean_nll > threshold

        step_details: list[tuple[int, str, float, float]] = []
        for s_idx in range(valid_len):
            tgt_id = int(tgt_t[i, s_idx].item())
            step_lbl = (
                tr.ordered_path[s_idx]
                if s_idx < len(tr.ordered_path)
                else inv_vocab.get(tgt_id, EOS_TOKEN)
            )
            step_loss = float(per_step[s_idx].item())
            step_prob = float(probs[i, s_idx, tgt_id].item())
            step_details.append((s_idx + 1, step_lbl, step_loss, step_prob))

        step_details.sort(key=lambda r: (-r[2], r[0]))
        top_steps = [
            {
                "position": pos,
                "activity": lbl,
                "token_nll": round(loss_val, 4),
                "expected_prob": round(prob_val, 4),
            }
            for pos, lbl, loss_val, prob_val in step_details[:2]
            if loss_val > 0.25 or flagged
        ]

        results.append(
            {
                "case_id": tr.case_id,
                "recon_error": round(mean_nll, 6),
                "frozen_threshold": round(threshold, 6),
                "percentile_rank": round(pct_rank, 4),
                "ml_flagged": bool(flagged),
                "top_anomalous_steps": top_steps,
                "epistemic_type": "computed statistic",
                "experimental": True,
            }
        )
    return results


def compute_ml_agreement_report(
    conformances: list[CaseConformance],
    ml_scores: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare ML secondary flags against primary rule-based findings honestly."""
    conf_by_id = {c.case_id: c for c in conformances}
    score_by_id = {s["case_id"]: s for s in ml_scores}

    def _evaluate_against(mode: str) -> dict[str, Any]:
        both_cids: list[str] = []
        ml_only_cids: list[str] = []
        rules_only_cids: list[str] = []
        clean_cids: list[str] = []

        for cid in sorted(conf_by_id.keys()):
            c = conf_by_id[cid]
            s = score_by_id.get(cid)
            if s is None:
                continue
            if mode == "conformance_deviating":
                rule_flagged = c.conformance == "DEVIATING"
            else:
                rule_flagged = c.conformance == "DEVIATING" or len(c.findings) > 0
            ml_flagged = bool(s["ml_flagged"])

            if ml_flagged and rule_flagged:
                both_cids.append(cid)
            elif ml_flagged and not rule_flagged:
                ml_only_cids.append(cid)
            elif not ml_flagged and rule_flagged:
                rules_only_cids.append(cid)
            else:
                clean_cids.append(cid)

        tp = len(both_cids)
        fp = len(ml_only_cids)
        fn = len(rules_only_cids)
        tn = len(clean_cids)
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        jaccard = tp / (tp + fp + fn) if (tp + fp + fn) > 0 else 0.0

        # Finding-type recall breakdown for rules_only vs both diagnostic honesty
        by_finding: dict[str, dict[str, int]] = {}
        for cid in sorted(conf_by_id.keys()):
            c = conf_by_id[cid]
            s = score_by_id.get(cid)
            if s is None:
                continue
            ml_f = bool(s["ml_flagged"])
            for f in c.findings:
                bkt = by_finding.setdefault(f.finding_type, {"total_cases": 0, "ml_flagged_cases": 0})
                bkt["total_cases"] += 1
                if ml_f:
                    bkt["ml_flagged_cases"] += 1

        # Deduplicate distinct cases per finding type accurately
        by_finding_distinct: dict[str, dict[str, Any]] = {}
        ft_case_sets: dict[str, set[str]] = {}
        for cid, c in conf_by_id.items():
            for f in c.findings:
                ft_case_sets.setdefault(f.finding_type, set()).add(cid)
        for ft, cset in sorted(ft_case_sets.items()):
            ml_hits = sum(1 for cid in cset if score_by_id.get(cid, {}).get("ml_flagged", False))
            by_finding_distinct[ft] = {
                "cases": len(cset),
                "ml_flagged": ml_hits,
                "recall": round(ml_hits / len(cset), 4) if cset else 0.0,
            }

        return {
            "counts": {
                "both_flagged": tp,
                "ml_only": fp,
                "rules_only": fn,
                "both_clean": tn,
                "total": tp + fp + fn + tn,
            },
            "metrics": {
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "f1": round(f1, 4),
                "jaccard_overlap": round(jaccard, 4),
            },
            "ml_only_case_ids": ml_only_cids,
            "rules_only_case_ids": rules_only_cids,
            "both_flagged_case_ids": both_cids,
            "per_finding_detection": by_finding_distinct,
        }

    vs_all_findings = _evaluate_against("all_findings")
    vs_deviating = _evaluate_against("conformance_deviating")
    return {
        "vs_all_findings": vs_all_findings,
        "vs_conformance_deviating": vs_deviating,
        "epistemic_type": "computed statistic",
    }


def fit_sequence_autoencoder(
    traces: list[CaseTrace],
    conformances: list[CaseConformance],
    *,
    domain_id: str,
    fitted_at_utc: str,
    config: SequenceAutoencoderConfig | None = None,
) -> tuple[SequenceAutoencoderArtifact, list[dict[str, Any]]]:
    """Fit compact GRU sequence autoencoder strictly on public conformant sequences on CPU."""
    t0 = time.perf_counter()
    cfg = config or SequenceAutoencoderConfig()
    torch.manual_seed(cfg.seed)
    sorted_traces = sorted(traces, key=lambda t: t.case_id)
    conf_by_id = {c.case_id: c for c in conformances}

    vocab = _build_vocab(sorted_traces)
    max_seq_len = max((len(t.ordered_path) for t in sorted_traces), default=1) + 2

    normal_traces = [
        t
        for t in sorted_traces
        if t.status == "complete"
        and conf_by_id.get(t.case_id) is not None
        and conf_by_id[t.case_id].conformance in {"STANDARD", "AUTHORIZED_ALTERNATIVE"}
    ]
    if len(normal_traces) < 5:
        normal_traces = [t for t in sorted_traces if t.status == "complete"] or sorted_traces

    # Stratified/round-robin K-fold OOF scoring on normal cohort for uninflated threshold calibration
    k_folds = min(cfg.cv_folds, max(2, len(normal_traces)))
    oof_scores_by_cid: dict[str, float] = {}
    for fold_idx in range(k_folds):
        val_fold = [tr for idx, tr in enumerate(normal_traces) if idx % k_folds == fold_idx]
        tr_fold = [tr for idx, tr in enumerate(normal_traces) if idx % k_folds != fold_idx]
        if not tr_fold:
            tr_fold = val_fold
        fold_model, _ = _train_single_model(
            tr_fold, val_fold, vocab, max_seq_len, cfg, seed_offset=fold_idx + 1
        )
        fold_scored = _score_with_model(
            fold_model,
            val_fold,
            vocab,
            max_seq_len,
            threshold=0.0,
            baseline_scores=[0.0],
        )
        for s in fold_scored:
            oof_scores_by_cid[s["case_id"]] = float(s["recon_error"])

    oof_list = [oof_scores_by_cid[t.case_id] for t in normal_traces if t.case_id in oof_scores_by_cid]
    frozen_threshold = float(
        np.quantile(np.asarray(oof_list, dtype=np.float64), cfg.threshold_percentile, method="linear")
    )

    # Fit final frozen model on full normal cohort with deterministic 85/15 early-stop holdout
    final_val = [tr for idx, tr in enumerate(normal_traces) if idx % 7 == 0]
    final_tr = [tr for idx, tr in enumerate(normal_traces) if idx % 7 != 0]
    if not final_tr:
        final_tr = normal_traces
    final_model, final_stats = _train_single_model(
        final_tr, final_val, vocab, max_seq_len, cfg, seed_offset=0
    )

    state_lists = {
        k: v.detach().cpu().tolist() for k, v in final_model.state_dict().items()
    }
    train_seconds = round(time.perf_counter() - t0, 3)

    # Score full public cohort under frozen model + OOF-calibrated frozen threshold
    public_scores = _score_with_model(
        final_model,
        sorted_traces,
        vocab,
        max_seq_len,
        threshold=frozen_threshold,
        baseline_scores=oof_list,
    )
    agreement = compute_ml_agreement_report(conformances, public_scores)

    # Also evaluate strict OOF agreement cleanly by swapping normal cases' scores with OOF scores
    oof_hybrid_scores = []
    for s in public_scores:
        cid = s["case_id"]
        if cid in oof_scores_by_cid:
            oof_err = oof_scores_by_cid[cid]
            oof_hybrid_scores.append(
                {
                    **s,
                    "recon_error": round(oof_err, 6),
                    "ml_flagged": bool(oof_err > frozen_threshold),
                }
            )
        else:
            oof_hybrid_scores.append(s)
    oof_agreement = compute_ml_agreement_report(conformances, oof_hybrid_scores)

    artifact = SequenceAutoencoderArtifact(
        domain_id=domain_id,
        artifact_version=cfg.artifact_version,
        fitted_at_utc=fitted_at_utc,
        vocab=vocab,
        max_seq_len=max_seq_len,
        config=cfg,
        state_dict_lists=state_lists,
        frozen_threshold=frozen_threshold,
        oof_normal_scores=oof_list,
        training_summary={
            "n_total_public_cases": len(sorted_traces),
            "n_normal_train_cases": len(normal_traces),
            "vocab_size": len(vocab),
            "max_seq_len": max_seq_len,
            "train_seconds_cpu": train_seconds,
            "k_folds_oof": k_folds,
            "oof_normal_median": round(float(np.median(oof_list)), 6) if oof_list else 0.0,
            "oof_normal_p90": round(frozen_threshold, 6),
            **final_stats,
        },
        validation_summary={
            "full_cohort_vs_rules": agreement,
            "oof_calibrated_vs_rules": oof_agreement,
        },
    )
    return artifact, public_scores


def score_traces_with_frozen_ae(
    artifact: SequenceAutoencoderArtifact,
    traces: list[CaseTrace],
) -> list[dict[str, Any]]:
    """Apply frozen PyTorch autoencoder in eval/no_grad mode (never updates weights or cutoff)."""
    cfg = artifact.config
    model = DenoisingSequenceAE(
        vocab_size=len(artifact.vocab),
        emb_dim=cfg.emb_dim,
        hidden_dim=cfg.hidden_dim,
        dropout=cfg.dropout,
    )
    loaded_tensors = {
        k: torch.tensor(v, dtype=torch.float32)
        for k, v in artifact.state_dict_lists.items()
    }
    model.load_state_dict(loaded_tensors)
    sorted_traces = sorted(traces, key=lambda t: t.case_id)
    return _score_with_model(
        model,
        sorted_traces,
        artifact.vocab,
        artifact.max_seq_len,
        threshold=artifact.frozen_threshold,
        baseline_scores=artifact.oof_normal_scores,
    )
