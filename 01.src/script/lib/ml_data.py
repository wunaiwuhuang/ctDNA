#!/usr/bin/env python3
# ============================================================================
# File     : ml_data.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Seed derivation, documented OOD training/scenario definitions,
#            training cohort simulation (labels from training truth only) and
#            independent evaluation-batch simulation for 04.features_ml.
# Inputs   : feature/ml config context and lib.simulator.Simulator.
# Outputs  : In-memory obs/labels/meta summaries or FeatureMLError.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.ml_data import derive_feature_ml_seeds, simulate_training
# Notes    : Documented OOD training design: tumor_informed, K=16, 30 ng,
#            SSCS, mild kappa=10, CHIP prevalence 0.5*complex (=4.375%),
#            1 clone/sample, VAF exp1, no WBC filtering (lightest depth=0);
#            positives TF~log-uniform in [1e-6, 1e-2]. Calibration/tests
#            use complex kappa=4, CHIP 8.75%, WBC 300x.
# ============================================================================

from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

from lib.features_common import FeatureMLError
from lib.features_config import parse_ml_params
from lib.simulator_params import is_number

SEED_OFFSETS = {
    "training_null": 4001,
    "training_positive": 4002,
    "calibration_null": 4003,
    "test_null": 4011,
    "sanity_null": 4005,
    "sanity_positive": 4006,
    "permutation_test": 4007,
    "contract_sample": 4008,
    "verification_smoke": 4009,
    "training_tf_draw": 4010,
}
TRAINING_CHIP_PREVALENCE_FACTOR = 0.5
TRAINING_TF_RANGE = (1e-6, 1e-2)
TRAINING_REGIME = "mild"
TRAINING_TRACKING_MODE = "tumor_informed"
TRAINING_MAX_CLONES = 1


def derive_feature_ml_seeds(project_seed):
    """Derive distinct 04.features_ml seeds as project.seed + SEED_OFFSETS."""
    if isinstance(project_seed, bool) or not isinstance(
        project_seed, (int, np.integer)
    ):
        raise FeatureMLError("project_seed must be a nonnegative integer")
    base = int(project_seed)
    if base < 0:
        raise FeatureMLError("project_seed must be a nonnegative integer")
    table = {key: base + offset for key, offset in SEED_OFFSETS.items()}
    if len(set(table.values())) != len(table):
        raise FeatureMLError("derived feature/ml seeds are not distinct")
    return table


def resolve_core_setting(pipeline):
    """Read exp1 core K/UMI and simulator default input_ng from pipeline."""
    exp1 = pipeline.get("experiments", {}).get("exp1", {})
    core = exp1.get("core") if isinstance(exp1, Mapping) else None
    if not isinstance(core, Mapping):
        raise FeatureMLError("pipeline lacks experiments.exp1.core mapping")
    for key in ("K", "umi_mode"):
        if key not in core:
            raise FeatureMLError("experiments.exp1.core missing {}".format(key))
    sim_cfg = pipeline.get("simulator")
    if not isinstance(sim_cfg, Mapping) or "default_input_ng" not in sim_cfg:
        raise FeatureMLError("pipeline simulator.default_input_ng missing")
    k_value = core["K"]
    if isinstance(k_value, bool) or not isinstance(k_value, (int, np.integer)):
        raise FeatureMLError("experiments.exp1.core.K must be an integer")
    if int(k_value) <= 0:
        raise FeatureMLError("experiments.exp1.core.K must be positive")
    input_ng = float(sim_cfg["default_input_ng"])
    if not math.isfinite(input_ng) or input_ng <= 0.0:
        raise FeatureMLError("simulator.default_input_ng must be finite > 0")
    return {
        "K": int(k_value),
        "input_ng": input_ng,
        "umi_mode": str(core["umi_mode"]),
        "tracking_mode": TRAINING_TRACKING_MODE,
    }


