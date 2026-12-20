#!/usr/bin/env python3
# File     : exp1_models.py
# Stage    : 06.exp1_benchmark (stage-local non-shared helper)
# Purpose  : Build the unified 8-model caller suite for one scenario kappa,
#            sharing one B8 feature extraction between M4a and M4b per batch
#            while keeping caller scores equivalent to direct caller output.
# Inputs   : pipeline mapping, scenario kappa (None clean / 4.0 complex),
#            project_root, observation dicts (five keys), null cohorts.
# Outputs  : Model suite object with score_all/calibrate_only/calibrate_test.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_models import build_model_suite
# Notes    : Shared lib/callers and lib/ml are used unchanged; the cache only
#            wraps the MLCaller feature_fn returned by load_trained_m4_callers.
# ============================================================================

from __future__ import annotations

import numpy as np

from lib.callers import (
    MODEL_IDS,
    STATISTICAL_MODEL_IDS,
    THRESHOLD_RULE_DESCRIPTION,
    build_statistical_caller,
    fit_threshold_from_scores,
)
from lib.evaluation import evaluate_calibration_and_test
from lib.features import make_b8_feature_fn
from lib.ml import load_trained_m4_callers
from exp1_common import StageError

OBS_KEYS = ("D", "n", "e_hat", "c", "keep")
CAL_FPR_TOLERANCE = 1e-12
DEFAULT_CACHE_ENTRIES = 4
M3_BATCH_SIZE = 16


class SharedFeatureCache:
    """LRU-like cache around a B8 feature function keyed by obs array ids.

    MLCaller validates obs into a new dict holding the same underlying array
    objects, so two consecutive MLCaller.score calls on the same obs batch
    share one B8 extraction. Stored values are feature matrices only.
    """

    def __init__(self, base_fn, max_entries=DEFAULT_CACHE_ENTRIES):
        """Wrap a callable obs -> feature matrix with a small cache."""
        if not callable(base_fn):
            raise StageError("feature_fn must be callable")
        if isinstance(max_entries, bool) or not isinstance(max_entries, int):
            raise StageError("max_entries must be an integer")
        if max_entries < 1:
            raise StageError("max_entries must be >= 1")
        self.base_fn = base_fn
        self.max_entries = int(max_entries)
        self._cache = {}
        self.calls = 0
        self.hits = 0
        self.misses = 0

    @staticmethod
    def _key(obs):
        """Build an identity key from the five validated obs array objects."""
        try:
            return tuple(id(obs[name]) for name in OBS_KEYS)
        except KeyError as exc:
            raise StageError("obs missing key for feature cache: {}".format(exc))

    def __call__(self, obs):
        """Return cached feature matrix or compute and store a new entry."""
        key = self._key(obs)
        self.calls += 1
        if key in self._cache:
            self.hits += 1
            return self._cache[key]
        value = self.base_fn(obs)
        self.misses += 1
        if len(self._cache) >= self.max_entries:
            oldest = next(iter(self._cache))
            del self._cache[oldest]
        self._cache[key] = value
        return value

    def clear(self):
        """Drop cached feature matrices (keeps counters)."""
        self._cache.clear()

    def stats(self):
        """Return cache call/hit/miss counters."""
        return {
            "calls": int(self.calls),
            "hits": int(self.hits),
            "misses": int(self.misses),
            "max_entries": int(self.max_entries),
            "entries": len(self._cache),
        }


