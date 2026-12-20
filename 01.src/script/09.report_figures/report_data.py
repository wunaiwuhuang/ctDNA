#!/usr/bin/env python3
# ============================================================================
# File     : report_data.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Load and validate stable upstream tables/JSONs for stage 09 and
#            provide small deterministic lookup helpers used by figures, report
#            text, figure_table_map and independent verification.
# Inputs   : stable results under 05.results/{01,04,05,06,07,08} (read-only).
# Outputs  : in-memory data dictionary; no files written.
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : data = load_report_data(project_root, paths)
# Notes    : Row counts, verification all_passed flags and config md5 snapshot
#            are checked before any report/figure product is written.
# ============================================================================

from __future__ import annotations

from collections import Counter
from pathlib import Path

from report_common import (
    ReportError,
    config_snapshot,
    load_yaml,
    md5_file,
    read_csv,
    read_json,
    rel_posix,
    stage_result_dir,
)


UPSTREAM_REL = {
    "priors": "05.results/01.priors/priors.json",
    "model_metadata": "05.results/04.features_ml/model_metadata.json",
    "features_ml_validation": "05.results/04.features_ml/features_ml_validation.json",
    "features_ml_verification": "05.results/04.features_ml/features_ml_verification.json",
    "evaluation_validation": "05.results/05.evaluation/evaluation_validation.json",
    "evaluation_verification": "05.results/05.evaluation/evaluation_verification.json",
    "exp1_lod95": "05.results/06.exp1_benchmark/exp1_lod95.csv",
    "exp1b_sensitivity": "05.results/06.exp1_benchmark/exp1b_sensitivity.csv",
    "exp1_calibration_fpr": "05.results/06.exp1_benchmark/exp1_calibration_fpr.csv",
    "exp1_metadata": "05.results/06.exp1_benchmark/exp1_metadata.json",
    "exp1_verification": "05.results/06.exp1_benchmark/exp1_verification.json",
    "exp2_chip_benefit": "05.results/07.exp2_chip_filter/exp2_chip_benefit.csv",
    "exp2_calibration_fpr": "05.results/07.exp2_chip_filter/exp2_calibration_fpr.csv",
    "exp2_lod_counts": "05.results/07.exp2_chip_filter/exp2_lod_counts.json",
    "exp2_metadata": "05.results/07.exp2_chip_filter/exp2_metadata.json",
    "exp2_verification": "05.results/07.exp2_chip_filter/exp2_verification.json",
    "exp3_fn_attribution": "05.results/08.exp3_fn_attribution/exp3_fn_attribution.csv",
    "exp3_tf_star": "05.results/08.exp3_fn_attribution/exp3_tf_star.csv",
    "exp3_input_sensitivity": "05.results/08.exp3_fn_attribution/exp3_input_sensitivity.csv",
    "exp3_theory_validation": "05.results/08.exp3_fn_attribution/exp3_theory_validation.csv",
    "exp3_calibration_fpr": "05.results/08.exp3_fn_attribution/exp3_calibration_fpr.csv",
    "exp3_metadata": "05.results/08.exp3_fn_attribution/exp3_metadata.json",
    "exp3_verification": "05.results/08.exp3_fn_attribution/exp3_verification.json",
}
CSV_KEYS = (
    "exp1_lod95", "exp1b_sensitivity", "exp1_calibration_fpr",
    "exp2_chip_benefit", "exp2_calibration_fpr", "exp3_fn_attribution",
    "exp3_tf_star", "exp3_input_sensitivity", "exp3_theory_validation",
    "exp3_calibration_fpr",
)
EXPECTED_ROWS = {
    "exp1_lod95": 16,
    "exp1b_sensitivity": 320,
    "exp1_calibration_fpr": 336,
    "exp2_chip_benefit": 40,
    "exp2_calibration_fpr": 5,
    "exp3_fn_attribution": 450,
    "exp3_tf_star": 50,
    "exp3_input_sensitivity": 40,
    "exp3_theory_validation": 10,
    "exp3_calibration_fpr": 90,
}
FPR_BAND = (0.0075, 0.0125)
MODEL_ORDER = ("M1a", "M1b", "M2", "M3a", "M3b", "M3c", "M4a", "M4b")
STRATEGY_ORDER = (
    "S0_none", "S1a_myeloid_blacklist", "S1b_aggressive_blacklist",
    "S2_wbc_300x", "S3_wbc_3000x",
)
GENE_GROUP_ORDER = ("myeloid_chip", "chip_driver_overlap", "lung_specific", "all")