def resolve_wbc_depths(pipeline):
    """Return (training_depth, evaluation_depth) from mechanistic_depths.

    Training uses the lightest depth (configured 0 = no WBC filtering);
    complex evaluation uses the smallest positive configured depth (300).
    """
    wbc_cfg = pipeline.get("wbc_filter")
    depths = wbc_cfg.get("mechanistic_depths") if isinstance(wbc_cfg, Mapping) else None
    if not isinstance(depths, list) or not depths:
        raise FeatureMLError("pipeline lacks wbc_filter.mechanistic_depths")
    parsed = []
    for value in depths:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise FeatureMLError("mechanistic_depths must be integers")
        if int(value) < 0:
            raise FeatureMLError("mechanistic_depths must be nonnegative")
        parsed.append(int(value))
    positive = sorted(value for value in parsed if value > 0)
    if not positive:
        raise FeatureMLError("mechanistic_depths needs at least one positive depth")
    return min(parsed), positive[0]


def _positive_real(value, label):
    if not is_number(value) or not math.isfinite(float(value)) or float(value) <= 0.0:
        raise FeatureMLError("{} must be a positive finite number".format(label))
    return float(value)


def training_design(pipeline):
    """Build documented mild/light OOD training scenario from pipeline."""
    ml_params = parse_ml_params(pipeline)
    if not ml_params["ood_shift"]:
        raise FeatureMLError("ml.ood_shift must be true for the OOD train design")
    core = resolve_core_setting(pipeline)
    train_wbc, _ = resolve_wbc_depths(pipeline)
    chip = pipeline.get("chip")
    overdispersion = pipeline.get("overdispersion")
    if not isinstance(chip, Mapping) or not isinstance(overdispersion, Mapping):
        raise FeatureMLError("pipeline chip/overdispersion mapping missing")
    for key in ("exp1_complex_sample_prevalence", "vaf_range_exp1"):
        if key not in chip:
            raise FeatureMLError("pipeline chip missing {}".format(key))
    prevalence = float(chip["exp1_complex_sample_prevalence"])
    if not math.isfinite(prevalence) or prevalence < 0.0 or prevalence > 1.0:
        raise FeatureMLError("chip.exp1_complex_sample_prevalence invalid")
    mild_kappa = _positive_real(
        overdispersion.get("mild"), "overdispersion.mild"
    )
    vaf_range = [float(x) for x in chip["vaf_range_exp1"]]
    return {
        "tracking_mode": core["tracking_mode"],
        "K": core["K"],
        "input_ng": core["input_ng"],
        "umi_mode": core["umi_mode"],
        "regime": TRAINING_REGIME,
        "kappa": mild_kappa,
        "chip_sample_prevalence": (
            TRAINING_CHIP_PREVALENCE_FACTOR * prevalence
        ),
        "chip_max_clones_per_sample": int(TRAINING_MAX_CLONES),
        "chip_vaf_range": vaf_range,
        "wbc_depth": int(train_wbc),
        "tf_null": 0.0,
        "tf_positive_range": [float(TRAINING_TF_RANGE[0]), float(TRAINING_TF_RANGE[1])],
        "tf_positive_distribution": "log_uniform",
        "n_train": ml_params["n_train"],
        "n_train_null": ml_params["n_train_null"],
        "n_train_positive": ml_params["n_train_positive"],
        "label_source": "training simulator truth.tf > 0 only",
        "features_from_obs_only": True,
        "design_note": (
            "light OOD training: mild kappa=10 and half complex CHIP "
            "prevalence without WBC filtering; evaluation uses complex "
            "kappa=4 with full CHIP prevalence and WBC 300x"
        ),
    }


