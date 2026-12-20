#!/usr/bin/env python3
# ============================================================================
# File     : exp2_cohorts.py
# Stage    : 07.exp2_chip_filter (stage-local helper)
# Purpose  : Cohort simulation wrapper for the five Exp2 strategies, dominant
#            gene-group assignment, CHIP/WBC diagnostic summaries and strict
#            atomic CSV/JSON/artifact helpers.
# Inputs   : Simulator instance, Exp2 config dict, strategy definition dict,
#            seeds, cohort size/TF/prevalence.
# Outputs  : Five-key observation dicts + truth/meta, diagnostics dicts,
#            CSV/JSON files and artifact md5/bytes records.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp2_cohorts import simulate_strategy_cohort, cohort_diagnostics
# Notes    : Observation dicts keep exactly the five obs keys; truth is used
#            only for stratification and diagnostics, never passed to callers.
# ============================================================================

from __future__ import annotations

import csv
import io
import os
import tempfile

import numpy as np

from lib.callers import REQUIRED_OBS_KEYS
from lib.simulator_common import (
    SimulatorError,
    atomic_write_json,
    load_json_strict,
    md5_file,
    relative_posix,
    to_builtin,
)

from exp2_common import GROUPS_3, Exp2Error


def simulate_strategy_cohort(simulator, config, strategy, seed, n_samples, tf,
                             prevalence):
    """Simulate one fixed-panel clean SSCS cohort and apply strategy keep."""
    result = simulator.simulate(
        n_samples=int(n_samples),
        K=int(config["panel"]["K"]),
        tf=float(tf),
        seed=int(seed),
        input_ng=float(config["scenario"]["input_ng"]),
        umi_mode=config["scenario"]["umi_mode"],
        tracking_mode="fixed_panel",
        regime="clean",
        chip_sample_prevalence=float(prevalence),
        chip_max_clones_per_sample=int(config["chip"]["max_clones_per_sample"]),
        chip_vaf_range=list(config["chip"]["vaf_range"]),
        chip_locus_weights=list(config["chip"]["raw_weight_vector"]),
        wbc_depth=int(strategy["wbc_depth"]),
        wbc_mode="mechanistic",
        beta_escape=0.0,
        overdispersion_kappa=None,
        channel_mode="auto",
        depth_gamma_shape=None,
    )
    raw_obs = result["obs"]
    if set(raw_obs.keys()) != set(REQUIRED_OBS_KEYS):
        raise Exp2Error("simulator obs must contain exactly the five obs keys")
    raw_keep = np.asarray(raw_obs["keep"], dtype=bool)
    mask = np.asarray(strategy["keep_mask_loci"], dtype=bool)
    if raw_keep.ndim != 2 or raw_keep.shape[1] != mask.shape[0]:
        raise Exp2Error("obs keep shape does not match panel keep mask")
    keep = np.ascontiguousarray(raw_keep & mask[None, :], dtype=bool)
    obs = {
        "D": raw_obs["D"],
        "n": raw_obs["n"],
        "e_hat": raw_obs["e_hat"],
        "c": raw_obs["c"],
        "keep": keep,
    }
    return {
        "obs": obs,
        "truth": result["truth"],
        "meta": result["meta"],
        "raw_keep": raw_keep,
    }


def assign_positive_groups(truth, panel):
    """Assign each positive sample to the group with highest mean f_tumor.

    Mean tumor allele fraction within a group is used (equivalently mean
    clonality multiplier c because TF is constant across loci for a cohort);
    ties are resolved by the configured group order (argmax first index).
    """
    tf = np.asarray(truth["tf"], dtype=np.float64)
    if tf.ndim != 1 or np.any(tf <= 0.0):
        raise Exp2Error("assign_positive_groups requires strictly positive tf")
    f_tumor = np.asarray(truth["f_tumor"], dtype=np.float64)
    if f_tumor.ndim != 2 or f_tumor.shape[0] != tf.shape[0]:
        raise Exp2Error("truth f_tumor shape mismatch")
    scores = []
    for group in GROUPS_3:
        indices = panel["group_indices"][group]
        scores.append(f_tumor[:, indices].mean(axis=1))
    stacked = np.stack(scores, axis=1)
    if np.any(np.max(stacked, axis=1) <= 0.0):
        raise Exp2Error("non-positive tumor signal for a positive sample")
    return np.argmax(stacked, axis=1).astype(np.int64)


