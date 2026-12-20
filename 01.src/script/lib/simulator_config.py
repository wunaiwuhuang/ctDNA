#!/usr/bin/env python3
# ============================================================================
# File     : simulator_config.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Load and validate the simulator configuration context from
#            paths_<host>.yaml, pipeline.yaml and 05.results/01.priors/priors.json.
# Inputs   : $PROJECT_ROOT (or explicit project_root argument); config files.
# Outputs  : Validated config context dict, Simulator factory and fixed-panel
#            metadata helper.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_config import load_simulator_config,
#            load_simulator, build_fixed_panel_metadata
# Notes    : Numeric defaults are read from pipeline.yaml, never duplicated.
# ============================================================================

from __future__ import annotations

import glob
import math
import os

from lib.simulator_common import (
    SimulatorError,
    load_json_strict,
    load_yaml_mapping,
    md5_file,
    project_path,
    relative_posix,
)

PROJECT_CONFIG_REL = os.path.join("00.topInfo", "01.config")
SIMULATOR_CHANNEL_ORDER = ("C>A", "C>T", "T>C", "T>G", "C>G", "T>A")
TUMOR_INFORMED_MAX_CLONES = 1
REQUIRED_PIPELINE_SECTIONS = (
    "project",
    "simulator",
    "chip",
    "error_channels",
    "overdispersion",
    "wbc_filter",
    "experiments",
)


def validate_pipeline_sections(pipeline):
    """Check that the pipeline mapping has the sections used by the simulator."""
    if not isinstance(pipeline, dict):
        raise SimulatorError("pipeline config must be a mapping")
    missing = [
        key for key in REQUIRED_PIPELINE_SECTIONS
        if not isinstance(pipeline.get(key), dict)
    ]
    if missing:
        raise SimulatorError(
            "pipeline.yaml missing required mapping sections: {}".format(
                ", ".join(missing)
            )
        )
    sim_cfg = pipeline["simulator"]
    for key in ("hge_per_ng", "default_input_ng", "conversion_efficiency", "clonality"):
        if key not in sim_cfg:
            raise SimulatorError("pipeline simulator missing key: {}".format(key))
    seed = pipeline["project"].get("seed")
    if not _is_int(seed) or seed < 0:
        raise SimulatorError("pipeline project.seed must be a nonnegative integer")
    modes = sim_cfg.get("tracking_modes")
    if not isinstance(modes, list) or not modes:
        raise SimulatorError("pipeline simulator.tracking_modes must be non-empty")
    for mode in modes:
        if mode not in ("tumor_informed", "fixed_panel"):
            raise SimulatorError("unsupported tracking mode in pipeline: {}".format(mode))
    return pipeline


def validate_prior_spectrum(priors):
    """Validate priors.json mutation_spectrum_6 and return ordered probabilities."""
    if not isinstance(priors, dict):
        raise SimulatorError("priors.json must be a JSON object")
    spectrum = priors.get("mutation_spectrum_6")
    if not isinstance(spectrum, dict):
        raise SimulatorError("priors.json lacks mutation_spectrum_6 mapping")
    values = []
    for channel in SIMULATOR_CHANNEL_ORDER:
        if channel not in spectrum:
            raise SimulatorError(
                "mutation_spectrum_6 missing channel: {}".format(channel)
            )
        value = spectrum[channel]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SimulatorError(
                "mutation_spectrum_6.{} must be numeric".format(channel)
            )
        value = float(value)
        if not math.isfinite(value) or value < 0.0:
            raise SimulatorError(
                "mutation_spectrum_6.{} must be finite and nonnegative".format(channel)
            )
        values.append(value)
    total = sum(values)
    if not math.isfinite(total) or total <= 0.0:
        raise SimulatorError("mutation_spectrum_6 must have positive finite sum")
    return [value / total for value in values]


def _is_int(value):
    """Return True for a plain Python/NumPy integer that is not a bool."""
    if isinstance(value, bool):
        return False
    return isinstance(value, int) or (
        hasattr(value, "item") and type(value).__name__.startswith("int")
    )


def _resolve_result_dirs(project_root, paths_cfg):
    """Resolve results/temp/stage directories declared in the paths config."""
    dirs = paths_cfg.get("dirs")
    stages = paths_cfg.get("stages")
    if not isinstance(dirs, dict) or not isinstance(stages, dict):
        raise SimulatorError("paths config lacks dirs or stages mapping")
    out = {}
    for key in ("results", "temp"):
        rel = dirs.get(key)
        if not isinstance(rel, str) or not rel or os.path.isabs(rel):
            raise SimulatorError("paths dirs.{} must be a relative path".format(key))
        out[key + "_rel"] = rel
        out[key + "_abs"] = project_path(project_root, rel)
    for key in ("00", "01", "02"):
        stage_name = stages.get(key)
        if not isinstance(stage_name, str) or not stage_name:
            raise SimulatorError("paths stages.{} is required".format(key))
        rel = os.path.join(out["results_rel"], stage_name)
        out["stage" + key + "_rel"] = rel
        out["stage" + key + "_abs"] = project_path(project_root, rel)
    for key in ("results_abs", "temp_abs", "stage01_abs", "stage02_abs"):
        if not os.path.isdir(out[key]):
            raise SimulatorError("required project directory missing: {}".format(key))
    return out