def evaluation_ood_scenario(pipeline):
    """Build complex OOD calibration/test/sanity scenario from pipeline."""
    core = resolve_core_setting(pipeline)
    _, eval_wbc = resolve_wbc_depths(pipeline)
    chip = pipeline.get("chip")
    overdispersion = pipeline.get("overdispersion")
    if not isinstance(chip, Mapping) or not isinstance(overdispersion, Mapping):
        raise FeatureMLError("pipeline chip/overdispersion mapping missing")
    kappa = _positive_real(overdispersion.get("complex"), "overdispersion.complex")
    prevalence = float(chip["exp1_complex_sample_prevalence"])
    return {
        "tracking_mode": core["tracking_mode"],
        "K": core["K"],
        "input_ng": core["input_ng"],
        "umi_mode": core["umi_mode"],
        "regime": "complex",
        "kappa": kappa,
        "chip_sample_prevalence": prevalence,
        "chip_max_clones_per_sample": int(TRAINING_MAX_CLONES),
        "chip_vaf_range": [float(x) for x in chip["vaf_range_exp1"]],
        "wbc_depth": int(eval_wbc),
        "tf_null": 0.0,
        "description": (
            "OOD complex cohort: kappa=4, CHIP prevalence=8.75%, WBC 300x"
        ),
    }


def meta_summary(meta):
    """Extract compact JSON-safe scenario fields from simulator meta."""
    return {
        "seed": int(meta["seed"]),
        "n_samples": int(meta["n_samples"]),
        "K": int(meta["K"]),
        "tracking_mode": meta["tracking_mode"],
        "regime": meta["regime"],
        "umi_mode": meta["umi_mode"],
        "input_ng": float(meta["input_ng"]),
        "overdispersion_kappa": (
            None if meta["overdispersion_kappa"] is None
            else float(meta["overdispersion_kappa"])
        ),
        "chip_sample_prevalence": float(meta["chip"]["sample_prevalence"]),
        "chip_max_clones_per_sample": int(
            meta["chip"]["max_clones_per_sample"]
        ),
        "chip_vaf_range": [
            float(x) for x in meta["chip"]["vaf_range"]
        ],
        "wbc_depth": int(meta["wbc"]["wbc_depth"]),
        "wbc_mode": meta["wbc"]["wbc_mode"],
        "tf_summary": dict(meta["tf"]) if isinstance(meta["tf"], Mapping) else meta["tf"],
    }


def _simulate_and_summarize(simulator, **kwargs):
    """Run simulator, retain obs only and record meta/truth key summaries."""
    result = simulator.simulate(**kwargs)
    obs = result["obs"]
    truth = result["truth"]
    truth_tf = truth["tf"]
    summary = {
        "obs": obs,
        "obs_keys": sorted(obs.keys()),
        "truth_keys": sorted(truth.keys()),
        "meta_summary": meta_summary(result["meta"]),
        "truth_tf_positive": int(np.count_nonzero(truth_tf > 0.0)),
        "truth_tf_negative": int(np.count_nonzero(truth_tf <= 0.0)),
        "truth_tf_min": float(np.min(truth_tf)),
        "truth_tf_max": float(np.max(truth_tf)),
        "truth_tf_positive_flags": (truth_tf > 0.0).astype(np.int64),
    }
    return summary


