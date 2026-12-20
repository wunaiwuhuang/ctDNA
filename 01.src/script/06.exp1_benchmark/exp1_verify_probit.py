#!/usr/bin/env python3
# ============================================================================
# File     : exp1_verify_probit.py
# Stage    : 06.exp1_benchmark (stage-local non-shared verification helper)
# Purpose  : Independently recompute probit_lod95 for every saved positive
#            grid count row and compare with exp1_lod95.csv /
#            exp1b_sensitivity.csv values and probit seeds in notes.
# Inputs   : Evaluation config, exp1_counts.json, exp1a/exp1b CSVs.
# Outputs  : Check result dict {passed, summary, metrics} for 02 verifier.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_verify_probit import check_counts_and_probit_recompute
# Notes    : Uses 05 lib.evaluation.probit_lod95 with explicit seeds and
#            bootstrap_iters from config; 500 bootstrap iterations per row.
# ============================================================================

from __future__ import annotations

import os
import time

from lib.evaluation import probit_lod95
from lib.simulator_common import SimulatorError, load_json_strict
from exp1_verify_parse import (
    column_dicts,
    parse_exp1a_row,
    parse_exp1b_row,
    parse_notes,
    read_csv_table,
)

TOL = 1e-9


def _close(a, b, tol=TOL):
    """Compare optional floats with absolute/relative tolerance."""
    if a is None or b is None:
        return a is None and b is None, None
    diff = abs(float(a) - float(b))
    scale = max(1.0, abs(float(a)), abs(float(b)))
    return diff <= tol * scale, diff


def _compare_fields(recomputed, parsed, fields):
    """Compare selected probit fields; return (mismatch list, max diff map)."""
    mismatches = []
    diffs = {}
    for field in fields:
        left = recomputed.get(field)
        right = parsed.get(field)
        if field == "probit_converged":
            ok = bool(left) == bool(right)
            diff = 0.0 if ok else None
        elif field == "lod95_status":
            ok = left == right
            diff = 0.0 if ok else None
        else:
            ok, diff = _close(left, right)
        if not ok:
            mismatches.append(
                "{}: recomputed={!r} csv={!r}".format(field, left, right)
            )
        if diff is not None:
            diffs[field] = max(diffs.get(field, 0.0), float(diff))
    return mismatches, diffs


def _load_counts_payload(stage06_abs):
    """Load exp1_counts.json strictly."""
    path = os.path.join(stage06_abs, "exp1_counts.json")
    try:
        return load_json_strict(path, "exp1_counts.json")
    except SimulatorError as exc:
        raise ValueError(str(exc)) from exc


def _load_parsed_csv_tables(config, stage06_abs):
    """Load and parse exp1a/exp1b CSVs for recomputation comparisons."""
    header_a, rows_a = read_csv_table(
        os.path.join(stage06_abs, "exp1_lod95.csv"), "exp1_lod95.csv"
    )
    parsed_a = [
        parse_exp1a_row(row, config, "exp1a row {}".format(i + 1))
        for i, row in enumerate(column_dicts(header_a, rows_a))
    ]
    header_b, rows_b = read_csv_table(
        os.path.join(stage06_abs, "exp1b_sensitivity.csv"),
        "exp1b_sensitivity.csv"
    )
    parsed_b = [
        parse_exp1b_row(row, config, "exp1b row {}".format(i + 1))
        for i, row in enumerate(column_dicts(header_b, rows_b))
    ]
    return parsed_a, parsed_b


def _validate_counts_record(record, grid, n_eval, label):
    """Validate one counts record structure and integer bounds."""
    tf = [float(v) for v in record.get("tf_ppm", [])]
    if len(tf) != len(grid):
        raise ValueError(label + " tf_ppm length mismatch")
    for left, right in zip(tf, grid):
        if abs(left - float(right)) > 1e-9 * max(1.0, abs(float(right))):
            raise ValueError(label + " tf_ppm grid mismatch")
    counts = record.get("detected_counts", [])
    totals = record.get("n_per_grid", [])
    if len(counts) != len(grid) or len(totals) != len(grid):
        raise ValueError(label + " counts length mismatch")
    for count, total in zip(counts, totals):
        if int(total) != int(n_eval):
            raise ValueError(label + " n_per_grid mismatch")
        if isinstance(count, bool) or not isinstance(count, int):
            raise ValueError(label + " detected count must be int")
        if count < 0 or count > int(total):
            raise ValueError(label + " detected count out of bounds")
    seed = record.get("probit_seed")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError(label + " invalid probit_seed")
    return [int(v) for v in counts], [int(v) for v in totals], int(seed)


