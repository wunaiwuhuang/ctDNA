#!/usr/bin/env python3
# ============================================================================
# File     : features.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Stable public facade for 04.features_ml feature engineering:
#            B8/A12 names, compute_b8/compute_a12, reusable feature function
#            factories with cached statistical callers and FeatureMLError.
# Inputs   : observation dicts (D,n,e_hat,c,keep) and pipeline/kappa config.
# Outputs  : float64 B8 (S,8) / A12 (S,12) feature matrices.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.features import B8_NAMES, compute_b8, make_b8_feature_fn
#            fn = make_b8_feature_fn(kappa=None)
#            features = fn(obs)   # (S,8), observation-layer fields only
# Notes    : Features never read truth keys; raw locus columns are never
#            passed to M4 models (only B8 via feature_fn + MLCaller).
# ============================================================================

from __future__ import annotations

from lib.features_a12 import compute_a12, compute_a12_from_canonical
from lib.features_b8 import compute_b8, compute_b8_from_canonical
from lib.features_common import (
    A12_NAMES,
    B8_NAMES,
    FeatureMLError,
    build_feature_callers,
    canonicalize_obs,
    resolve_feature_kappa,
    resolve_target_fpr,
    validate_pipeline_feature_contract,
)
from lib.features_config import load_feature_ml_config


class FeatureExtractor:
    """Reusable observation-only B8/A12 feature callable with cached callers."""

    def __init__(
        self,
        feature_set="b8",
        pipeline=None,
        kappa=None,
        target_fpr=None,
        callers=None,
    ):
        """Resolve pipeline/kappa/target_fpr and cache statistical callers."""
        if feature_set not in ("b8", "a12"):
            raise FeatureMLError(
                "feature_set must be 'b8' or 'a12', got {!r}".format(feature_set)
            )
        if pipeline is None:
            pipeline = load_feature_ml_config()["pipeline"]
        validate_pipeline_feature_contract(pipeline)
        self.pipeline = pipeline
        self.feature_set = str(feature_set)
        self.target_fpr = resolve_target_fpr(pipeline, target_fpr)
        self.kappa = resolve_feature_kappa(kappa)
        self.callers = build_feature_callers(pipeline, self.kappa, callers=callers)
        if self.feature_set == "b8":
            self.feature_names = list(B8_NAMES)
        else:
            self.feature_names = list(A12_NAMES)
        self.n_features = len(self.feature_names)

    def __call__(self, obs):
        """Compute B8/A12 feature matrix using only the five observation keys."""
        canonical = canonicalize_obs(obs)
        if self.feature_set == "b8":
            return compute_b8_from_canonical(
                canonical, self.callers, self.target_fpr
            )
        return compute_a12_from_canonical(canonical, self.callers, self.target_fpr)


def make_b8_feature_fn(pipeline=None, kappa=None, target_fpr=None, callers=None):
    """Return a reusable callable obs -> B8 ``(S,8)`` float64 feature matrix.

    Caller instances are cached inside the returned FeatureExtractor. Default
    ``kappa=None`` means clean/Binomial M3b; pass the scenario kappa (e.g.
    pipeline overdispersion complex/mild) explicitly for OOD scenarios.
    """
    return FeatureExtractor(
        feature_set="b8",
        pipeline=pipeline,
        kappa=kappa,
        target_fpr=target_fpr,
        callers=callers,
    )


def make_a12_feature_fn(pipeline=None, kappa=None, target_fpr=None, callers=None):
    """Return reusable callable obs -> A12 ``(S,12)`` sensitivity features."""
    return FeatureExtractor(
        feature_set="a12",
        pipeline=pipeline,
        kappa=kappa,
        target_fpr=target_fpr,
        callers=callers,
    )


__all__ = [
    "A12_NAMES",
    "B8_NAMES",
    "FeatureMLError",
    "FeatureExtractor",
    "compute_b8",
    "compute_a12",
    "make_b8_feature_fn",
    "make_a12_feature_fn",
]
