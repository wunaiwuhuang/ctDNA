#!/usr/bin/env python3
# ============================================================================
# File     : exp2_verify_cohorts.py
# Stage    : 07.exp2_chip_filter (stage-local verification helper)
# Purpose  : Independent verification of metadata seed table, cohort/group
#            counts and partitions, CHIP prevalence/clone/VAF plus WBC/
#            blacklist diagnostics, and figure/artifact md5/bytes records.
# Inputs   : Exp2 config, metadata dict and raw main CSV rows.
# Outputs  : Evidence dicts; raises Exp2Error on any discrepancy.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp2_verify_cohorts import check_metadata_seeds_cohorts
# Notes    : Seed values are independently recomputed from project.seed +
#            7000 + strategy_index*200 + offset and checked for collisions.
# ============================================================================

from __future__ import annotations

import os

from lib.simulator_common import md5_file, relative_posix

from exp2_common import (
    EXP2_SEED_BASE_OFFSET,
    EXP2_SEED_STRIDE,
    GENE_GROUP_ORDER,
    GROUPS_3,
    tf_seed_key,
)
from exp2_verify_tables import require, to_float, to_int


def _expected_seeds(project_seed, strategy_names, tf_grid, lod_grid):
    """Independently recompute the Exp2 seed table from the protocol formula."""
    base = int(project_seed) + EXP2_SEED_BASE_OFFSET
    table = {}
    for s_idx, name in enumerate(strategy_names):
        sbase = base + s_idx * EXP2_SEED_STRIDE
        seeds = {
            "cal_null_chip": sbase + 1,
            "test_null_chip": sbase + 2,
            "cal_null_nochip": sbase + 3,
        }
        for idx, tf in enumerate(tf_grid):
            seeds[tf_seed_key(tf)] = sbase + 4 + idx
        for idx, tf_ppm in enumerate(lod_grid):
            seeds["lod_grid_{:g}ppm".format(float(tf_ppm))] = sbase + 10 + idx
        for idx, group in enumerate(GENE_GROUP_ORDER):
            seeds["probit_{}".format(group)] = sbase + 30 + idx
        table[name] = seeds
    return table


def _check_seed_table(config, metadata):
    """Verify metadata seed table matches formula and has no collisions."""
    project_seed = int(config["params"]["seed"])
    names = [item["strategy"] for item in config["strategy_defs"]]
    expected = _expected_seeds(
        project_seed, names, config["tf_grid"], config["lod_grid_ppm"]
    )
    meta_table = metadata.get("seeds", {}).get("table", {})
    require(set(meta_table) == set(expected), "seed table strategies mismatch")
    all_values = []
    for name in names:
        require(meta_table[name] == expected[name], "seed mismatch for " + name)
        all_values.extend(expected[name].values())
    require(len(all_values) == len(set(all_values)), "seed table collisions")
    used_upstream = set()
    for start, end in ((3001, 3010), (4001, 4011), (5001, 5014)):
        used_upstream.update(range(project_seed + start, project_seed + end + 1))
    overlap = sorted(set(all_values) & used_upstream)
    require(not overlap, "Exp2 seeds overlap upstream seed ranges: {}".format(overlap))
    require(int(metadata.get("seeds", {}).get("project_seed", -1)) == project_seed,
            "metadata seed project_seed mismatch")
    require(len(str(metadata.get("seeds", {}).get("protocol", {}))) > 0,
            "seed protocol missing")
    return len(all_values), expected, meta_table