def build_model_suite(pipeline, kappa, project_root=None):
    """Build statistical + M4a/M4b callers for a scenario kappa value.

    M3b uses the explicit scenario kappa (None clean/binomial, 4.0 complex);
    remaining statistical callers use pipeline defaults. M4 callers come from
    load_trained_m4_callers(kappa=kappa) and share one cached B8 feature_fn.
    """
    callers = {}
    for model_id in STATISTICAL_MODEL_IDS:
        if model_id == "M3b":
            callers[model_id] = build_statistical_caller(
                "M3b", kappa=kappa, batch_size=M3_BATCH_SIZE
            )
        elif model_id in ("M3a", "M3c"):
            callers[model_id] = build_statistical_caller(
                model_id, batch_size=M3_BATCH_SIZE
            )
        else:
            callers[model_id] = build_statistical_caller(model_id)
    m4_callers = load_trained_m4_callers(
        project_root=project_root, pipeline=pipeline, kappa=kappa
    )
    for key in ("M4a", "M4b"):
        if key not in m4_callers:
            raise StageError("load_trained_m4_callers missing {}".format(key))
    if m4_callers["M4a"].feature_fn is not m4_callers["M4b"].feature_fn:
        raise StageError("M4a/M4b do not share the same feature_fn instance")
    feature_callers = {
        model_id: callers[model_id]
        for model_id in ("M1b", "M2", "M3a", "M3b", "M3c")
    }
    base_fn = make_b8_feature_fn(
        pipeline=pipeline, kappa=kappa, callers=feature_callers
    )
    cache = SharedFeatureCache(base_fn)
    m4_callers["M4a"].feature_fn = cache
    m4_callers["M4b"].feature_fn = cache
    for model_id in ("M4a", "M4b"):
        callers[model_id] = m4_callers[model_id]
    ordered = {model_id: callers[model_id] for model_id in MODEL_IDS}
    return Exp1ModelSuite(ordered, cache, kappa)


class Exp1ModelSuite:
    """Unified 8-model caller suite bound to one scenario kappa."""

    def __init__(self, callers, feature_cache, kappa):
        """Store ordered callers and feature cache."""
        self.callers = callers
        self.feature_cache = feature_cache
        self.kappa = kappa

    def score_all(self, obs):
        """Score one obs batch with all 8 models; returns {model: scores}."""
        return {
            model_id: self.callers[model_id].score(obs)
            for model_id in MODEL_IDS
        }

    def calibrate_only(self, cal_obs, target_fpr):
        """Fit thresholds on calibration null obs using the 03 rule.

        Returns per-model threshold/calibration counts and rule provenance.
        Used by Exp1B where no independent test null FPR is required.
        """
        out = {}
        for model_id in MODEL_IDS:
            caller = self.callers[model_id]
            scores = caller.score(cal_obs)
            n_cal = int(np.asarray(scores).shape[0])
            threshold = float(
                caller.fit_threshold_from_scores(scores, target_fpr)
            )
            reference = float(fit_threshold_from_scores(scores, target_fpr))
            if threshold != reference:
                raise StageError(
                    "{} threshold differs from canonical rule".format(model_id)
                )
            cal_fp = int(np.sum(np.asarray(scores) > threshold))
            cal_fpr = float(cal_fp) / float(n_cal)
            if cal_fpr > float(target_fpr) + CAL_FPR_TOLERANCE:
                raise StageError(
                    "{} calibration FPR {} exceeds target {}".format(
                        model_id, cal_fpr, target_fpr
                    )
                )
            out[model_id] = {
                "threshold": threshold,
                "n_cal": n_cal,
                "cal_fp": cal_fp,
                "cal_fpr": cal_fpr,
                "threshold_rule": THRESHOLD_RULE_DESCRIPTION,
                "threshold_recomputed_from_cal_scores": True,
                "calibration_leq_target": True,
                "target_fpr": float(target_fpr),
            }
        return out

    def calibrate_and_test(self, cal_obs, test_obs, target_fpr, band,
                           project_root=None):
        """Run independent calibration + test FPR helper for all 8 models."""
        out = {}
        for model_id in MODEL_IDS:
            result = evaluate_calibration_and_test(
                self.callers[model_id],
                cal_obs,
                test_obs,
                target_fpr=target_fpr,
                validation_band=band,
                project_root=project_root,
            )
            out[model_id] = result
        return out

    def score_stats(self):
        """Return feature cache statistics for run metadata."""
        return self.feature_cache.stats()