def assign_negative_chip_groups(truth, panel):
    """Assign CHIP-positive negatives to dominant CHIP group (sum f_chip).

    Returns -1 for samples without any CHIP clone; ties are resolved by the
    configured group order.
    """
    chip_present = np.asarray(truth["chip_present"], dtype=bool)
    f_chip = np.asarray(truth["f_chip"], dtype=np.float64)
    if chip_present.ndim != 1 or f_chip.shape[0] != chip_present.shape[0]:
        raise Exp2Error("truth chip fields shape mismatch")
    scores = []
    for group in GROUPS_3:
        indices = panel["group_indices"][group]
        scores.append(f_chip[:, indices].sum(axis=1))
    stacked = np.stack(scores, axis=1)
    present_sum = stacked.sum(axis=1)
    if np.any(chip_present & (present_sum <= 0.0)):
        raise Exp2Error("CHIP-present sample has zero f_chip sum")
    out = np.argmax(stacked, axis=1).astype(np.int64)
    out[~chip_present] = -1
    return out


def _chip_part_diagnostics(truth, panel, config):
    """Summarize sample CHIP prevalence, clones, VAF and group locus shares."""
    chip_present = np.asarray(truth["chip_present"], dtype=bool)
    chip_locus = np.asarray(truth["chip_locus"], dtype=bool)
    f_chip = np.asarray(truth["f_chip"], dtype=np.float64)
    clones = np.asarray(truth["chip_clone_count"], dtype=np.int64)
    if chip_present.ndim != 1 or chip_locus.shape[0] != chip_present.shape[0]:
        raise Exp2Error("truth CHIP array shapes mismatch")
    n_samples = int(chip_present.shape[0])
    present_count = int(chip_present.sum())
    max_clones = int(config["chip"]["max_clones_per_sample"])
    clone_dist = {
        str(k): int(np.sum(clones == k)) for k in range(max_clones + 1)
    }
    unexpected = int(np.sum((clones < 0) | (clones > max_clones)))
    if unexpected:
        raise Exp2Error("observed chip_clone_count outside configured range")
    values = f_chip[f_chip > 0.0]
    lo, hi = config["chip"]["vaf_range"]
    if values.size:
        if float(values.min()) < lo - 1e-12 or float(values.max()) > hi + 1e-12:
            raise Exp2Error("observed CHIP VAF outside configured range")
    n_chip_loci = int(chip_locus.sum())
    group_counts = {}
    for group in GROUPS_3:
        indices = panel["group_indices"][group]
        group_counts[group] = int(chip_locus[:, indices].sum())
    group_shares = {}
    for group in GROUPS_3:
        if n_chip_loci > 0:
            group_shares[group] = float(group_counts[group]) / n_chip_loci
        else:
            group_shares[group] = None
    return {
        "n_samples": n_samples,
        "n_chip_present": present_count,
        "chip_prevalence_empirical": float(present_count) / n_samples,
        "clone_count_distribution": clone_dist,
        "mean_clones_per_sample": float(clones.mean()) if n_samples else 0.0,
        "vaf_min": float(values.min()) if values.size else None,
        "vaf_max": float(values.max()) if values.size else None,
        "n_chip_loci_total": n_chip_loci,
        "chip_locus_group_counts": group_counts,
        "chip_locus_group_shares_observed": group_shares,
        "chip_locus_group_shares_theoretical": dict(
            config["chip"]["normalized_group_mass"]
        ),
    }