def _find_paths_file(project_root):
    """Locate the single paths_<host>.yaml (respecting PROJECT_HOST if set)."""
    config_dir = project_path(project_root, PROJECT_CONFIG_REL)
    host = os.environ.get("PROJECT_HOST", "").strip()
    if host:
        candidate = os.path.join(config_dir, "paths_{}.yaml".format(host))
        if not os.path.isfile(candidate):
            raise SimulatorError("missing paths file for PROJECT_HOST={}".format(host))
        return candidate
    candidates = sorted(glob.glob(os.path.join(config_dir, "paths_*.yaml")))
    if len(candidates) != 1:
        raise SimulatorError(
            "expected one paths_*.yaml in {}, found {}".format(
                PROJECT_CONFIG_REL, len(candidates)
            )
        )
    return candidates[0]


def _base_root(project_root):
    """Validate the project root argument or $PROJECT_ROOT environment value."""
    root = project_root if project_root is not None else os.environ.get("PROJECT_ROOT", "")
    root = str(root).strip()
    if not root:
        raise SimulatorError("PROJECT_ROOT is required to load simulator config")
    root_abs = os.path.abspath(root)
    if not os.path.isdir(root_abs):
        raise SimulatorError("project root directory not found: {}".format(root_abs))
    return root_abs


def load_simulator_config(project_root=None):
    """Load paths, pipeline and priors into one validated simulator context.

    Returns a dict with keys ``project_root``, ``paths``, ``pipeline``,
    ``priors``, resolved relative/absolute paths, md5 digests and stage result
    directories computed from ``paths_<host>.yaml``.
    """
    root = _base_root(project_root)
    paths_file = _find_paths_file(root)
    paths_cfg = load_yaml_mapping(paths_file, "paths config")
    config_section = paths_cfg.get("config")
    if not isinstance(config_section, dict):
        raise SimulatorError("paths config lacks config mapping")
    pipeline_rel = config_section.get("pipeline")
    if not isinstance(pipeline_rel, str) or not pipeline_rel:
        raise SimulatorError("paths config lacks config.pipeline")
    pipeline_file = project_path(root, pipeline_rel)
    pipeline = validate_pipeline_sections(load_yaml_mapping(pipeline_file, "pipeline config"))
    dirs = _resolve_result_dirs(root, paths_cfg)
    priors_rel = os.path.join(dirs["stage01_rel"], "priors.json")
    priors_file = project_path(root, priors_rel)
    priors = load_json_strict(priors_file, "priors.json")
    spectrum = validate_prior_spectrum(priors)
    return {
        "project_root": root,
        "paths": paths_cfg,
        "pipeline": pipeline,
        "priors": priors,
        "mutation_spectrum_6": spectrum,
        "paths_abs": paths_file,
        "paths_rel": relative_posix(paths_file, root),
        "paths_md5": md5_file(paths_file),
        "pipeline_abs": pipeline_file,
        "pipeline_rel": relative_posix(pipeline_file, root),
        "pipeline_md5": md5_file(pipeline_file),
        "priors_abs": priors_file,
        "priors_rel": relative_posix(priors_file, root),
        "priors_md5": md5_file(priors_file),
        **dirs,
    }


def load_simulator(project_root=None, seed=None):
    """Load project config and return a ready ``Simulator`` instance."""
    from lib.simulator_core import Simulator

    config = load_simulator_config(project_root)
    simulator = Simulator(config["pipeline"], config["priors"], seed=seed)
    return simulator


def build_fixed_panel_metadata(pipeline):
    """Build fixed-panel locus group metadata from pipeline experiments.exp2.

    Loci are assigned contiguous group blocks in the insertion order of
    ``experiments.exp2.gene_groups`` (myeloid_chip, chip_driver_overlap,
    lung_specific under the current config). Counts are read from config.
    """
    exp2 = pipeline.get("experiments", {}).get("exp2")
    if not isinstance(exp2, dict):
        raise SimulatorError("pipeline lacks experiments.exp2 mapping")
    panel_k = exp2.get("panel_K")
    if not _is_int(panel_k) or panel_k <= 0:
        raise SimulatorError("experiments.exp2.panel_K must be a positive integer")
    groups = exp2.get("gene_groups")
    if not isinstance(groups, dict) or not groups:
        raise SimulatorError("experiments.exp2.gene_groups must be a non-empty mapping")
    labels = []
    group_sizes = {}
    group_indices = {}
    cursor = 0
    for group_name, count in groups.items():
        if not _is_int(count) or count <= 0:
            raise SimulatorError(
                "gene_groups.{} must be a positive integer".format(group_name)
            )
        indices = list(range(cursor, cursor + count))
        group_sizes[str(group_name)] = int(count)
        group_indices[str(group_name)] = indices
        labels.extend([str(group_name)] * count)
        cursor += count
    if cursor != panel_k:
        raise SimulatorError(
            "gene_groups sum {} does not equal panel_K {}".format(cursor, panel_k)
        )
    n_groups = len(group_sizes)
    equal_group_weights = []
    for index in range(panel_k):
        label = labels[index]
        size = group_sizes[label]
        equal_group_weights.append((1.0 / float(n_groups)) / float(size))
    total_weight = sum(equal_group_weights)
    equal_group_weights = [value / total_weight for value in equal_group_weights]
    example_genes = {
        "myeloid_genes": list(exp2.get("myeloid_genes", [])),
        "overlap_genes": list(exp2.get("overlap_genes", [])),
        "lung_specific_examples": list(exp2.get("lung_specific_examples", [])),
    }
    return {
        "schema_version": "1.0",
        "K": int(panel_k),
        "group_sizes": group_sizes,
        "group_indices": group_indices,
        "labels": labels,
        "n_groups": n_groups,
        "uniform_locus_weights": [1.0 / float(panel_k)] * int(panel_k),
        "equal_group_locus_weights": equal_group_weights,
        "example_genes": example_genes,
    }
