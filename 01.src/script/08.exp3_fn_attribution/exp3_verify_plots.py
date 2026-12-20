#!/usr/bin/env python3
# File     : exp3_verify_plots.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Verify figure PNG/PDF magic, non-empty size, metadata artifact
#            md5/bytes agreement and presence of stable CSV/metadata files.
# Inputs   : Current config, metadata payload and stage08 directory.
# Outputs  : check record {name, passed, metrics} for 02.verify_exp3.py.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_verify_plots import check_plots_and_artifacts
# Notes    : Plots are not regenerated during verification; binary headers
#            and recorded digests are checked against disk.
# ============================================================================

from __future__ import annotations

import os

from lib.simulator_common import md5_file

from exp3_verify_common import record_check

PLOT_BASENAMES = (
    "exp3_fn_phase.png", "exp3_fn_phase.pdf",
    "exp3_tf_star.png", "exp3_tf_star.pdf",
)
STABLE_CSV_FILES = (
    "exp3_fn_attribution.csv", "exp3_tf_star.csv",
    "exp3_input_sensitivity.csv", "exp3_theory_validation.csv",
    "exp3_calibration_fpr.csv",
)

def check_plots_and_artifacts(config, metadata, stage08_abs):
    """Verify figure magic/non-empty/stability and CSV/metadata presence."""
    errors = []
    project_root = config["project_root"]
    artifacts = metadata.get("artifacts") if isinstance(metadata.get("artifacts"), list) else []
    artifact_map = {
        item.get("file"): item for item in artifacts if isinstance(item, dict)
    }
    for name in PLOT_BASENAMES:
        path = os.path.join(stage08_abs, name)
        if not os.path.isfile(path):
            errors.append("plot missing: {}".format(name))
            continue
        size = int(os.path.getsize(path))
        if size < 1000:
            errors.append("plot too small: {} bytes={}".format(name, size))
        with open(path, "rb") as handle:
            head = handle.read(8)
        if name.endswith(".png") and head != b"\x89PNG\r\n\x1a\n":
            errors.append("PNG magic invalid: {}".format(name))
        if name.endswith(".pdf") and not head.startswith(b"%PDF-"):
            errors.append("PDF magic invalid: {}".format(name))
        record = artifact_map.get(name)
        if not isinstance(record, dict):
            errors.append("plot absent from metadata artifacts: {}".format(name))
            continue
        if record.get("md5") != md5_file(path):
            errors.append("plot md5 mismatch: {}".format(name))
        if int(record.get("bytes", -1)) != size:
            errors.append("plot bytes mismatch: {}".format(name))
        rel = record.get("rel_path")
        if not isinstance(rel, str) or not os.path.isfile(os.path.join(project_root, rel)):
            errors.append("plot rel_path invalid: {}".format(name))
    for name in STABLE_CSV_FILES + ("exp3_metadata.json",):
        path = os.path.join(stage08_abs, name)
        if not os.path.isfile(path) or os.path.getsize(path) <= 0:
            errors.append("stable file missing/empty: {}".format(name))
    return record_check("plots_and_artifacts", not errors, {
        "plots_checked": list(PLOT_BASENAMES),
        "csv_files_checked": list(STABLE_CSV_FILES),
        "n_errors": len(errors), "errors": errors[:20],
    })