def simulate_training_cohorts(simulator, pipeline, seeds):
    """Simulate 10k null + 10k positive training samples under OOD design.

    Labels are derived exclusively from the training simulator truth ``tf``
    (``truth.tf > 0``). Features are later computed from obs only.
    """
    design = training_design(pipeline)
    params = dict(
        K=design["K"],
        input_ng=design["input_ng"],
        umi_mode=design["umi_mode"],
        tracking_mode=design["tracking_mode"],
        regime=design["regime"],
        chip_sample_prevalence=design["chip_sample_prevalence"],
        chip_max_clones_per_sample=design["chip_max_clones_per_sample"],
        chip_vaf_range=list(design["chip_vaf_range"]),
        wbc_depth=design["wbc_depth"],
    )
    null_res = _simulate_and_summarize(
        simulator,
        n_samples=design["n_train_null"],
        tf=design["tf_null"],
        seed=seeds["training_null"],
        **params
    )
    rng = np.random.default_rng(seeds["training_tf_draw"])
    low, high = design["tf_positive_range"]
    tf_vec = 10.0 ** rng.uniform(
        math.log10(low), math.log10(high), size=design["n_train_positive"]
    )
    pos_res = _simulate_and_summarize(
        simulator,
        n_samples=design["n_train_positive"],
        tf=tf_vec,
        seed=seeds["training_positive"],
        **params
    )
    y_null = null_res["truth_tf_positive_flags"]
    y_pos = pos_res["truth_tf_positive_flags"]
    if null_res["truth_tf_positive"] != 0 or null_res["truth_tf_negative"] != design["n_train_null"]:
        raise FeatureMLError("training null truth.tf is not all zero")
    if pos_res["truth_tf_positive"] != design["n_train_positive"] or pos_res["truth_tf_negative"] != 0:
        raise FeatureMLError("training positive truth.tf is not all positive")
    if int(np.sum(y_null == 0)) != design["n_train_null"] or int(np.sum(y_pos == 1)) != design["n_train_positive"]:
        raise FeatureMLError("training labels from truth.tf exceed expected counts")
    obs_null, obs_pos = null_res["obs"], pos_res["obs"]
    if sorted(obs_null.keys()) != ["D", "c", "e_hat", "keep", "n"]:
        raise FeatureMLError("training null obs keys are not strict five keys")
    if sorted(obs_pos.keys()) != ["D", "c", "e_hat", "keep", "n"]:
        raise FeatureMLError("training positive obs keys are not strict five keys")
    obs = {
        key: np.concatenate((obs_null[key], obs_pos[key]), axis=0)
        for key in ("D", "n", "e_hat", "c", "keep")
    }
    y = np.concatenate((y_null, y_pos))
    info = {
        "design": design,
        "seeds": {key: int(value) for key, value in seeds.items()},
        "label_counts": {
            "negative": int(np.count_nonzero(y == 0)),
            "positive": int(np.count_nonzero(y == 1)),
            "total": int(y.shape[0]),
        },
        "tf_positive_drawn": {
            "min": float(np.min(tf_vec)),
            "max": float(np.max(tf_vec)),
            "mean": float(np.mean(tf_vec)),
            "n": int(tf_vec.size),
            "distribution": design["tf_positive_distribution"],
            "range": list(design["tf_positive_range"]),
        },
        "training_meta_null": null_res["meta_summary"],
        "training_meta_positive": pos_res["meta_summary"],
        "truth_keys": null_res["truth_keys"],
    }
    return obs, y, info


def simulate_complex_batch(simulator, pipeline, n_samples, seed, tf=0.0):
    """Simulate an independent complex OOD batch with default pipeline CHIP."""
    scenario = evaluation_ood_scenario(pipeline)
    return _simulate_and_summarize(
        simulator,
        n_samples=int(n_samples),
        K=scenario["K"],
        tf=tf,
        seed=int(seed),
        input_ng=scenario["input_ng"],
        umi_mode=scenario["umi_mode"],
        tracking_mode=scenario["tracking_mode"],
        regime=scenario["regime"],
        wbc_depth=scenario["wbc_depth"],
    )


def simulate_clean_batch(simulator, pipeline, n_samples, seed, tf=0.0):
    """Simulate an independent clean batch (no CHIP, no overdispersion)."""
    core = resolve_core_setting(pipeline)
    train_wbc, _ = resolve_wbc_depths(pipeline)
    return _simulate_and_summarize(
        simulator,
        n_samples=int(n_samples),
        K=core["K"],
        tf=tf,
        seed=int(seed),
        input_ng=core["input_ng"],
        umi_mode=core["umi_mode"],
        tracking_mode=core["tracking_mode"],
        regime="clean",
        wbc_depth=train_wbc,
    )
