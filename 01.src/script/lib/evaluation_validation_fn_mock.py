#!/usr/bin/env python3
# ============================================================================
# File     : evaluation_validation_fn_mock.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : 05.evaluation mock-count unit validation of FN dual-source
#            attribution: exact fn_phys/fn_algo/tp_true/lucky_fp, rate/identity
#            checks, mask selection, n_pos=0 and all-FN-zero boundaries,
#            n_molecule_present=0, theory mismatch errors and check helper.
# Inputs   : Synthetic obs/truth/predictions constructed in memory.
# Outputs  : Check record with expected vs actual counts and boolean checks.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.evaluation_validation_fn_mock import check_fn_mock_attribution
# Notes    : Mock geometry: 12 samples (10 positive tf=100ppm, 2 negative);
#            K=3 with keep=[True,True,False] for positives; f_tumor chosen so
#            theoretical kept zero probability = 0.3 exactly (mean empirical 0.3).
# ============================================================================

from __future__ import annotations

import copy
import math

import numpy as np

from lib.evaluation import (
    EvaluationError,
    attribute_false_negatives,
    check_theoretical_zero,
)

N_SAMPLES = 12
K_LOCI = 3
N_POSITIVE = 10
F_CONST = -math.log(0.3) / 200.0


def _build_mock_case():
    """Build deterministic mock obs/truth/predictions with known 2x2 counts."""
    depth = np.full((N_SAMPLES, K_LOCI), 100, dtype=np.int64)
    keep = np.zeros((N_SAMPLES, K_LOCI), dtype=bool)
    keep[:N_POSITIVE] = np.array([True, True, False])
    keep[N_POSITIVE:] = True
    f_tumor = np.zeros((N_SAMPLES, K_LOCI), dtype=np.float64)
    f_tumor[:N_POSITIVE] = F_CONST
    tf = np.zeros(N_SAMPLES, dtype=np.float64)
    tf[:N_POSITIVE] = 100e-6
    physical_zero = np.zeros(N_SAMPLES, dtype=bool)
    physical_zero[:3] = True
    predictions = np.zeros(N_SAMPLES, dtype=np.int64)
    predictions[[0, 3, 4, 5, 6, 7]] = 1
    kept = np.exp(-np.sum(depth * f_tumor * keep, axis=1))
    pre = np.exp(-np.sum(depth * f_tumor, axis=1))
    obs = {
        "D": depth,
        "n": np.zeros_like(depth),
        "e_hat": np.full((N_SAMPLES, K_LOCI), 1e-4),
        "c": np.full((N_SAMPLES, K_LOCI), 0.5),
        "keep": keep,
    }
    truth = {
        "tf": tf,
        "physical_zero": physical_zero,
        "f_tumor": f_tumor,
        "theoretical_zero_prob": kept,
        "theoretical_zero_prob_pre_filter": pre,
    }
    return obs, truth, predictions


def _rejects_evaluation_error(function):
    """Return True iff function raises EvaluationError."""
    try:
        function()
    except EvaluationError:
        return True
    except Exception:
        return False
    return False


def _primary_checks(obs, truth, predictions):
    """Check primary mock attribution counts, rates, shares and theory."""
    out = attribute_false_negatives(obs, truth, predictions)
    expected = {
        "n_pos": 10, "n_physical_zero": 3, "n_molecule_present": 7,
        "fn_phys": 2, "fn_algo": 2, "tp_true": 5, "lucky_fp": 1,
        "fn_total": 4,
    }
    counts_ok = all(out[key] == value for key, value in expected.items())
    rates = {
        "fnr_total": 0.4,
        "fnr_phys": 0.2,
        "fnr_algo": 0.2,
        "sens_cond": 5.0 / 7.0,
        "share_phys": 0.5,
        "share_algo": 0.5,
    }
    rates_ok = all(
        out[key] is not None and abs(out[key] - value) <= 1e-12
        for key, value in rates.items()
    )
    identity_error = abs(out["fnr_total"] - (out["fnr_phys"] + out["fnr_algo"]))
    theory_ok = bool(
        out["theory_within_tolerance"] is True
        and out["abs_theory_minus_empirical"] <= 1e-12
        and abs(out["theoretical_zero_prob"] - 0.3) <= 1e-12
        and abs(out["theoretical_zero_prob_pre_filter"] - 0.3 ** 1.5) <= 1e-12
        and out["max_truth_vs_recomputed_diff"] <= 1e-9
    )
    checks = {
        "primary_counts_exact": bool(counts_ok),
        "primary_rates_and_shares_exact": bool(rates_ok),
        "primary_identities_ok": bool(
            out["identities_ok"] is True
            and identity_error <= 1e-12
            and all(
                value is True
                for key, value in out["identity_checks"].items()
                if key.endswith(("_plus_algo", "_n_pos", "_split"))
            )
        ),
        "primary_truth_theory_consistency": theory_ok,
        "primary_share_defined": bool(out["share_defined"] is True),
        "primary_note_ok": bool(out["note"] == "ok"),
    }
    theo = check_theoretical_zero(obs, truth)
    checks["check_theoretical_zero_passes"] = bool(
        theo["passed"] is True
        and theo["n_pos"] == 10
        and theo["n_physical_zero"] == 3
        and theo["absolute_diff"] <= 1e-12
        and abs(theo["theoretical_pre_mean"] - 0.3 ** 1.5) <= 1e-12
        and theo["max_truth_vs_recomputed_diff"] <= 1e-9
    )
    metrics = {
        "attribution": out,
        "check_theoretical_zero": {
            key: theo[key] for key in (
                "empirical_mean", "theoretical_kept_mean",
                "theoretical_pre_mean", "absolute_diff", "passed",
                "n_pos", "n_physical_zero",
                "max_truth_vs_recomputed_diff", "tolerance",
                "theoretical_pre_minus_kept",
            )
        },
        "expected": {**expected, **rates},
        "fnr_identity_abs_error": identity_error,
    }
    return checks, metrics