def _check_cohort_partitions(config, metadata, raw_main_rows):
    """Verify cohort counts, group partitions and main-row count links."""
    main_by_key = {}
    for row in raw_main_rows:
        tf = round(to_float(row["tf"], "tf"), 9)
        main_by_key[(row["strategy"], tf, row["gene_group"])] = row
    names = [item["strategy"] for item in config["strategy_defs"]]
    cohorts = metadata.get("cohorts", {})
    require(set(cohorts) == set(names), "cohort strategy keys mismatch")
    for name in names:
        item = cohorts[name]
        require(int(item["cal_null_chip"]["n"]) == int(config["n_calibration_null"]),
                "cal cohort n " + name)
        require(int(item["test_null_chip"]["n"]) == int(config["n_test_null"]),
                "test cohort n " + name)
        require(int(item["cal_null_nochip"]["n"]) == int(config["n_calibration_null"]),
                "nochip cohort n " + name)
        test = item["test_null_chip"]
        require(int(test["n_chip_present"]) + int(test["n_no_chip"]) == int(test["n"]),
                "test chip/nochip partition " + name)
        require(abs(float(test["chip_prevalence_empirical"])
                    - float(test["n_chip_present"]) / int(test["n"])) <= 1e-12,
                "test prevalence consistency " + name)
        require(int(item["lod_grid"]["n_per_grid"]) == int(config["n_eval_per_grid"]),
                "lod n_eval " + name)
        require(len(item["lod_grid"]["seeds_used"]) == len(config["lod_grid_ppm"]),
                "lod seeds count " + name)
        group_counts = item["group_counts"]
        require(set(group_counts) == set(GENE_GROUP_ORDER), "group counts keys")
        require(int(group_counts["all"]["n_neg"]) == int(config["n_test_null"]),
                "all n_neg " + name)
        for tf in config["tf_grid"]:
            tf_key = "{:g}".format(float(tf))
            pos_n = int(item["positive_tf"][tf_key]["n"])
            require(pos_n == int(config["n_eval_per_grid"]), "positive n " + name)
            total_group_pos = 0
            for group in GENE_GROUP_ORDER:
                gc = group_counts[group]
                n_pos = int(gc["n_pos_by_tf"][tf_key])
                row = main_by_key[(name, round(float(tf), 9), group)]
                require(n_pos == to_int(row["tp"], "tp") + to_int(row["fn"], "fn"),
                        "n_pos link " + name + "/" + group)
                require(int(gc["n_neg"]) == to_int(row["fp"], "fp")
                        + to_int(row["tn"], "tn"), "n_neg link " + name)
                if group != "all":
                    total_group_pos += n_pos
            require(total_group_pos == pos_n, "positive group partition " + name)
        group_neg_sum = sum(int(group_counts[group]["n_neg"])
                            for group in GROUPS_3)
        require(group_neg_sum == int(test["n_chip_present"]),
                "negative CHIP group partition " + name)
        for group in GENE_GROUP_ORDER:
            gc = group_counts[group]
            require(len(gc["n_pos_lod_grid"]) == len(config["lod_grid_ppm"]),
                    "lod n_per_grid length")
            require(len(gc["detected_lod_grid"]) == len(config["lod_grid_ppm"]),
                    "lod detected length")
            for k, n in zip(gc["detected_lod_grid"], gc["n_pos_lod_grid"]):
                require(0 <= int(k) <= int(n), "lod detected bounds " + name)
        for idx in range(len(config["lod_grid_ppm"])):
            sum_n = sum(int(group_counts[g]["n_pos_lod_grid"][idx])
                        for g in GROUPS_3)
            sum_k = sum(int(group_counts[g]["detected_lod_grid"][idx])
                        for g in GROUPS_3)
            require(sum_n == int(group_counts["all"]["n_pos_lod_grid"][idx]),
                    "lod n partition " + name)
            require(sum_k == int(group_counts["all"]["detected_lod_grid"][idx]),
                    "lod detected partition " + name)
    summary = metadata.get("results_summary", {})
    require(int(summary.get("n_main_rows", -1)) == 40, "summary main rows")
    require(int(summary.get("n_calibration_rows", -1)) == 5, "summary cal rows")
    return True


def check_metadata_seeds_cohorts(config, metadata, raw_main_rows):
    """Verify seed table, cohort counts and group partition consistency."""
    n_seed_values, expected, _ = _check_seed_table(config, metadata)
    _check_cohort_partitions(config, metadata, raw_main_rows)
    names = [item["strategy"] for item in config["strategy_defs"]]
    for name in names:
        item = metadata["cohorts"][name]
        seeds = expected[name]
        require(int(item["cal_null_chip"]["seed"]) == seeds["cal_null_chip"],
                "cal seed link " + name)
        require(int(item["test_null_chip"]["seed"]) == seeds["test_null_chip"],
                "test seed link " + name)
        require(int(item["cal_null_nochip"]["seed"]) == seeds["cal_null_nochip"],
                "nochip seed link " + name)
        for tf in config["tf_grid"]:
            tf_key = "{:g}".format(float(tf))
            require(int(item["positive_tf"][tf_key]["seed"])
                    == seeds[tf_seed_key(tf)], "pos seed link " + name)
        for entry in item["lod_grid"]["seeds_used"]:
            key = "lod_grid_{:g}ppm".format(float(entry["tf_ppm"]))
            require(int(entry["seed"]) == seeds[key], "lod seed link " + name)
        for group in GENE_GROUP_ORDER:
            require(int(item["lod_grid"]["probit_seeds"][group])
                    == seeds["probit_{}".format(group)], "probit seed link " + name)
    return {
        "n_seed_values_checked": n_seed_values,
        "all_seeds_distinct_and_formula_matched": True,
        "cohort_group_partitions_consistent": True,
    }