def load_report_data(root: Path, paths: dict) -> dict:
    """Load all stable inputs and validate row counts and config snapshot."""
    snapshot = config_snapshot(root, paths)
    resolved = {}
    for key, rel in UPSTREAM_REL.items():
        path = root / rel
        if not path.is_file():
            raise ReportError("missing upstream input: {}".format(rel))
        resolved[key] = path
    table = {}
    for key in CSV_KEYS:
        rows = read_csv(resolved[key])
        if len(rows) != EXPECTED_ROWS[key]:
            raise ReportError(
                "unexpected row count for {}: {} != {}".format(
                    key, len(rows), EXPECTED_ROWS[key]
                )
            )
        table[key] = rows
    docs = {}
    for key, path in resolved.items():
        if key not in CSV_KEYS:
            docs[key] = read_json(path)
    for check_key in ("exp1_verification", "exp2_verification", "exp3_verification",
                      "features_ml_validation", "evaluation_validation"):
        if docs[check_key].get("all_passed") is not True:
            raise ReportError("upstream verification not passed: {}".format(check_key))
    md5s = {key: md5_file(path) for key, path in resolved.items()}
    pipeline = load_yaml(root / paths["config"]["pipeline"])
    return {
        "root": root,
        "paths": paths,
        "snapshot": snapshot,
        "pipeline": pipeline,
        "resolved": resolved,
        "rel": dict(UPSTREAM_REL),
        "table": table,
        "docs": docs,
        "md5": md5s,
        "run_ids": upstream_run_ids(),
    }


def upstream_run_ids() -> dict:
    """Return documented producer run ids for upstream stage artifacts."""
    return {
        "priors": "20261217_140235-01.extract_priors",
        "features": "20261217_180925-01.train_and_validate_features_ml",
        "evaluation": "20261217_183949-01.validate_evaluation",
        "exp1": "20261217_195134-01.run_exp1",
        "exp2": "20261217_192205-01.run_exp2",
        "exp3": "20261217_192523-01.run_exp3",
    }


def find_row(rows: list, **kv) -> dict:
    """Return the unique CSV row matching stringified key/value pairs."""
    want = {key: str(value) for key, value in kv.items()}
    hits = [row for row in rows if all(str(row.get(k)) == v for k, v in want.items())]
    if len(hits) != 1:
        raise ReportError("expected one row for {}, found {}".format(want, len(hits)))
    return hits[0]


def exp1a_row(data: dict, regime: str, model: str) -> dict:
    """Return one Exp1A CSV row by regime and model."""
    return find_row(data["table"]["exp1_lod95"], regime=regime, model=model)


def exp1b_summary(data: dict) -> dict:
    """Summarize Exp1B statuses overall, by K and by UMI."""
    rows = data["table"]["exp1b_sensitivity"]
    status = Counter(row["lod95_status"] for row in rows)
    by_k = {}
    for k_val in ("1", "5", "16", "32", "64"):
        sub = [row for row in rows if row["K"] == k_val]
        ok = sum(1 for row in sub if row["lod95_status"] == "ok")
        by_k[k_val] = {"ok": ok, "total": len(sub)}
    by_umi = {}
    for umi in ("sscs", "duplex"):
        sub = [row for row in rows if row["umi_mode"] == umi]
        ok = sum(1 for row in sub if row["lod95_status"] == "ok")
        by_umi[umi] = {"ok": ok, "total": len(sub)}
    return {
        "rows": len(rows),
        "ok": int(status.get("ok", 0)),
        "boundary_gt_max": int(status.get("boundary_gt_max", 0)),
        "by_k": by_k,
        "by_umi": by_umi,
    }


def exp2_all_rows(data: dict) -> list:
    """Return Exp2 all-gene-group rows sorted by strategy and TF."""
    rows = [row for row in data["table"]["exp2_chip_benefit"]
            if row["gene_group"] == "all"]
    order = {name: idx for idx, name in enumerate(STRATEGY_ORDER)}
    return sorted(rows, key=lambda r: (order[r["strategy"]], float(r["tf"])))