def _mask_and_boundary_checks(obs, truth, predictions):
    """Check mask selection, n_pos=0, all-FN-zero and n_molecule_present=0."""
    checks = {}
    mask = np.zeros(N_SAMPLES, dtype=bool)
    mask[[0, 1, 3, 8]] = True
    masked = attribute_false_negatives(obs, truth, predictions, sample_mask=mask)
    checks["mask_selection_counts"] = bool(
        masked["n_pos"] == 4 and masked["fn_phys"] == 1
        and masked["fn_algo"] == 1 and masked["tp_true"] == 1
        and masked["lucky_fp"] == 1 and masked["fn_total"] == 2
        and abs(masked["sens_cond"] - 0.5) <= 1e-12
        and abs(masked["share_phys"] - 0.5) <= 1e-12
    )
    negative_mask = np.zeros(N_SAMPLES, dtype=bool)
    negative_mask[10] = True
    checks["mask_selecting_tf_zero_rejected"] = _rejects_evaluation_error(
        lambda: attribute_false_negatives(
            obs, truth, predictions, sample_mask=negative_mask
        )
    )
    boundary_checks, boundary_metrics = _zero_boundary_checks(
        obs, truth, predictions
    )
    checks.update(boundary_checks)
    metrics = {
        "masked": {
            "n_pos": masked["n_pos"], "fn_phys": masked["fn_phys"],
            "fn_algo": masked["fn_algo"], "tp_true": masked["tp_true"],
            "lucky_fp": masked["lucky_fp"], "sens_cond": masked["sens_cond"],
        },
        **boundary_metrics,
    }
    return checks, metrics


def _zero_boundary_checks(obs, truth, predictions):
    """Check n_pos=0, all-FN-zero share and n_molecule_present=0 boundaries."""
    checks = {}
    empty_mask = np.zeros(N_SAMPLES, dtype=bool)
    zero_mask = attribute_false_negatives(
        obs, truth, predictions, sample_mask=empty_mask
    )
    all_negative_truth = copy.deepcopy(truth)
    all_negative_truth["tf"] = np.zeros(N_SAMPLES, dtype=np.float64)
    zero_default = attribute_false_negatives(
        obs, all_negative_truth, predictions
    )
    checks["n_pos_zero_boundary_safe"] = bool(
        zero_mask["n_pos"] == 0 and zero_mask["fnr_total"] is None
        and zero_mask["share_defined"] is False
        and zero_mask["identities_ok"] is True
        and "n_pos_zero" in zero_mask["note"]
        and zero_default["n_pos"] == 0 and zero_default["fn_total"] == 0
        and zero_default["fnr_total"] is None
    )
    all_positive_pred = np.ones(N_SAMPLES, dtype=np.int64)
    zero_fn = attribute_false_negatives(obs, truth, all_positive_pred)
    checks["all_fn_zero_share_undefined"] = bool(
        zero_fn["fn_total"] == 0 and zero_fn["fnr_total"] == 0.0
        and zero_fn["share_defined"] is False
        and zero_fn["share_phys"] is None and zero_fn["share_algo"] is None
        and zero_fn["tp_true"] == 7 and zero_fn["lucky_fp"] == 3
        and "no_false_negatives" in zero_fn["note"]
    )
    no_molecule_truth = copy.deepcopy(truth)
    no_molecule_truth["physical_zero"] = np.zeros(N_SAMPLES, dtype=bool)
    no_molecule_truth["physical_zero"][:N_POSITIVE] = True
    no_molecule = attribute_false_negatives(obs, no_molecule_truth, predictions)
    checks["n_molecule_present_zero_sens_cond_zero"] = bool(
        no_molecule["n_molecule_present"] == 0
        and no_molecule["sens_cond"] == 0.0
        and no_molecule["fn_algo"] == 0 and no_molecule["tp_true"] == 0
        and no_molecule["fn_phys"] == 4 and no_molecule["lucky_fp"] == 6
        and abs(no_molecule["share_phys"] - 1.0) <= 1e-12
        and "n_molecule_present_zero" in no_molecule["note"]
    )
    metrics = {
        "zero_mask": {
            "n_pos": zero_mask["n_pos"], "fnr_total": zero_mask["fnr_total"],
            "identities_ok": zero_mask["identities_ok"],
            "note": zero_mask["note"],
        },
        "zero_fn": {
            "fn_total": zero_fn["fn_total"], "fnr_total": zero_fn["fnr_total"],
            "share_defined": zero_fn["share_defined"],
            "share_phys": zero_fn["share_phys"], "note": zero_fn["note"],
        },
        "no_molecule": {
            "n_molecule_present": no_molecule["n_molecule_present"],
            "sens_cond": no_molecule["sens_cond"],
            "share_phys": no_molecule["share_phys"],
            "note": no_molecule["note"],
        },
    }
    return checks, metrics