def _check_chip_diagnostic(config, name, diag, cohort_n, cohort_present):
    """Validate CHIP prevalence, clone-count, VAF and locus-share fields."""
    require(diag["strategy"] == name, "diagnostic strategy " + name)
    require(int(diag["n_samples"]) == cohort_n, "diagnostic n_samples " + name)
    present = int(diag["n_chip_present"])
    require(0 <= present <= cohort_n, "chip present bounds")
    require(int(cohort_present) == present, "cohort prevalence link " + name)
    prevalence = float(diag["chip_prevalence_empirical"])
    require(abs(prevalence - float(present) / cohort_n) <= 1e-12, "prevalence calc")
    require(abs(prevalence - float(config["chip"]["sample_prevalence"])) <= 0.05,
            "empirical CHIP prevalence far from 0.45: {}".format(prevalence))
    dist = diag["clone_count_distribution"]
    require(set(dist) == {"0", "1", "2"}, "clone count keys " + name)
    require(sum(int(dist[k]) for k in dist) == cohort_n, "clone count sum " + name)
    mean_clones = sum(int(k) * int(dist[k]) for k in dist) / float(cohort_n)
    require(abs(float(diag["mean_clones_per_sample"]) - mean_clones) <= 1e-9,
            "mean clones mismatch " + name)
    total_loci = int(diag["n_chip_loci_total"])
    require(total_loci == sum(int(diag["chip_locus_group_counts"][g])
                              for g in GROUPS_3), "chip loci sum")
    lo, hi = [float(x) for x in config["chip"]["vaf_range"]]
    if total_loci > 0:
        vmin = float(diag["vaf_min"])
        vmax = float(diag["vaf_max"])
        require(lo - 1e-12 <= vmin <= vmax <= hi + 1e-12, "vaf range check")
    for group in GROUPS_3:
        design_share = float(config["chip"]["normalized_group_mass"][group])
        if total_loci > 0:
            expected_share = (
                int(diag["chip_locus_group_counts"][group]) / float(total_loci)
            )
            require(abs(float(diag["chip_locus_group_shares_observed"][group])
                        - expected_share) <= 1e-12, "share calc")
            require(abs(expected_share - design_share) <= 0.08,
                    "observed CHIP group share far from design in " + name)
        require(abs(float(diag["chip_locus_group_shares_theoretical"][group])
                    - design_share) <= 1e-12, "theoretical share mismatch")
    return {"n": cohort_n, "chip_present": present, "prevalence": prevalence}


def _check_mask_diagnostic(config, sdef, name, diag, n_test):
    """Validate WBC/blacklist removal counts and mean kept loci."""
    depth = int(sdef["wbc_depth"])
    require(int(diag["wbc_depth"]) == depth, "diag wbc depth " + name)
    require(int(diag["wbc_min_support"]) == int(sdef["wbc_min_support"]),
            "diag wbc support " + name)
    wbc_removed = int(diag["wbc_removed_loci"])
    blacklist_removed = int(diag["blacklist_removed_loci"])
    require(int(diag["wbc_removed_nonchip_loci"]) == 0,
            "WBC removed non-CHIP locus " + name)
    require(blacklist_removed == n_test * int(sdef["blacklist_loci_count"]),
            "blacklist removed count " + name)
    require(int(diag["final_keep_false_loci"]) == wbc_removed + blacklist_removed,
            "final keep-false sum " + name)
    if depth == 0:
        require(wbc_removed == 0, "wbc_depth=0 must remove zero loci")
    else:
        require(wbc_removed > 0, "WBC filter should remove CHIP loci")
        require(int(diag["final_keep_false_nonchip_loci"]) == 0,
                "WBC removal must be CHIP-only " + name)
    expected_kept_mean = (
        int(config["panel"]["K"]) - int(sdef["blacklist_loci_count"])
        - float(wbc_removed) / n_test
    )
    require(abs(float(diag["mean_kept_loci_per_sample"])
                - expected_kept_mean) <= 1e-9, "mean kept loci mismatch " + name)
    return {"wbc_removed_loci": wbc_removed,
            "blacklist_removed_loci": blacklist_removed}


