#!/usr/bin/env python3
# ============================================================================
# File     : 01.validate_evaluation.py
# Stage    : 05.evaluation (01.src/script/05.evaluation/)
# Purpose  : Run the 05.evaluation validation suite: 8-model independent
#            calibration/test FPR in clean scenario, Probit numeric vs
#            statsmodels reference + reproducible 500-Bootstrap CI, Probit
#            boundary/separation/invalid inputs, FN mock + simulated
#            attribution/theoretical-zero (clean + complex WBC300), TF*
#            scenarios, interface/isolation/invalid-input/performance and API
#            exports/finite outputs; write evaluation_validation.json.
# Inputs   : $PROJECT_ROOT, $RUN, paths/pipeline/priors configs, stage03/04
#            artifacts (read-only), installed ctdna_mrd_bench environment.
# Outputs  : 05.results/05.evaluation/evaluation_validation.json and
#            $RUN/artifacts.txt; exits non-zero if any check fails.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : PYTHONDONTWRITEBYTECODE=1 PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
#            bash 01.src/script/lib/run_wrapper.sh 05.evaluation \
#            01.validate_evaluation.py
# Notes    : All checks are computed live; failures are written as false and
#            surfaced via non-zero exit (including any model FPR out of band).
# ============================================================================

from __future__ import annotations

import os
import sys

sys.dont_write_bytecode = True

from lib.callers import CallerError
from lib.evaluation import EvaluationError
from lib.evaluation_config import (
    load_evaluation_config,
    require_project_and_run_dirs,
)
from lib.evaluation_validation import run_validation_suite
from lib.evaluation_validation_report import build_validation_payload
from lib.simulator_common import (
    SimulatorError,
    atomic_write_json,
    md5_file,
    relative_posix,
    write_artifacts,
)


def _check_metrics(payload, name):
    """Return metrics dict for one named check or an empty dict."""
    for check in payload["checks"]:
        if check.get("name") == name:
            return check.get("metrics", {}) or {}
    return {}


def _print_summary(payload, target_path, project_root):
    """Print check outcomes and key validation metrics to the run log."""
    for check in payload["checks"]:
        level = "PASS" if check["passed"] else "FAIL"
        print("[{}] {}".format(level, check["name"]))
    fpr = _check_metrics(payload, "eight_models_calibration_and_test_fpr")
    models = fpr.get("models", {})
    for model_id in sorted(models):
        item = models[model_id]
        print(
            "{}: threshold={:.12g} cal_fpr={:.6f} test_fpr={:.6f} "
            "in_band={} elapsed_s={:.4f}".format(
                model_id, item.get("threshold", float("nan")),
                item.get("cal_fpr", float("nan")),
                item.get("test_fpr", float("nan")),
                item.get("test_in_band"), item.get("elapsed_s", float("nan")),
            )
        )
    probit = _check_metrics(payload, "probit_numeric_reference_and_bootstrap")
    print(
        "probit: lod95_ppm={} ci=[{},{}] beta0_diff={:.3g} "
        "beta1_diff={:.3g} theory_rel_err={:.3g} bootstrap={}/{} "
        "elapsed_s={:.4f}".format(
            probit.get("probit_result", {}).get("lod95_ppm"),
            probit.get("probit_result", {}).get("lod95_ci_low_ppm"),
            probit.get("probit_result", {}).get("lod95_ci_high_ppm"),
            probit.get("diffs", {}).get("beta0_abs_diff", float("nan")),
            probit.get("diffs", {}).get("beta1_abs_diff", float("nan")),
            probit.get("diffs", {}).get("lod_vs_theory_rel_error", float("nan")),
            probit.get("bootstrap", {}).get("success"),
            probit.get("bootstrap", {}).get("iters"),
            probit.get("bootstrap", {}).get("elapsed_s_first_call", float("nan")),
        )
    )
    fn_sim = _check_metrics(
        payload, "fn_attribution_simulated_and_theoretical_zero"
    )
    clean = fn_sim.get("clean", {})
    complex_m = fn_sim.get("complex_wbc300", {})
    print(
        "fn_clean: n_pos={} fn_phys={} fn_algo={} fnr_total={} "
        "theory={} empirical={}".format(
            clean.get("n_pos"), clean.get("fn_phys"),
            clean.get("fn_algo"), clean.get("fnr_total"),
            clean.get("theoretical_zero_prob"),
            clean.get("empirical_zero_prob"),
        )
    )
    print(
        "fn_complex: n_pos={} fn_phys={} fn_algo={} "
        "kept_removed={} pre_theory={} kept_theory={} empirical={}".format(
            complex_m.get("n_pos"), complex_m.get("fn_phys"),
            complex_m.get("fn_algo"), complex_m.get("n_keep_false_loci"),
            complex_m.get("theoretical_zero_prob_pre_filter"),
            complex_m.get("theoretical_zero_prob"),
            complex_m.get("empirical_zero_prob"),
        )
    )
    print(
        "summary: n_checks={} n_passed={} n_failed={} all_passed={}".format(
            payload["summary"]["n_checks"], payload["summary"]["n_passed"],
            payload["summary"]["n_failed"], payload["all_passed"],
        )
    )
    print(
        "artifact: {} md5={} bytes={}".format(
            relative_posix(target_path, project_root),
            md5_file(target_path), os.path.getsize(target_path),
        )
    )


def main():
    """Run validation suite, write JSON/artifacts and enforce all checks."""
    project_root, run_dir = require_project_and_run_dirs()
    config = load_evaluation_config(project_root)
    suite = run_validation_suite(config)
    payload = build_validation_payload(config, suite)
    target = os.path.join(
        config["stage05_abs"], "evaluation_validation.json"
    )
    atomic_write_json(target, payload, config["temp_abs"])
    rel_target = relative_posix(target, project_root)
    write_artifacts(run_dir, [rel_target])
    _print_summary(payload, target, project_root)
    if not payload["all_passed"]:
        failed = [
            item["name"] for item in payload["checks"] if not item["passed"]
        ]
        raise EvaluationError(
            "evaluation validation failed checks: {}".format(
                ", ".join(failed)
            )
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (EvaluationError, SimulatorError, CallerError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
