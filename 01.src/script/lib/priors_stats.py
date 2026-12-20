#!/usr/bin/env python3
# ============================================================================
# File     : priors_stats.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Quantile, summary, hashing, strict-JSON and atomic-write helpers
#            for 01.priors extraction and validation.
# Inputs   : In-memory numeric sequences / JSON payloads / project paths.
# Outputs  : Scalars, md5 digests, strict JSON files and artifacts.txt.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.priors_stats import ... (inside 01.priors scripts)
# Notes    : Python 3.6.8 compatible; standard library only.
# ============================================================================

from __future__ import print_function

import hashlib
import json
import math
import os
import tempfile

from lib.priors_common import PriorsError


def sorted_quantile(sorted_values, prob):
    """Linear-interpolated quantile at p*(n-1) (numpy default / type 7)."""
    if not sorted_values:
        raise PriorsError("cannot compute quantile of empty sequence")
    if prob < 0.0 or prob > 1.0:
        raise PriorsError("quantile probability out of range: {}".format(prob))
    count = len(sorted_values)
    if count == 1:
        return float(sorted_values[0])
    position = prob * (count - 1)
    lower = int(math.floor(position))
    upper = min(lower + 1, count - 1)
    fraction = position - lower
    low_value = float(sorted_values[lower])
    high_value = float(sorted_values[upper])
    return low_value + (high_value - low_value) * fraction


def mean(values):
    """Return the arithmetic mean of a non-empty numeric sequence."""
    if not values:
        raise PriorsError("cannot compute mean of empty sequence")
    return sum(float(value) for value in values) / float(len(values))


def sample_sd(values):
    """Return the n-1 sample standard deviation, or None if fewer than 2 values."""
    count = len(values)
    if count < 2:
        return None
    avg = mean(values)
    squared = sum((float(value) - avg) ** 2 for value in values)
    return math.sqrt(squared / float(count - 1))


def sample_skewness(values):
    """Return the bias-corrected sample skewness G1 for a numeric sequence."""
    count = len(values)
    if count < 3:
        raise PriorsError("sample skewness requires at least 3 values")
    sd = sample_sd(values)
    if sd is None or sd <= 0.0:
        raise PriorsError("sample skewness requires positive variance")
    avg = mean(values)
    cubed = sum(((float(value) - avg) / sd) ** 3 for value in values)
    factor = float(count) / float((count - 1) * (count - 2))
    return factor * cubed


def md5_file(path, chunk_size=1048576):
    """Compute the md5 digest of a file using chunked reads."""
    digest = hashlib.md5()
    try:
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(chunk_size)
                if not chunk:
                    break
                digest.update(chunk)
    except OSError as exc:
        raise PriorsError("failed to hash {}: {}".format(path, exc))
    return digest.hexdigest()


def find_nonfinite(obj, path="$"):
    """Recursively list JSON paths whose float values are NaN or Inf."""
    bad = []
    if isinstance(obj, float):
        if not math.isfinite(obj):
            bad.append(path)
    elif isinstance(obj, dict):
        for key, value in obj.items():
            bad.extend(find_nonfinite(value, "{}.{}".format(path, key)))
    elif isinstance(obj, (list, tuple)):
        for idx, value in enumerate(obj):
            bad.extend(find_nonfinite(value, "{}[{}]".format(path, idx)))
    return bad


def atomic_write_json(target_path, payload, temp_dir):
    """Atomically write strict JSON via a temp file in temp_dir and os.replace."""
    if not os.path.isdir(temp_dir):
        raise PriorsError("temp directory not found: {}".format(temp_dir))
    target_dir = os.path.dirname(os.path.abspath(target_path))
    if not os.path.isdir(target_dir):
        raise PriorsError("target directory not found: {}".format(target_dir))
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(
            prefix=".priors_tmp_", suffix=".json", dir=temp_dir
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, allow_nan=False, indent=2)
            handle.write("\n")
        os.replace(tmp_path, target_path)
        tmp_path = None
    except (OSError, TypeError, ValueError) as exc:
        raise PriorsError(
            "failed to atomically write {}: {}".format(target_path, exc)
        )
    finally:
        if tmp_path is not None and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def write_artifacts(run_dir, rel_paths):
    """Write project-relative artifact paths to $RUN/artifacts.txt."""
    if not os.path.isdir(run_dir):
        raise PriorsError("run directory not found: {}".format(run_dir))
    lines = list(rel_paths)
    if not lines:
        raise PriorsError("artifact list must not be empty")
    for rel in lines:
        if not isinstance(rel, str) or not rel or os.path.isabs(rel):
            raise PriorsError("artifact path must be relative: {}".format(rel))
    target = os.path.join(run_dir, "artifacts.txt")
    try:
        with open(target, "w", encoding="utf-8") as handle:
            for rel in lines:
                handle.write(rel + "\n")
    except OSError as exc:
        raise PriorsError("failed to write artifacts.txt: {}".format(exc))