def _mask_diagnostics(result, strategy):
    """Summarize WBC removal and blacklist keep-false counts with checks."""
    truth = result["truth"]
    raw_keep = np.asarray(result["raw_keep"], dtype=bool)
    final_keep = np.asarray(result["obs"]["keep"], dtype=bool)
    chip_locus = np.asarray(truth["chip_locus"], dtype=bool)
    n_samples = int(raw_keep.shape[0])
    wbc_removed = int(np.sum(~raw_keep))
    wbc_nonchip = int(np.sum((~raw_keep) & (~chip_locus)))
    if int(strategy["wbc_depth"]) == 0 and wbc_removed != 0:
        raise Exp2Error("wbc_depth=0 cohort has removed loci")
    if int(strategy["wbc_depth"]) > 0 and wbc_nonchip != 0:
        raise Exp2Error("mechanistic WBC filter removed a non-CHIP locus")
    blacklist_indices = strategy["blacklist_loci_indices"]
    if blacklist_indices and np.any(final_keep[:, blacklist_indices]):
        raise Exp2Error("blacklisted loci were not all keep=False")
    blacklist_removed = n_samples * int(strategy["blacklist_loci_count"])
    final_false = int(np.sum(~final_keep))
    final_nonchip = int(np.sum((~final_keep) & (~chip_locus)))
    if final_false != wbc_removed + blacklist_removed:
        raise Exp2Error("final keep-false count inconsistent with removals")
    return {
        "wbc_depth": int(strategy["wbc_depth"]),
        "wbc_min_support": int(strategy["wbc_min_support"]),
        "wbc_removed_loci": wbc_removed,
        "wbc_removed_nonchip_loci": wbc_nonchip,
        "blacklist_removed_loci": blacklist_removed,
        "final_keep_false_loci": final_false,
        "final_keep_false_nonchip_loci": final_nonchip,
        "mean_kept_loci_per_sample": float(final_keep.mean() * final_keep.shape[1]),
    }


def cohort_diagnostics(result, strategy, config):
    """Return JSON-safe CHIP prevalence/clone/VAF/WBC/blacklist diagnostics."""
    out = {}
    out.update(_chip_part_diagnostics(result["truth"], config["panel"], config))
    out.update(_mask_diagnostics(result, strategy))
    out["strategy"] = strategy["strategy"]
    return out


def _format_csv_value(value):
    """Convert one CSV cell value; reject non-finite floats and missing None."""
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "True" if bool(value) else "False"
    if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        real = float(value)
        if not np.isfinite(real):
            raise Exp2Error("refusing non-finite CSV value")
        return repr(real)
    if isinstance(value, str):
        return value
    raise Exp2Error("unsupported CSV value type: {}".format(type(value).__name__))


def atomic_write_text(path, text, temp_dir):
    """Atomically write UTF-8 text via a temp file inside temp_dir."""
    if not os.path.isdir(temp_dir):
        raise Exp2Error("temp directory missing: {}".format(temp_dir))
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(
            prefix=".exp2_tmp_", suffix=".tmp", dir=temp_dir
        )
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(tmp_path, path)
        tmp_path = None
    except OSError as exc:
        raise Exp2Error("failed to atomically write {}: {}".format(path, exc))
    finally:
        if tmp_path is not None and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def write_csv_atomic(path, columns, rows, temp_dir):
    """Write CSV rows with exact column order atomically; return row count."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(list(columns))
    for row in rows:
        missing = [col for col in columns if col not in row]
        if missing:
            raise Exp2Error(
                "CSV row missing columns: {}".format(", ".join(missing))
            )
        writer.writerow([_format_csv_value(row[col]) for col in columns])
    atomic_write_text(path, buffer.getvalue(), temp_dir)
    return len(rows)


def write_json_atomic(path, payload, temp_dir):
    """Write strict JSON atomically after converting numpy values."""
    try:
        atomic_write_json(path, to_builtin(payload), temp_dir)
    except SimulatorError as exc:
        raise Exp2Error(str(exc)) from exc


def load_json_file(path):
    """Load a strict JSON object from path or raise Exp2Error."""
    try:
        return load_json_strict(path, "JSON file")
    except SimulatorError as exc:
        raise Exp2Error(str(exc)) from exc


def artifact_info(path, project_root, rows=None):
    """Return path/md5/bytes/optional rows record for one artifact file."""
    if not os.path.isfile(path):
        raise Exp2Error("artifact file missing: {}".format(path))
    record = {
        "path": relative_posix(path, project_root),
        "md5": md5_file(path),
        "bytes": int(os.path.getsize(path)),
    }
    if rows is not None:
        record["rows"] = int(rows)
    return record
