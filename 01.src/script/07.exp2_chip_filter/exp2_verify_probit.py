#!/usr/bin/env python3
# ============================================================================
# File     : exp2_verify_probit.py
# Stage    : 07.exp2_chip_filter (stage-local verification helper)
# Purpose  : Independent rerun of probit_lod95 for all 20 strategy x
#            gene_group count vectors stored in exp2_lod_counts.json and link
#            of recomputed LoD95/status/seeds back to main-table rows.
# Inputs   : Exp2 config, metadata seed table, main CSV raw rows and stored
#            LoD counts JSON.
# Outputs  : Evidence dict; raises Exp2Error on any discrepancy.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp2_verify_probit import check_independent_probit_rerun
# Notes    : Uses lib.evaluation.probit_lod95 with the recorded bootstrap
#            iterations and per-strategy/group seeds; counts partitions are
#            rechecked across the three gene groups and all.
# ============================================================================

from __future__ import annotations

import os

from lib.evaluation import probit_lod95

from exp2_cohorts import load_json_file
from exp2_common import GENE_GROUP_ORDER, GROUPS_3
from exp2_verify_tables import require, to_float


def _compare_probit_result(stored, recomputed, label):
    """Compare stored vs independently rerun probit_lod95 outputs."""
    require(stored["lod95_status"] == recomputed["lod95_status"],
            "probit status mismatch " + label)
    require(int(stored["seed"]) == int(recomputed["seed"]),
            "probit seed mismatch " + label)
    require(stored["detected_counts"] == recomputed["detected_counts"],
            "probit counts mismatch " + label)
    require(stored["n_per_grid"] == recomputed["n_per_grid"],
            "probit n mismatch " + label)
    max_diff = 0.0
    for key in ("lod95_ppm", "lod95_ci_low_ppm", "lod95_ci_high_ppm",
                "probit_beta0", "probit_beta1"):
        a, b = stored.get(key), recomputed.get(key)
        if a is None or b is None:
            require(a is None and b is None,
                    "probit None mismatch {} {}".format(key, label))
        else:
            diff = abs(float(a) - float(b))
            tol = 1e-6 if "ci_" in key else 1e-9
            require(diff <= tol,
                    "probit {} mismatch {}: {}".format(key, label, diff))
            max_diff = max(max_diff, diff)
    for key in ("bootstrap_success", "bootstrap_failed", "bootstrap_iters"):
        require(int(stored[key]) == int(recomputed[key]),
                "probit {} mismatch {}".format(key, label))
    return max_diff


def check_independent_probit_rerun(config, metadata, raw_main_rows):
    """Rerun probit_lod95 for all 20 strategy x group count vectors."""
    path = os.path.join(config["stage07_abs"], "exp2_lod_counts.json")
    require(os.path.isfile(path), "exp2_lod_counts.json missing")
    payload = load_json_file(path)
    require(payload.get("model") == "M3a", "lod payload model")
    require([float(x) for x in payload.get("tf_grid_ppm", [])]
            == [float(x) for x in config["lod_grid_ppm"]], "lod grid mismatch")
    require(int(payload.get("n_eval_per_grid", -1))
            == int(config["n_eval_per_grid"]), "lod n_eval mismatch")
    require(int(payload.get("bootstrap_iters", -1))
            == int(config["bootstrap_iters"]), "lod bootstrap mismatch")
    require(list(payload.get("gene_group_order", []))
            == list(GENE_GROUP_ORDER), "lod group order mismatch")
    strategies = [item["strategy"] for item in config["strategy_defs"]]
    require(set(payload.get("strategies", {})) == set(strategies),
            "lod strategies mismatch")
    main_by_key = {}
    for row in raw_main_rows:
        tf = round(to_float(row["tf"], "tf"), 9)
        main_by_key[(row["strategy"], tf, row["gene_group"])] = row
    max_diff = 0.0
    n_rerun = 0
    statuses = {}
    for name in strategies:
        data = payload["strategies"][name]
        seeds = metadata["seeds"]["table"][name]
        counts = data["detected_counts"]
        totals = data["n_per_grid"]
        for idx in range(len(config["lod_grid_ppm"])):
            sum_k = sum(int(counts[g][idx]) for g in GROUPS_3)
            sum_n = sum(int(totals[g][idx]) for g in GROUPS_3)
            require(sum_k == int(counts["all"][idx]),
                    "lod count partition " + name)
            require(sum_n == int(totals["all"][idx]),
                    "lod n partition " + name)
            require(int(totals["all"][idx]) == int(config["n_eval_per_grid"]),
                    "lod all n mismatch " + name)
        for group in GENE_GROUP_ORDER:
            seed = int(seeds["probit_{}".format(group)])
            require(int(data["probit_seeds"][group]) == seed,
                    "lod probit seed link " + name)
            recomputed = probit_lod95(
                config["lod_grid_ppm"], counts[group], totals[group],
                target_response=0.95,
                bootstrap_iters=int(config["bootstrap_iters"]),
                seed=seed, project_root=config["project_root"],
            )
            stored = data["probit_results"][group]
            max_diff = max(
                max_diff,
                _compare_probit_result(stored, recomputed, name + "/" + group),
            )
            status = recomputed["lod95_status"]
            statuses[status] = statuses.get(status, 0) + 1
            for tf in config["tf_grid"]:
                row = main_by_key[(name, round(float(tf), 9), group)]
                require(row["recalibrated_lod95_status"] == status,
                        "main lod status mismatch " + name)
                lod_text = row["recalibrated_lod95_ppm"]
                stored_lod = recomputed["lod95_ppm"]
                if stored_lod is None:
                    require(lod_text == "",
                            "main lod must be empty when None")
                else:
                    require(abs(to_float(lod_text, "lod95")
                                - float(stored_lod)) <= 1e-9,
                            "main lod value mismatch " + name)
                require("seed_probit={}".format(seed) in row["notes"],
                        "notes probit seed token mismatch")
                require("lod95_status={}".format(status) in row["notes"],
                        "notes lod status token mismatch")
            n_rerun += 1
    return {
        "n_conditions_rerun": n_rerun,
        "max_numeric_abs_diff": max_diff,
        "status_counts": statuses,
        "counts_partition_consistent": True,
        "main_csv_lod_values_linked": True,
    }