def check_metadata_diagnostics(config, metadata):
    """Verify CHIP prevalence/clone/VAF and WBC/blacklist diagnostics."""
    strategy_defs = {item["strategy"]: item for item in config["strategy_defs"]}
    names = [item["strategy"] for item in config["strategy_defs"]]
    summary = {}
    for name in names:
        sdef = strategy_defs[name]
        cohorts = metadata["cohorts"][name]
        diag_pair = metadata["diagnostics"][name]
        strategy_summary = {}
        for cohort_key in ("test_null_chip", "cal_null_chip"):
            strategy_summary[cohort_key] = _check_chip_diagnostic(
                config, name, diag_pair[cohort_key],
                int(cohorts[cohort_key]["n"]),
                int(cohorts[cohort_key]["n_chip_present"]),
            )
        strategy_summary.update(_check_mask_diagnostic(
            config, sdef, name, diag_pair["test_null_chip"],
            int(cohorts["test_null_chip"]["n"]),
        ))
        summary[name] = strategy_summary
    return summary


def _check_artifact_record(name, path, project_root, record, expected_rows=None):
    """Validate one artifact record against disk md5/bytes/rows."""
    require(os.path.isfile(path), "artifact missing on disk: {}".format(path))
    expected_path = relative_posix(path, project_root)
    require(record.get("path") == expected_path, "artifact path mismatch " + name)
    require(record.get("md5") == md5_file(path), "artifact md5 mismatch " + name)
    require(int(record.get("bytes", -1)) == os.path.getsize(path),
            "artifact bytes mismatch " + name)
    if expected_rows is not None:
        require(int(record.get("rows", -1)) == expected_rows,
                "artifact rows mismatch " + name)


def check_artifacts_and_figures(config, metadata):
    """Verify figures/CSVs exist, have magic headers and match md5/bytes."""
    root = config["project_root"]
    stage = config["stage07_abs"]
    specs = {
        "exp2_chip_benefit_csv": (os.path.join(stage, "exp2_chip_benefit.csv"), 40),
        "exp2_calibration_fpr_csv": (
            os.path.join(stage, "exp2_calibration_fpr.csv"), 5
        ),
        "exp2_lod_counts_json": (os.path.join(stage, "exp2_lod_counts.json"), None),
        "exp2_chip_benefit_png": (os.path.join(stage, "exp2_chip_benefit.png"), None),
        "exp2_chip_benefit_pdf": (os.path.join(stage, "exp2_chip_benefit.pdf"), None),
    }
    records = metadata.get("artifacts", {})
    require(set(records) == set(specs), "metadata artifact keys mismatch")
    for name, (path, rows) in specs.items():
        _check_artifact_record(name, path, root, records[name], rows)
    png_path = specs["exp2_chip_benefit_png"][0]
    pdf_path = specs["exp2_chip_benefit_pdf"][0]
    png_size = os.path.getsize(png_path)
    pdf_size = os.path.getsize(pdf_path)
    require(png_size > 5000 and pdf_size > 5000, "figure file too small")
    with open(png_path, "rb") as handle:
        require(handle.read(8) == b"\x89PNG\r\n\x1a\n", "invalid PNG signature")
    with open(pdf_path, "rb") as handle:
        require(handle.read(5) == b"%PDF-", "invalid PDF signature")
    metadata_path = os.path.join(stage, "exp2_metadata.json")
    require(os.path.isfile(metadata_path), "metadata file missing")
    all_artifacts = {
        name: dict(records[name]) for name in specs
    }
    all_artifacts["exp2_metadata_json"] = {
        "path": relative_posix(metadata_path, root),
        "md5": md5_file(metadata_path),
        "bytes": int(os.path.getsize(metadata_path)),
    }
    return {
        "artifacts": all_artifacts,
        "figure_png_bytes": png_size,
        "figure_pdf_bytes": pdf_size,
        "all_md5_bytes_match_disk": True,
    }
