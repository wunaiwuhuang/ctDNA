#!/usr/bin/env python3
# ============================================================================
# File     : 01.generate_report_figures.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Generate stage 09 publication figures (7 figures x PNG/PDF),
#            Chinese report draft, figure/table map and generation metadata
#            from stable stage 01/04/05/06/07/08 result tables.
# Inputs   : $PROJECT_ROOT, $RUN, paths/pipeline/priors configs, stable
#            upstream CSV/JSON tables (read-only).
# Outputs  : 05.results/09.report_figures/{exp1_lod95,exp1b_sensitivity,
#            exp2_chip_benefit,exp3_fn_phase,exp3_tf_star,feature_importance,
#            calibration_fpr}.{png,pdf}, report_draft_zh.md,
#            figure_table_map.csv, report_generation_metadata.json and
#            $RUN/artifacts.txt.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/99.temp/mpl_report" \
#            PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
#            bash 01.src/script/lib/run_wrapper.sh 09.report_figures \
#            01.generate_report_figures.py
# Notes    : Matplotlib uses Agg with MPLCONFIGDIR inside 99.temp/mpl_report,
#            which is cleaned in a finally block; upstream is never modified.
# ============================================================================

from __future__ import annotations

import os
import shutil
import sys

sys.dont_write_bytecode = True

from report_common import (
    ReportError,
    find_project_root,
    load_paths,
    md5_file,
    register_artifacts,
    rel_posix,
    setup_matplotlib,
    stage_result_dir,
)
from report_data import load_report_data
from report_draft import write_generation_metadata, write_report
from report_map import write_figure_table_map


def _generate_figures(data: dict, out_dir, plt) -> list:
    """Generate all seven publication figures and return PNG/PDF paths."""
    from report_fig_exp1 import make_exp1_lod95, make_exp1b_sensitivity
    from report_fig_exp2 import make_exp2_chip_benefit
    from report_fig_exp3 import make_exp3_fn_phase, make_exp3_tf_star
    from report_fig_meta import make_calibration_fpr, make_feature_importance

    paths = []
    paths += make_exp1_lod95(data, out_dir, plt)
    paths += make_exp1b_sensitivity(data, out_dir, plt)
    paths += make_exp2_chip_benefit(data, out_dir, plt)
    paths += make_exp3_fn_phase(data, out_dir, plt)
    paths += make_exp3_tf_star(data, out_dir, plt)
    paths += make_feature_importance(data, out_dir, plt)
    paths += make_calibration_fpr(data, out_dir, plt)
    return paths


def _print_summary(root, snapshot: dict, rel_paths: list) -> None:
    """Print artifact digests and config snapshot for the run log."""
    print("config_snapshot: workflow_md5={} pipeline_md5={} paths_md5={} priors_md5={}".format(
        snapshot["workflow_md5"], snapshot["pipeline_md5"],
        snapshot["paths_md5"], snapshot["priors_md5"]))
    for rel in rel_paths:
        path = root / rel
        print("artifact: {} md5={} bytes={}".format(rel, md5_file(path), path.stat().st_size))


def main() -> int:
    """Generate figures, report draft, map and metadata with project-local cache."""
    root = find_project_root()
    paths = load_paths(root)
    out_dir = stage_result_dir(root, paths, "09")
    temp_dir = root / paths["dirs"]["temp"]
    mpl_dir = temp_dir / "mpl_report"
    os.environ["MPLCONFIGDIR"] = str(mpl_dir)
    os.makedirs(mpl_dir, exist_ok=True)
    try:
        data = load_report_data(root, paths)
        plt = setup_matplotlib()
        fig_paths = _generate_figures(data, out_dir, plt)
        plt.close("all")
        report_path = write_report(data, out_dir)
        files = list(fig_paths) + [report_path]
        map_path = write_figure_table_map(data, out_dir)
        meta_path = write_generation_metadata(
            data, out_dir, [p.name for p in files] + [map_path.name]
        )
        all_paths = list(fig_paths) + [report_path, map_path, meta_path]
        rel_paths = [rel_posix(p, root) for p in all_paths]
        register_artifacts(root, rel_paths)
        _print_summary(root, data["snapshot"], rel_paths)
        print("report_status: draft pending human final acceptance (G7)")
        return 0
    finally:
        if mpl_dir.exists() and temp_dir in mpl_dir.parents:
            shutil.rmtree(mpl_dir, ignore_errors=True)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ReportError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
