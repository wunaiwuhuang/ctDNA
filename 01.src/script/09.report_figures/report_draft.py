#!/usr/bin/env python3
# ============================================================================
# File     : report_draft.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Assemble and write the Chinese methodology report draft and the
#            report generation metadata snapshot.
# Inputs   : data dict from report_data.load_report_data.
# Outputs  : 05.results/09.report_figures/report_draft_zh.md and
#            report_generation_metadata.json.
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : write_report(data, out_dir); write_generation_metadata(...)
# Notes    : Report status is explicitly draft / pending G7 human acceptance.
# ============================================================================

from __future__ import annotations

import os
from pathlib import Path

from report_common import (
    REPORT_DATE,
    REPORT_STATUS,
    environment_versions,
    md5_file,
    write_json,
    write_text,
)
from report_text_discussion import build_discussion, build_limitations, build_repro
from report_text_front import build_abstract, build_front
from report_text_methods import build_methods
from report_text_results_exp12 import (
    build_results_exp1a,
    build_results_exp1b,
    build_results_exp2,
    build_results_validation,
)
from report_text_results_exp3 import (
    build_results_exp3,
    build_results_figures_features,
)


def build_report(data: dict) -> str:
    """Assemble the complete Chinese report markdown from stable tables."""
    sections = [
        build_front(data),
        build_abstract(data),
        build_methods(data),
        build_results_validation(data),
        build_results_exp1a(data),
        build_results_exp1b(data),
        build_results_exp2(data),
        build_results_exp3(data),
        build_results_figures_features(data),
        build_discussion(data),
        build_limitations(data),
        build_repro(data),
    ]
    return "\n".join(sections).rstrip() + "\n"


def write_report(data: dict, out_dir: Path) -> Path:
    """Write report_draft_zh.md and return its path."""
    path = out_dir / "report_draft_zh.md"
    write_text(path, build_report(data))
    return path


def write_generation_metadata(data: dict, out_dir: Path, artifact_names: list) -> Path:
    """Write report_generation_metadata.json with snapshot and artifact digests."""
    artifacts = {}
    for name in artifact_names:
        path = out_dir / name
        if path.is_file():
            artifacts[name] = {
                "md5": md5_file(path),
                "bytes": int(path.stat().st_size),
            }
    payload = {
        "schema_version": "1.0",
        "stage": "09.report_figures",
        "generated_date": REPORT_DATE,
        "report_status": REPORT_STATUS,
        "producer_script": "01.generate_report_figures.py",
        "producer_run_id": os.environ.get("RUN_ID", ""),
        "config": data["snapshot"],
        "environment": environment_versions(),
        "source_artifacts": {
            key: {"rel_path": data["rel"][key], "md5": data["md5"][key]}
            for key in sorted(data["rel"])
        },
        "artifacts": artifacts,
        "figure_labels": {
            "exp1_lod95": "Exp1A clean vs complex LoD95 with CI, boundary and test-FPR status",
            "exp1b_sensitivity": "Exp1B full 320-row sensitivity grid summary",
            "exp2_chip_benefit": "Exp2 five CHIP filtering strategies comparison",
            "exp3_fn_phase": "Exp3 M3a dual-source FN share phase diagram",
            "exp3_tf_star": "Exp3 50-group TF* values and status matrices",
            "feature_importance": "B8 feature importance (M4b) and M4a coefficients",
            "calibration_fpr": "Independent calibration/test FPR summary (Exp1A/Exp2/Exp3)",
        },
        "notes": [
            "All figures use English labels (DejaVu Sans) to avoid missing CJK glyphs; Chinese captions are in report/README.",
            "All values are read from stable tables under 05.results; no upstream artifact was modified.",
            "Report status is draft pending human final acceptance (G7); not a clinical diagnostic claim.",
        ],
    }
    path = out_dir / "report_generation_metadata.json"
    write_json(path, payload)
    return path