def exp2_lod_rows(data: dict) -> list:
    """Return unique strategy x gene_group LoD rows (TF=0.002 copy)."""
    return [row for row in data["table"]["exp2_chip_benefit"]
            if float(row["tf"]) == 0.002]


def exp3_m3a_window(data: dict) -> dict:
    """Return M3a TF=100 ppm, K=16 rows keyed by UMI mode."""
    rows = data["table"]["exp3_fn_attribution"]
    out = {}
    for umi in ("sscs", "duplex"):
        hits = [row for row in rows
                if row["model"] == "M3a" and row["K"] == "16"
                and float(row["tf_ppm"]) == 100.0 and row["umi_mode"] == umi]
        if len(hits) != 1:
            raise ReportError("M3a main window row not unique for {}".format(umi))
        out[umi] = hits[0]
    return out


def exp3_tfstar_m3a(data: dict) -> dict:
    """Return M3a TF* rows keyed by (K, umi_mode)."""
    out = {}
    for row in data["table"]["exp3_tf_star"]:
        if row["model"] == "M3a":
            out[(int(row["K"]), row["umi_mode"])] = row
    if len(out) != 10:
        raise ReportError("expected 10 M3a TF* rows, found {}".format(len(out)))
    return out


def exp3_cal_summary(data: dict) -> dict:
    """Summarize Exp3 test FPR band status and breakdown by model/UMI."""
    rows = data["table"]["exp3_calibration_fpr"]
    in_band = out_low = out_high = 0
    by_model = {}
    for row in rows:
        fpr = float(row["test_fpr"])
        status = "in_band"
        if fpr < FPR_BAND[0]:
            out_low += 1
            status = "low"
        elif fpr > FPR_BAND[1]:
            out_high += 1
            status = "high"
        else:
            in_band += 1
        bucket = by_model.setdefault(row["model"], {"in_band": 0, "low": 0, "high": 0})
        bucket[status] += 1
    high_rows = [row for row in rows if float(row["test_fpr"]) > FPR_BAND[1]]
    return {
        "total": len(rows), "in_band": in_band, "out_of_band": out_low + out_high,
        "out_low": out_low, "out_high": out_high, "by_model": by_model,
        "high_rows": high_rows,
        "max_test_fpr": max(float(row["test_fpr"]) for row in rows),
    }


def source_artifact_rows(data: dict) -> list:
    """Return upstream key table/meta rows for figure_table_map."""
    keys = (
        "priors", "model_metadata", "exp1_lod95", "exp1b_sensitivity",
        "exp1_calibration_fpr", "exp2_chip_benefit", "exp2_calibration_fpr",
        "exp3_fn_attribution", "exp3_tf_star", "exp3_input_sensitivity",
        "exp3_theory_validation", "exp3_calibration_fpr",
    )
    run_map = {
        "priors": data["run_ids"]["priors"],
        "model_metadata": data["run_ids"]["features"],
        "exp1_lod95": data["run_ids"]["exp1"],
        "exp1b_sensitivity": data["run_ids"]["exp1"],
        "exp1_calibration_fpr": data["run_ids"]["exp1"],
        "exp2_chip_benefit": data["run_ids"]["exp2"],
        "exp2_calibration_fpr": data["run_ids"]["exp2"],
        "exp3_fn_attribution": data["run_ids"]["exp3"],
        "exp3_tf_star": data["run_ids"]["exp3"],
        "exp3_input_sensitivity": data["run_ids"]["exp3"],
        "exp3_theory_validation": data["run_ids"]["exp3"],
        "exp3_calibration_fpr": data["run_ids"]["exp3"],
    }
    rows = []
    for key in keys:
        rel = UPSTREAM_REL[key]
        path = data["root"] / rel
        kind = "upstream_json" if rel.endswith(".json") else "upstream_table"
        rows.append({
            "artifact": Path(rel).name,
            "path": rel,
            "kind": kind,
            "artifact_md5": data["md5"][key],
            "artifact_bytes": str(path.stat().st_size),
            "source_artifacts": rel,
            "source_md5s": data["md5"][key],
            "generated_date": "2026-12-17",
            "source_run_ids": run_map[key],
            "notes": "stable upstream input (read-only); md5 verified by stage 09",
        })
    return rows