def _recompute_exp1a_rows(records, map_a, grid, n_eval, iters, root,
                          mismatches, max_diffs):
    """Recompute and compare all Exp1A rows; validate full coverage."""
    fields = (
        "lod95_ppm", "lod95_ci_low_ppm", "lod95_ci_high_ppm",
        "equivalent_vaf_pct", "lod95_status", "probit_beta0",
        "probit_beta1", "probit_converged",
    )
    seen = set()
    for record in records:
        key = (record.get("regime"), record.get("model"))
        if key not in map_a:
            raise ValueError("exp1a counts key not in CSV: {}".format(key))
        seen.add(key)
        counts, totals, seed = _validate_counts_record(
            record, grid, n_eval, "exp1a {}".format(key)
        )
        parsed = map_a[key]
        if parse_notes(parsed["notes"]).get("probit_seed") != str(seed):
            mismatches.append("{} notes probit_seed mismatch".format(key))
        result = probit_lod95(
            tf_ppm=grid, detected_counts=counts, n_per_grid=totals,
            bootstrap_iters=iters, seed=seed, project_root=root,
        )
        row_mismatch, diffs = _compare_fields(result, parsed, fields)
        if row_mismatch:
            mismatches.append("exp1a {}: {}".format(key, row_mismatch[:4]))
        for field, value in diffs.items():
            max_diffs[field] = max(max_diffs.get(field, 0.0), value)
    if seen != set(map_a):
        raise ValueError("exp1a counts records do not cover CSV rows")
    return True


def _recompute_exp1b_rows(records, map_b, grid, n_eval, iters, root,
                          mismatches, max_diffs):
    """Recompute and compare all Exp1B rows; validate full coverage."""
    fields = (
        "lod95_ppm", "lod95_ci_low_ppm", "lod95_ci_high_ppm",
        "lod95_status",
    )
    seen = set()
    for record in records:
        key = (
            int(record.get("K")), float(record.get("input_ng")),
            record.get("umi_mode"), record.get("model")
        )
        if key not in map_b:
            raise ValueError("exp1b counts key not in CSV: {}".format(key))
        seen.add(key)
        counts, totals, seed = _validate_counts_record(
            record, grid, n_eval, "exp1b {}".format(key)
        )
        parsed = map_b[key]
        if parse_notes(parsed["notes"]).get("probit_seed") != str(seed):
            mismatches.append("{} notes probit_seed mismatch".format(key))
        result = probit_lod95(
            tf_ppm=grid, detected_counts=counts, n_per_grid=totals,
            bootstrap_iters=iters, seed=seed, project_root=root,
        )
        row_mismatch, diffs = _compare_fields(result, parsed, fields)
        if row_mismatch:
            mismatches.append("exp1b {}: {}".format(key, row_mismatch[:4]))
        for field, value in diffs.items():
            max_diffs[field] = max(max_diffs.get(field, 0.0), value)
    if seen != set(map_b):
        raise ValueError("exp1b counts records do not cover CSV rows")
    return True


def check_counts_and_probit_recompute(config, stage06_abs):
    """Recompute probit_lod95 for all 336 saved count rows and compare CSV."""
    t0 = time.perf_counter()
    params = config["params"]
    root = config["project_root"]
    counts = _load_counts_payload(stage06_abs)
    grid = [float(v) for v in params["lod_grid_primary_ppm"]]
    n_eval = int(params["n_eval_per_grid"])
    iters = int(params["bootstrap_iters"])
    if abs(float(counts.get("target_response", -1)) - 0.95) > 1e-12:
        raise ValueError("counts target_response mismatch")
    if int(counts.get("bootstrap_iters", -1)) != iters:
        raise ValueError("counts bootstrap_iters mismatch")
    if int(counts.get("n_eval_per_grid", -1)) != n_eval:
        raise ValueError("counts n_eval_per_grid mismatch")
    parsed_a, parsed_b = _load_parsed_csv_tables(config, stage06_abs)
    map_a = {(r["regime"], r["model"]): r for r in parsed_a}
    map_b = {
        (r["K"], r["input_ng"], r["umi_mode"], r["model"]): r for r in parsed_b
    }
    records_a = counts.get("exp1a", {}).get("rows", [])
    records_b = counts.get("exp1b", {}).get("rows", [])
    if len(records_a) != 16 or len(records_b) != 320:
        raise ValueError("counts row counts mismatch (expected 16/320)")
    mismatches = []
    max_diffs = {}
    _recompute_exp1a_rows(
        records_a, map_a, grid, n_eval, iters, root, mismatches, max_diffs
    )
    _recompute_exp1b_rows(
        records_b, map_b, grid, n_eval, iters, root, mismatches, max_diffs
    )
    elapsed = float(time.perf_counter() - t0)
    passed = not mismatches
    metrics = {
        "rows_checked": len(records_a) + len(records_b),
        "exp1a_rows": len(records_a),
        "exp1b_rows": len(records_b),
        "all_match": passed,
        "n_mismatches": len(mismatches),
        "mismatches": mismatches[:20],
        "max_abs_diffs": max_diffs,
        "bootstrap_iters": iters,
        "elapsed_seconds": elapsed,
    }
    summary = "probit recompute rows={} mismatches={} elapsed_s={:.2f}".format(
        metrics["rows_checked"], len(mismatches), elapsed
    )
    return {"passed": passed, "summary": summary, "metrics": metrics}
