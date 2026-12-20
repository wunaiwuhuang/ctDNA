#!/usr/bin/env python3
# ============================================================================
# File     : simulator_common.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Shared error type, path, YAML/JSON IO and artifact helpers for
#            the 02.simulator stage and downstream consumer scripts.
# Inputs   : $PROJECT_ROOT, $RUN, project-relative paths and JSON payloads.
# Outputs  : Validated paths, md5 digests, strict atomic JSON files and
#            $RUN/artifacts.txt entries.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.simulator_common import ...
# Notes    : Standard library only; writes stay inside the project root.
# ============================================================================

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile

from pathlib import Path


class SimulatorError(RuntimeError):
    """Project exception raised when simulator input or validation fails."""


def iso_utc_now():
    """Return the current UTC time as an ISO-8601 string ending in Z."""
    import datetime

    stamp = datetime.datetime.now(datetime.timezone.utc)
    return stamp.strftime("%Y-%m-%dT%H:%M:%SZ")


def require_env_dir(name):
    """Return an existing absolute directory from a required env variable."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise SimulatorError(
            "environment variable {} is required; run via run_wrapper.sh".format(name)
        )
    if not os.path.isdir(value):
        raise SimulatorError(
            "environment variable {} is not a directory: {}".format(name, value)
        )
    return os.path.abspath(value)


def project_path(project_root, rel_path):
    """Resolve a project-relative path and reject absolute or escaping paths."""
    if not isinstance(rel_path, str) or not rel_path:
        raise SimulatorError("project-relative path must be a non-empty string")
    if os.path.isabs(rel_path):
        raise SimulatorError("absolute path is not allowed: {}".format(rel_path))
    root_abs = os.path.abspath(project_root)
    abs_path = os.path.abspath(os.path.join(root_abs, rel_path))
    if abs_path != root_abs and not abs_path.startswith(root_abs + os.sep):
        raise SimulatorError("path escapes project root: {}".format(rel_path))
    return abs_path


def relative_posix(path, project_root):
    """Return a project-relative POSIX-style path for records and artifacts."""
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(project_root))
    return rel.replace(os.sep, "/")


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
        raise SimulatorError("failed to hash {}: {}".format(path, exc))
    return digest.hexdigest()


def load_yaml_mapping(path, label):
    """Load a YAML file and require a top-level mapping."""
    import yaml

    if not os.path.isfile(path):
        raise SimulatorError("{} file not found: {}".format(label, path))
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
    except (OSError, yaml.YAMLError) as exc:
        raise SimulatorError("failed to read {}: {}".format(label, exc))
    if not isinstance(data, dict):
        raise SimulatorError("{} is not a YAML mapping: {}".format(label, path))
    return data


def reject_json_constant(value):
    """Reject NaN/Infinity JSON constants during strict parsing."""
    raise ValueError("non-finite JSON constant: {}".format(value))


def load_json_strict(path, label):
    """Read and strictly parse a JSON object, rejecting NaN/Infinity."""
    if not os.path.isfile(path):
        raise SimulatorError("{} not found: {}".format(label, path))
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
        data = json.loads(text, parse_constant=reject_json_constant)
    except (OSError, ValueError) as exc:
        raise SimulatorError("failed strict JSON parse of {}: {}".format(label, exc))
    if not isinstance(data, dict):
        raise SimulatorError("{} root is not a JSON object".format(label))
    return data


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


def to_builtin(obj):
    """Recursively convert numpy scalars/arrays into plain JSON-safe values."""
    if isinstance(obj, dict):
        return {str(key): to_builtin(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_builtin(value) for value in obj]
    if hasattr(obj, "tolist") and not isinstance(obj, (str, bytes)):
        try:
            return to_builtin(obj.tolist())
        except (TypeError, ValueError):
            pass
    if hasattr(obj, "item") and callable(obj.item):
        try:
            return to_builtin(obj.item())
        except (TypeError, ValueError):
            pass
    if isinstance(obj, Path):
        return str(obj)
    return obj


def atomic_write_json(target_path, payload, temp_dir):
    """Atomically write strict JSON via a temp file in temp_dir and os.replace."""
    if not os.path.isdir(temp_dir):
        raise SimulatorError("temp directory not found: {}".format(temp_dir))
    target_dir = os.path.dirname(os.path.abspath(target_path))
    if not os.path.isdir(target_dir):
        raise SimulatorError("target directory not found: {}".format(target_dir))
    bad = find_nonfinite(payload)
    if bad:
        raise SimulatorError(
            "refusing to write non-finite JSON values: {}".format(", ".join(bad[:5]))
        )
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(
            prefix=".simulator_tmp_", suffix=".json", dir=temp_dir
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, allow_nan=False, indent=2)
            handle.write("\n")
        os.replace(tmp_path, target_path)
        tmp_path = None
    except (OSError, TypeError, ValueError) as exc:
        raise SimulatorError(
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
        raise SimulatorError("run directory not found: {}".format(run_dir))
    lines = list(rel_paths)
    if not lines:
        raise SimulatorError("artifact list must not be empty")
    for rel in lines:
        if not isinstance(rel, str) or not rel or os.path.isabs(rel):
            raise SimulatorError("artifact path must be relative: {}".format(rel))
    target = os.path.join(run_dir, "artifacts.txt")
    try:
        with open(target, "w", encoding="utf-8") as handle:
            for rel in lines:
                handle.write(rel + "\n")
    except OSError as exc:
        raise SimulatorError("failed to write artifacts.txt: {}".format(exc))