def _theory_mismatch_and_invalid_checks(obs, truth, predictions):
    """Check theory mismatch strictness, absent theory fields and bad inputs."""
    checks = {}
    corrupt = copy.deepcopy(truth)
    corrupt["theoretical_zero_prob"][0] += 1e-6
    checks["attribute_theory_mismatch_raises"] = _rejects_evaluation_error(
        lambda: attribute_false_negatives(obs, corrupt, predictions)
    )
    corrupt_check = check_theoretical_zero(obs, corrupt)
    checks["check_theoretical_mismatch_fails_soft"] = bool(
        corrupt_check["passed"] is False
        and corrupt_check["truth_theory_consistent"] is False
        and corrupt_check["max_truth_vs_recomputed_diff"] > 1e-9
    )
    no_theory = copy.deepcopy(truth)
    no_theory.pop("theoretical_zero_prob")
    no_theory.pop("theoretical_zero_prob_pre_filter")
    absent = attribute_false_negatives(obs, no_theory, predictions)
    checks["absent_truth_theory_fields_supported"] = bool(
        absent["identities_ok"] is True
        and absent["max_truth_vs_recomputed_diff"] is None
        and absent["theoretical_zero_prob"] is not None
    )
    checks["bad_predictions_shape_rejected"] = _rejects_evaluation_error(
        lambda: attribute_false_negatives(obs, truth, predictions[:-1])
    )
    bad_values = np.full(N_SAMPLES, 2, dtype=np.int64)
    checks["bad_predictions_values_rejected"] = _rejects_evaluation_error(
        lambda: attribute_false_negatives(obs, truth, bad_values)
    )
    checks["missing_truth_key_rejected"] = _rejects_evaluation_error(
        lambda: attribute_false_negatives(
            obs, {"tf": truth["tf"], "physical_zero": truth["physical_zero"]},
            predictions,
        )
    )
    checks["check_theoretical_n_pos_zero_fails_soft"] = bool(
        check_theoretical_zero(
            obs, truth, sample_mask=np.zeros(N_SAMPLES, dtype=bool)
        )["passed"] is False
    )
    return checks


def check_fn_mock_attribution():
    """Run all mock-count FN attribution and theoretical-zero unit checks."""
    obs, truth, predictions = _build_mock_case()
    primary_checks, primary_metrics = _primary_checks(obs, truth, predictions)
    mask_checks, mask_metrics = _mask_and_boundary_checks(
        obs, truth, predictions
    )
    theory_checks = _theory_mismatch_and_invalid_checks(
        obs, truth, predictions
    )
    checks = {**primary_checks, **mask_checks, **theory_checks}
    metrics = {
        "mock_geometry": {
            "n_samples": N_SAMPLES, "n_positive": N_POSITIVE,
            "K": K_LOCI, "f_tumor_constant": F_CONST,
            "kept_keep_pattern": [True, True, False],
        },
        "primary": primary_metrics,
        "boundaries": mask_metrics,
        "checks": checks,
    }
    return {
        "name": "fn_attribution_mock_and_identities",
        "passed": bool(all(checks.values())),
        "metrics": metrics,
    }
