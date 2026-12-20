#!/usr/bin/env python3
# ============================================================================
# File     : report_map.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Build the machine-checkable figure/table -> source artifact map
#            with artifact md5/bytes, source paths/md5s, generation date and
#            upstream run ids.
# Inputs   : data dict and generated files under 05.results/09.report_figures.
# Outputs  : 05.results/09.report_figures/figure_table_map.csv
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : rows = build_map_rows(data, out_dir); write_map(data, out_dir)
# Notes    : Source md5s and artifact md5s are computed from disk at write
#            time; verification re-checks every row independently.
# ============================================================================

from __future__ import annotations

from pathlib import Path

from report_common import REPORT_DATE, md5_file, write_csv
from report_data import source_artifact_rows

MAP_FIELDS = [
    "artifact", "path", "kind", "artifact_md5", "artifact_bytes",
    "source_artifacts", "source_md5s", "generated_date", "source_run_ids", "notes",
]
FIGURE_SPECS = [
    ("exp1_lod95", ["exp1_lod95", "exp1_calibration_fpr"],
     ["exp1"], "Exp1A clean vs complex LoD95, CI, boundary and test-FPR band status"),
    ("exp1b_sensitivity", ["exp1b_sensitivity", "exp1_calibration_fpr"],
     ["exp1"], "Exp1B full 320-row sensitivity grid summary (158 ok / 162 boundary_gt_max)"),
    ("exp2_chip_benefit", ["exp2_chip_benefit", "exp2_calibration_fpr"],
     ["exp2"], "Exp2 five CHIP filtering strategies (all rows + calibration/FPR)"),
    ("exp3_fn_phase", ["exp3_fn_attribution", "exp3_tf_star"],
     ["exp3"], "Exp3 M3a dual-source FN share phase diagram with TF* marks"),
    ("exp3_tf_star", ["exp3_tf_star"],
     ["exp3"], "Exp3 50-group TF* values and status matrices"),
    ("feature_importance", ["model_metadata"],
     ["features"], "B8 feature importance (M4b gain/weight) and M4a coefficients"),
    ("calibration_fpr", ["exp1_calibration_fpr", "exp2_calibration_fpr", "exp3_calibration_fpr"],
     ["exp1", "exp2", "exp3"], "Independent calibration/test FPR summary with out-of-band points"),
]
REPORT_SOURCE_KEYS = [
    "priors", "model_metadata", "exp1_lod95", "exp1b_sensitivity",
    "exp1_calibration_fpr", "exp2_chip_benefit", "exp2_calibration_fpr",
    "exp3_fn_attribution", "exp3_tf_star", "exp3_input_sensitivity",
    "exp3_theory_validation", "exp3_calibration_fpr",
]


def _join_run_ids(data: dict, run_keys: list) -> str:
    """Map short run keys to concrete producer run ids joined by semicolons."""
    return ";".join(data["run_ids"][key] for key in run_keys)


def _figure_rows(data: dict, out_dir: Path) -> list:
    """Build map rows for all PNG/PDF figure artifacts."""
    rows = []
    for base, source_keys, run_keys, note in FIGURE_SPECS:
        sources = [data["rel"][key] for key in source_keys]
        source_md5s = [data["md5"][key] for key in source_keys]
        for ext, kind in (("png", "figure_png"), ("pdf", "figure_pdf")):
            path = out_dir / "{}.{}".format(base, ext)
            if not path.is_file():
                raise FileNotFoundError(str(path))
            rows.append({
                "artifact": path.name,
                "path": "05.results/09.report_figures/" + path.name,
                "kind": kind,
                "artifact_md5": md5_file(path),
                "artifact_bytes": str(path.stat().st_size),
                "source_artifacts": ";".join(sources),
                "source_md5s": ";".join(source_md5s),
                "generated_date": REPORT_DATE,
                "source_run_ids": _join_run_ids(data, run_keys),
                "notes": note,
            })
    return rows


def _report_row(data: dict, out_dir: Path) -> dict:
    """Build the report_draft_zh.md mapping row."""
    path = out_dir / "report_draft_zh.md"
    if not path.is_file():
        raise FileNotFoundError(str(path))
    sources = [data["rel"][key] for key in REPORT_SOURCE_KEYS]
    source_md5s = [data["md5"][key] for key in REPORT_SOURCE_KEYS]
    run_ids = ";".join(data["run_ids"][key] for key in
                       ("priors", "features", "exp1", "exp2", "exp3"))
    return {
        "artifact": path.name,
        "path": "05.results/09.report_figures/report_draft_zh.md",
        "kind": "report_draft_zh",
        "artifact_md5": md5_file(path),
        "artifact_bytes": str(path.stat().st_size),
        "source_artifacts": ";".join(sources),
        "source_md5s": ";".join(source_md5s),
        "generated_date": REPORT_DATE,
        "source_run_ids": run_ids,
        "notes": "Chinese methodology report draft (generated from stable tables; pending G7 human acceptance)",
    }


def build_map_rows(data: dict, out_dir: Path) -> list:
    """Return all map rows: figures, report, and upstream key tables/metadata."""
    rows = list(source_artifact_rows(data))
    rows += _figure_rows(data, out_dir)
    rows.append(_report_row(data, out_dir))
    return rows


def write_figure_table_map(data: dict, out_dir: Path) -> Path:
    """Write figure_table_map.csv and return its path."""
    path = out_dir / "figure_table_map.csv"
    write_csv(path, MAP_FIELDS, build_map_rows(data, out_dir))
    return path
