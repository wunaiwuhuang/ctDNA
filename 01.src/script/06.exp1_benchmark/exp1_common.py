#!/usr/bin/env python3
# ============================================================================
# File     : exp1_common.py
# Stage    : 06.exp1_benchmark (stage-local non-shared helper)
# Purpose  : Error type, strict CSV cell formatting/atomic writing/reading,
#            notes formatting, finiteness guards and temp-dir cleanup helpers
#            for the Exp1 production run.
# Inputs   : CSV payloads, target/temp paths, notes (key, value) pairs.
# Outputs  : Strict CSV files (blank nulls, no NaN/Inf) and notes strings.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_common import write_csv_atomic, notes_string
# Notes    : Stage-local helper; shared lib/* modules are never modified.
# ============================================================================

from __future__ import annotations

import csv
import math
import os
import tempfile

import numpy as np

from lib.simulator_common import find_nonfinite, to_builtin


class StageError(RuntimeError):
    """Project exception raised on Exp1 stage-local input/output failure."""


def format_cell(value):
    """Format one CSV cell: None -> blank, no NaN/Inf literals, stable floats."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        real = float(value)
        if not math.isfinite(real):
            raise StageError("refusing to write non-finite CSV value")
        return repr(real)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("nan", "inf", "-inf", "+inf", "infinity", "-infinity"):
            raise StageError("refusing to write non-finite literal string")
        return value
    raise StageError("unsupported CSV cell type: {}".format(type(value).__name__))


def write_csv_atomic(target_path, columns, rows, temp_dir):
    """Atomically write a strict CSV with exact column order and no NaN text."""
    if not os.path.isdir(temp_dir):
        raise StageError("temp directory not found: {}".format(temp_dir))
    target_dir = os.path.dirname(os.path.abspath(target_path))
    if not os.path.isdir(target_dir):
        raise StageError("target directory not found: {}".format(target_dir))
    expected = tuple(columns)
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(
            prefix=".exp1_tmp_", suffix=".csv", dir=temp_dir
        )
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(list(expected))
            for index, row in enumerate(rows):
                if tuple(sorted(row.keys())) != tuple(sorted(expected)):
                    raise StageError(
                        "row {} columns do not match schema".format(index)
                    )
                writer.writerow([format_cell(row[name]) for name in expected])
        os.replace(tmp_path, target_path)
        tmp_path = None
    except StageError:
        raise
    except OSError as exc:
        raise StageError("failed to write CSV {}: {}".format(target_path, exc))
    finally:
        if tmp_path is not None and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def read_csv_raw(path, label="csv"):
    """Read a CSV into (header, data_rows) requiring rectangular rows."""
    if not os.path.isfile(path):
        raise StageError("{} not found: {}".format(label, path))
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            raw = list(csv.reader(handle))
    except OSError as exc:
        raise StageError("failed to read {}: {}".format(label, exc))
    if not raw:
        raise StageError("{} is empty".format(label))
    header = raw[0]
    rows = raw[1:]
    for index, row in enumerate(rows):
        if len(row) != len(header):
            raise StageError(
                "{} row {} has {} cells; header has {}".format(
                    label, index + 1, len(row), len(header)
                )
            )
    return header, rows


def rows_as_dicts(header, data_rows):
    """Zip header and rectangular data rows into a list of dicts."""
    return [dict(zip(header, row)) for row in data_rows]


def parse_number(text, label="value", allow_none=True):
    """Parse a CSV numeric cell, rejecting NaN/Inf literals."""
    stripped = text.strip() if isinstance(text, str) else text
    if stripped == "" or stripped is None:
        if allow_none:
            return None
        raise StageError("{} is blank".format(label))
    if not isinstance(stripped, str):
        raise StageError("{} must be text".format(label))
    if stripped.lower() in ("nan", "inf", "-inf", "+inf", "infinity",
                            "-infinity"):
        raise StageError("{} contains non-finite literal {}".format(label, stripped))
    try:
        value = float(stripped)
    except ValueError as exc:
        raise StageError("{} is not numeric: {}".format(label, exc))
    if not math.isfinite(value):
        raise StageError("{} is not finite".format(label))
    return value


def parse_bool(text, label="bool"):
    """Parse a CSV boolean cell ('true'/'false') to Python bool."""
    if text == "true":
        return True
    if text == "false":
        return False
    raise StageError("{} invalid boolean literal: {!r}".format(label, text))


def note_value(value):
    """Render one notes value without whitespace-sensitive NaN/Inf text."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, (float, np.floating)):
        real = float(value)
        if not math.isfinite(real):
            raise StageError("non-finite notes value")
        return repr(real)
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (list, tuple)):
        return "|".join(note_value(item) for item in value)
    text = str(value)
    if "\n" in text or "\r" in text:
        raise StageError("notes value must not contain newlines")
    return text


def notes_string(pairs):
    """Join ordered (key, value) pairs into a semicolon notes string."""
    return ";".join(
        "{}={}".format(str(key), note_value(value)) for key, value in pairs
    )


def assert_finite_payload(payload, label="payload"):
    """Raise StageError when a JSON-like payload contains NaN or Inf."""
    bad = find_nonfinite(to_builtin(payload))
    if bad:
        raise StageError(
            "non-finite values in {}: {}".format(label, ", ".join(bad[:5]))
        )
    return True


def ensure_cleanup_dir(path, temp_abs):
    """Safely remove a dedicated temp subdirectory inside project temp_abs."""
    abs_path = os.path.abspath(path)
    temp_root = os.path.abspath(temp_abs)
    if not abs_path.startswith(temp_root + os.sep):
        raise StageError("refusing to clean path outside temp dir: {}".format(path))
    if not os.path.isdir(abs_path):
        return False
    import shutil

    shutil.rmtree(abs_path)
    return True
