#!/usr/bin/env python3
# File     : exp3_verify_metadata.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Verify exp3_metadata.json schema, config md5s, exp3 spec vs
#            pipeline, pre-registered seed tables and artifact md5/bytes.
# Inputs   : Current config, persisted metadata payload and expected spec.
# Outputs  : check record {name, passed, metrics} for 02.verify_exp3.py.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_verify_metadata import check_metadata_and_config
# Notes    : Independent of production helper modules; reads files only.
# ============================================================================

from __future__ import annotations

import os

from lib.evaluation import EvaluationError
from lib.simulator_common import md5_file

from exp3_verify_common import check_expected_spec, record_check

REQUIRED_METADATA_KEYS = (
    "schema_version", "generated_at", "run_date", "stage", "experiment",
    "environment", "config", "exp3_spec", "seeds", "artifacts", "runtime",
    "main_table_summary", "tf_star_summary", "theory_validation",
    "input_sensitivity", "calibration_fpr_summary",
)
STATIC_ARTIFACT_FILES = {
    "exp3_fn_attribution.csv", "exp3_tf_star.csv",
    "exp3_input_sensitivity.csv", "exp3_theory_validation.csv",
    "exp3_calibration_fpr.csv", "exp3_fn_phase.png", "exp3_fn_phase.pdf",
    "exp3_tf_star.png", "exp3_tf_star.pdf",
}
TF_STATUSES = ("ok", "crossing_out_of_range", "insufficient_points")


def _prior_used_offsets():
    """Return known 02-05 production/verification offset set for disjoint audit."""
    text_ranges = [(0, 24), (4001, 4011), (5003, 5014)]
    values = set()
    for low, high in text_ranges:
        values.update(range(low, high + 1))
    values.update((3001, 3002, 3003, 3010, 3011, 4020, 4021, 9001, 9002, 9003))
    return values


def _expected_seed_coverage(spec):
    """Build expected calibration/test/positive/theory coverage key sets."""
    models = spec["models"]
    ks = spec["K_grid"]
    umis = spec["umi_modes"]
    inputs = spec["input_ng_grid"]
    main_input = round(float(spec["scenario"]["main_input_ng"]), 6)
    input_k = int(spec["input_sensitivity_K"])
    cal = set()
    test = set()
    for scope, k_values, input_values in (
        ("main", ks, [main_input]),
        ("input_sensitivity", [input_k], [round(v, 6) for v in inputs]),
    ):
        for K in k_values:
            for inp in input_values:
                for umi in umis:
                    for model in models:
                        key = (scope, int(K), inp, umi, model)
                        cal.add(key)
                        test.add(key)
    pos_main = set()
    for tf in spec["tf_ppm_grid"]:
        for K in ks:
            for umi in umis:
                pos_main.add((float(tf), int(K), umi, main_input))
    pos_input = set()
    for inp in inputs:
        for umi in umis:
            pos_input.add((float(spec["input_sensitivity_tf_ppm"]), input_k,
                           umi, round(float(inp), 6)))
    theory = set()
    for umi in umis:
        theory.add((float(spec["primary_tf_ppm"]), input_k, umi, main_input))
    return {
        "calibration": cal, "test": test, "positive_main": pos_main,
        "positive_input_sensitivity": pos_input, "theory_validation": theory,
    }


def _validate_seed_tables(seeds, spec):
    """Validate seed counts, coverage, offsets, uniqueness and disjointness."""
    errors = []
    if not isinstance(seeds, dict):
        return ["seeds not a mapping"], {}
    base = int(spec["seed"])
    expected = _expected_seed_coverage(spec)
    if seeds.get("project_seed") != base:
        errors.append("seeds.project_seed mismatch")
    all_seeds = []
    all_offsets = []
    prior = _prior_used_offsets()
    counts = {}
    for section in ("calibration", "test", "positive_main",
                    "positive_input_sensitivity", "theory_validation"):
        records = seeds.get(section)
        if not isinstance(records, list):
            errors.append("seeds.{} not a list".format(section))
            continue
        counts[section] = len(records)
        seen = set()
        for index, record in enumerate(records):
            if not isinstance(record, dict) or "offset" not in record or "seed" not in record:
                errors.append("seeds.{}[{}] malformed".format(section, index))
                continue
            offset = int(record["offset"])
            seed = int(record["seed"])
            if seed != base + offset:
                errors.append("seeds.{}[{}] seed != base+offset".format(section, index))
            if offset in prior:
                errors.append("seeds.{}[{}] offset overlaps prior".format(section, index))
            if offset < 8000 or offset > 8499:
                errors.append("seeds.{}[{}] offset outside 8000-8499".format(section, index))
            all_seeds.append(seed)
            all_offsets.append(offset)
            if section in ("calibration", "test"):
                key = (record.get("scope"), int(record.get("K")),
                       round(float(record.get("input_ng")), 6),
                       record.get("umi_mode"), record.get("model"))
                if key[0] not in ("main", "input_sensitivity"):
                    errors.append("seeds.{}[{}] bad scope".format(section, index))
            else:
                key = (float(record.get("tf_ppm")), int(record.get("K")),
                       record.get("umi_mode"),
                       round(float(record.get("input_ng")), 6))
            if key in seen:
                errors.append("seeds.{} duplicate key {}".format(section, key))
            seen.add(key)
        if seen != expected[section]:
            errors.append("seeds.{} coverage mismatch".format(section))
    if len(set(all_seeds)) != len(all_seeds):
        errors.append("seeds not globally unique")
    if len(set(all_offsets)) != len(all_offsets):
        errors.append("seed offsets not globally unique")
    if seeds.get("all_unique") is not True:
        errors.append("seeds.all_unique not true")
    if seeds.get("prior_offsets_disjoint") is not True:
        errors.append("seeds.prior_offsets_disjoint not true")
    if seeds.get("n_total") != len(all_seeds):
        errors.append("seeds.n_total mismatch")
    counts["n_total"] = len(all_seeds)
    return errors, counts


