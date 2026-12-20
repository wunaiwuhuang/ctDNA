#!/usr/bin/env python3
# ============================================================================
# File     : 01.run_exp3.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Production Exp3 run: clean tumor-informed TF/K/UMI grid dual-source
#            FN attribution for M3a + M1b/M3b/M3c/M4b, independent calibration/
#            test FPR records, TF* phase boundaries, independent 10k theoretical
#            zero validation and 10-50 ng input sensitivity; write CSV tables,
#            figures and metadata.
# Inputs   : $PROJECT_ROOT, $RUN, paths/pipeline/priors and stage03/04/05
#            artifacts (read-only) via lib config loaders.
# Outputs  : 05.results/08.exp3_fn_attribution/{exp3_fn_attribution,
#            exp3_tf_star,exp3_input_sensitivity,exp3_theory_validation,
#            exp3_calibration_fpr}.csv, exp3_fn_phase.{png,pdf},
#            exp3_tf_star.{png,pdf}, exp3_metadata.json and $RUN/artifacts.txt;
#            exits non-zero on validation failure.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_exp3" \
#            PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" bash \
#            01.src/script/lib/run_wrapper.sh 08.exp3_fn_attribution \
#            01.run_exp3.py
# Notes    : Deterministic pre-registered seeds; FPR test-band outcomes are
#            recorded verbatim without refitting/re-drawing seeds.
# ============================================================================

from __future__ import annotations

import os
import sys
import time

sys.dont_write_bytecode = True

from lib.callers import CallerError
from lib.evaluation import EvaluationError
from lib.ml import FeatureMLError
from lib.simulator import SimulatorError
from lib.simulator_common import (
    atomic_write_json,
    iso_utc_now,
    relative_posix,
    write_artifacts,
)

from exp3_config import require_exp3_context
from exp3_io import (
    CALIBRATION_COLUMNS,
    INPUT_COLUMNS,
    MAIN_COLUMNS,
    THEORY_COLUMNS,
    TF_STAR_COLUMNS,
    artifact_record,
    write_csv_atomic,
)
from exp3_plots import make_figures
from exp3_runner import run_experiment
from exp3_summaries import assemble_metadata, print_production_summary


def main():
    """Run Exp3 compute phases, write stable CSV/figures/metadata and artifacts."""
    t0 = time.perf_counter()
    ctx = require_exp3_context()
    context_s = time.perf_counter() - t0
    result = run_experiment(ctx)
    timings = dict(result["timings"])
    timings["context_load_s"] = float(context_s)
    write_start = time.perf_counter()
    out_dir = ctx["stage08_abs"]
    temp_dir = ctx["temp_abs"]
    generated_at = iso_utc_now()
    tables = [
        ("exp3_fn_attribution.csv", MAIN_COLUMNS, result["main_rows"]),
        ("exp3_tf_star.csv", TF_STAR_COLUMNS, result["tf_star_rows"]),
        ("exp3_input_sensitivity.csv", INPUT_COLUMNS, result["input_rows"]),
        ("exp3_theory_validation.csv", THEORY_COLUMNS, result["theory_rows"]),
        ("exp3_calibration_fpr.csv", CALIBRATION_COLUMNS, result["calibration_rows"]),
    ]
    for name, columns, rows in tables:
        write_csv_atomic(os.path.join(out_dir, name), columns, rows, temp_dir)
    plot_names = make_figures(
        out_dir, result["main_rows"], result["tf_star_rows"], ctx["spec"],
        ctx["config"], generated_at,
    )
    artifacts = []
    for name, _columns, rows in tables:
        artifacts.append(artifact_record(
            os.path.join(out_dir, name), ctx["project_root"], rows=len(rows)
        ))
    for name in plot_names:
        artifacts.append(artifact_record(
            os.path.join(out_dir, name), ctx["project_root"], rows=None
        ))
    timings["io_and_figures_s"] = float(time.perf_counter() - write_start)
    timings["total_s"] = float(time.perf_counter() - t0)
    metadata = assemble_metadata(
        ctx["config"], ctx["spec"], ctx["seeds"], result["calibration_rows"],
        result["main_rows"], result["tf_star_rows"], result["input_rows"],
        result["theory_rows"], timings, artifacts, ctx["run_id"], generated_at,
    )
    metadata_path = os.path.join(out_dir, "exp3_metadata.json")
    atomic_write_json(metadata_path, metadata, temp_dir)
    written = [os.path.join(out_dir, name) for name, _, _ in tables]
    written += [os.path.join(out_dir, name) for name in plot_names]
    written.append(metadata_path)
    write_artifacts(
        ctx["run_dir"], [relative_posix(path, ctx["project_root"]) for path in written]
    )
    print_production_summary(metadata, metadata_path, ctx["project_root"])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (EvaluationError, SimulatorError, CallerError, FeatureMLError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