def _validate_artifact_records(metadata, project_root):
    """Verify metadata artifact records exist with matching md5/bytes/rows."""
    errors = []
    artifacts = metadata.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        return ["metadata.artifacts missing or empty"]
    seen_files = set()
    for record in artifacts:
        if not isinstance(record, dict):
            errors.append("artifact record not mapping")
            continue
        name = record.get("file")
        rel_path = record.get("rel_path")
        if name in seen_files:
            errors.append("duplicate artifact record {}".format(name))
        seen_files.add(name)
        if not isinstance(rel_path, str) or os.path.isabs(rel_path):
            errors.append("bad artifact rel_path for {}".format(name))
            continue
        path = os.path.join(project_root, rel_path)
        if not os.path.isfile(path):
            errors.append("artifact missing on disk: {}".format(name))
            continue
        if record.get("md5") != md5_file(path):
            errors.append("artifact md5 mismatch: {}".format(name))
        if int(record.get("bytes", -1)) != int(os.path.getsize(path)):
            errors.append("artifact bytes mismatch: {}".format(name))
        if name.endswith(".csv"):
            if not isinstance(record.get("rows"), int) or record.get("rows", 0) <= 0:
                errors.append("CSV artifact rows invalid: {}".format(name))
        elif record.get("rows") is not None:
            errors.append("non-CSV artifact rows should be null: {}".format(name))
    missing = sorted(STATIC_ARTIFACT_FILES - seen_files)
    if missing:
        errors.append("artifacts missing files: {}".format(", ".join(missing)))
    return errors


def _validate_upstream_artifacts(config_section):
    """Verify recorded upstream stage03/04/05 artifact digests against disk."""
    errors = []
    records = config_section.get("upstream_artifacts") if isinstance(config_section, dict) else None
    if not isinstance(records, list) or not records:
        return ["config.upstream_artifacts missing"]
    for record in records:
        rel_path = record.get("rel_path") if isinstance(record, dict) else None
        if not isinstance(rel_path, str):
            errors.append("upstream artifact record malformed")
            continue
        path = os.path.join(config_section.get("project_root", ""), rel_path)
        if not os.path.isabs(rel_path):
            path = os.path.join(config_section.get("_project_root", ""), rel_path)
        if not os.path.isfile(path):
            errors.append("upstream artifact missing: {}".format(rel_path))
            continue
        if record.get("md5") != md5_file(path):
            errors.append("upstream artifact md5 mismatch: {}".format(rel_path))
        if int(record.get("bytes", -1)) != int(os.path.getsize(path)):
            errors.append("upstream artifact bytes mismatch: {}".format(rel_path))
    return errors


def check_metadata_and_config(config, metadata, expected_spec):
    """Check metadata schema/config digests/spec/seeds/artifacts and dates."""
    errors = []
    missing = [key for key in REQUIRED_METADATA_KEYS if key not in metadata]
    if missing:
        errors.append("missing top keys: {}".format(missing))
    if metadata.get("schema_version") != "1.0":
        errors.append("schema_version != 1.0")
    if metadata.get("stage") != "08.exp3_fn_attribution":
        errors.append("stage mismatch")
    gen = metadata.get("generated_at")
    if not isinstance(gen, str) or len(gen) < 10:
        errors.append("generated_at invalid")
    elif metadata.get("run_date") != gen[:10]:
        errors.append("run_date != generated_at[:10]")
    env = metadata.get("environment") if isinstance(metadata.get("environment"), dict) else {}
    if not isinstance(env.get("python"), str) or not isinstance(env.get("numpy"), str):
        errors.append("environment versions incomplete")
    cfg = metadata.get("config") if isinstance(metadata.get("config"), dict) else {}
    md5_matches = {
        "paths_md5": cfg.get("paths_md5") == config["paths_md5"],
        "pipeline_md5": cfg.get("pipeline_md5") == config["pipeline_md5"],
        "priors_md5": cfg.get("priors_md5") == config["priors_md5"],
        "workflow_md5": cfg.get("workflow_md5") == config["workflow_md5"],
    }
    for key, ok in md5_matches.items():
        if not ok:
            errors.append("config {} mismatch".format(key))
    spec_mismatches = check_expected_spec(metadata.get("exp3_spec"), expected_spec)
    if spec_mismatches:
        errors.append("exp3_spec mismatches: {}".format(spec_mismatches[:8]))
    seed_errors, seed_counts = _validate_seed_tables(metadata.get("seeds"), expected_spec)
    errors.extend(seed_errors)
    artifact_errors = _validate_artifact_records(metadata, config["project_root"])
    errors.extend(artifact_errors)
    upstream_errors = _validate_upstream_artifacts({
        **cfg, "_project_root": config["project_root"],
    })
    errors.extend(upstream_errors)
    runtime = metadata.get("runtime") if isinstance(metadata.get("runtime"), dict) else {}
    timings = runtime.get("timings") if isinstance(runtime.get("timings"), dict) else {}
    if not isinstance(timings.get("total_s"), (int, float)) or timings.get("total_s", -1) < 0:
        errors.append("runtime.timings.total_s invalid")
    return record_check("metadata_and_config", not errors, {
        "n_errors": len(errors), "errors": errors[:15],
        "config_md5_matches": md5_matches,
        "spec_mismatches": spec_mismatches[:10],
        "seed_counts": seed_counts,
        "seed_errors_count": len(seed_errors),
        "artifact_errors_count": len(artifact_errors),
        "upstream_errors_count": len(upstream_errors),
        "missing_top_keys": missing,
    })

