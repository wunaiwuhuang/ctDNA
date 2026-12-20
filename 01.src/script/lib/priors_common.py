#!/usr/bin/env python3
# ============================================================================
# File     : priors_common.py
# Stage    : shared (01.src/script/lib/)
# Purpose  : Reusable config/env/IO/MAF/clinical/statistics helpers for 01.priors.
# Inputs   : $PROJECT_ROOT, paths_*.yaml, pipeline.yaml from the project root.
# Outputs  : In-memory values plus atomic JSON and artifacts.txt writes.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from lib.priors_common import ... (inside 01.priors scripts)
# Notes    : Python 3.6.8 compatible; standard library + PyYAML only.
# ============================================================================

from __future__ import print_function

import datetime
import glob
import math
import os

import yaml

PROJECT_CONFIG_REL = os.path.join("00.topInfo", "01.config")
SINGLE_BASES = ("A", "C", "G", "T")
COMPLEMENT = {"A": "T", "T": "A", "C": "G", "G": "C"}
PYRIMIDINE_6_KEYS = ("C>A", "C>T", "T>C", "T>G", "C>G", "T>A")
DIRECT_12_KEYS = (
    "A>C", "A>G", "A>T",
    "C>A", "C>G", "C>T",
    "G>A", "G>C", "G>T",
    "T>A", "T>C", "T>G",
)
EXCLUSION_KEYS = (
    "non_snp",
    "invalid_alleles",
    "counts_unparseable",
    "negative_counts",
    "alt_lt_5",
    "depth_lt_30",
    "vaf_lt_0.05",
)


class PriorsError(RuntimeError):
    """Production error raised when priors extraction or validation fails."""


def iso_utc_now():
    """Return the current UTC time as an ISO-8601 string ending in Z."""
    stamp = datetime.datetime.now(datetime.timezone.utc)
    return stamp.strftime("%Y-%m-%dT%H:%M:%SZ")


def require_env_dir(name):
    """Return an existing absolute directory from a required environment variable."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise PriorsError(
            "environment variable {} is required; run via run_wrapper.sh".format(name)
        )
    if not os.path.isdir(value):
        raise PriorsError(
            "environment variable {} is not a directory: {}".format(name, value)
        )
    return os.path.abspath(value)


def project_path(project_root, rel_path):
    """Resolve a project-relative path and reject absolute or escaping paths."""
    if not isinstance(rel_path, str) or not rel_path:
        raise PriorsError("project-relative path must be a non-empty string")
    if os.path.isabs(rel_path):
        raise PriorsError("absolute path is not allowed: {}".format(rel_path))
    root_abs = os.path.abspath(project_root)
    abs_path = os.path.abspath(os.path.join(root_abs, rel_path))
    if abs_path != root_abs and not abs_path.startswith(root_abs + os.sep):
        raise PriorsError("path escapes project root: {}".format(rel_path))
    return abs_path


def relative_posix(path, project_root):
    """Return a project-relative POSIX-style path for records and artifacts."""
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(project_root))
    return rel.replace(os.sep, "/")


def load_yaml_mapping(path, label):
    """Load a YAML file and require a top-level mapping."""
    if not os.path.isfile(path):
        raise PriorsError("{} file not found: {}".format(label, path))
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
    except (OSError, yaml.YAMLError) as exc:
        raise PriorsError("failed to read {}: {}".format(label, exc))
    if not isinstance(data, dict):
        raise PriorsError("{} is not a YAML mapping: {}".format(label, path))
    return data


def load_config(project_root):
    """Load the single paths registry and pipeline config under project_root."""
    config_dir = os.path.join(project_root, PROJECT_CONFIG_REL)
    host = os.environ.get("PROJECT_HOST", "").strip()
    if host:
        paths_file = os.path.join(config_dir, "paths_{}.yaml".format(host))
        if not os.path.isfile(paths_file):
            raise PriorsError("missing paths file for PROJECT_HOST={}".format(host))
    else:
        candidates = sorted(glob.glob(os.path.join(config_dir, "paths_*.yaml")))
        if len(candidates) != 1:
            raise PriorsError(
                "expected one paths_*.yaml in {}, found {}".format(
                    PROJECT_CONFIG_REL, len(candidates)
                )
            )
        paths_file = candidates[0]
    paths_cfg = load_yaml_mapping(paths_file, "paths config")
    config_section = paths_cfg.get("config")
    if not isinstance(config_section, dict):
        raise PriorsError("paths config lacks config mapping")
    pipeline_rel = config_section.get("pipeline")
    if not isinstance(pipeline_rel, str) or not pipeline_rel:
        raise PriorsError("paths config lacks config.pipeline")
    pipeline_file = project_path(project_root, pipeline_rel)
    pipeline = load_yaml_mapping(pipeline_file, "pipeline config")
    return paths_cfg, pipeline, relative_posix(paths_file, project_root)


def _dir_rel(paths_cfg, key):
    """Return a validated relative directory string from paths.dirs[key]."""
    dirs = paths_cfg.get("dirs")
    if not isinstance(dirs, dict):
        raise PriorsError("paths config lacks dirs mapping")
    rel = dirs.get(key)
    if not isinstance(rel, str) or not rel:
        raise PriorsError("paths config lacks dirs.{}".format(key))
    if os.path.isabs(rel):
        raise PriorsError("dirs.{} must be relative: {}".format(key, rel))
    return rel


def resolve_project_dirs(project_root, paths_cfg):
    """Resolve and validate the project directories used by 01.priors."""
    stages = paths_cfg.get("stages")
    if not isinstance(stages, dict):
        raise PriorsError("paths config lacks stages mapping")
    stage00 = stages.get("00")
    stage01 = stages.get("01")
    if not isinstance(stage00, str) or not isinstance(stage01, str):
        raise PriorsError("paths config lacks stages.00 or stages.01")
    rawdata_rel = _dir_rel(paths_cfg, "rawdata")
    results_rel = _dir_rel(paths_cfg, "results")
    temp_rel = _dir_rel(paths_cfg, "temp")
    info = {
        "rawdata_rel": rawdata_rel,
        "results_rel": results_rel,
        "temp_rel": temp_rel,
        "stage00_rel": os.path.join(results_rel, stage00),
        "stage01_rel": os.path.join(results_rel, stage01),
    }
    for key in ("rawdata_rel", "results_rel", "temp_rel", "stage00_rel", "stage01_rel"):
        info[key.replace("_rel", "_abs")] = project_path(project_root, info[key])
    for key in ("rawdata_abs", "results_abs", "temp_abs", "stage01_abs"):
        if not os.path.isdir(info[key]):
            raise PriorsError("required project directory missing: {}".format(key))
    return info


def require_columns(header, required, label):
    """Build a name-to-index map and raise PriorsError if columns are missing."""
    index = {name: idx for idx, name in enumerate(header)}
    missing = [name for name in required if name not in index]
    if missing:
        raise PriorsError(
            "{} missing required columns: {}".format(label, ", ".join(missing))
        )
    return index


def read_clinical_table(path):
    """Read a tab-delimited clinical table, skipping comments/blank lines."""
    if not os.path.isfile(path):
        raise PriorsError("clinical table not found: {}".format(path))
    header = None
    rows = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            for raw in handle:
                line = raw.rstrip("\r\n")
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                parts = line.split("\t")
                if header is None:
                    header = [part.strip() for part in parts]
                    continue
                if len(parts) < len(header):
                    parts = parts + [""] * (len(header) - len(parts))
                rows.append(parts)
    except OSError as exc:
        raise PriorsError("failed to read {}: {}".format(path, exc))
    if header is None:
        raise PriorsError("no header line found in {}".format(path))
    return header, rows


def parse_number(value):
    """Parse a finite float from text; return None for missing/non-finite values."""
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.upper() in ("NA", "N/A", "NULL", "NAN", "."):
        return None
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def is_single_base_snp(ref, alt):
    """Return True iff ref and alt are distinct single bases from A/C/G/T."""
    if ref is None or alt is None:
        return False
    r_upper = str(ref).strip().upper()
    a_upper = str(alt).strip().upper()
    if len(r_upper) != 1 or len(a_upper) != 1:
        return False
    return r_upper in SINGLE_BASES and a_upper in SINGLE_BASES and r_upper != a_upper


def classify_snp_row(row, index, require_counts, require_vaf):
    """Classify one MAF row; return (status, ref, alt, vaf, negative_counts)."""
    vtype = row[index["Variant_Type"]].strip()
    if vtype != "SNP":
        return ("non_snp", None, None, None, False)
    ref = row[index["Reference_Allele"]].strip().upper()
    alt = row[index["Tumor_Seq_Allele2"]].strip().upper()
    if not is_single_base_snp(ref, alt):
        return ("invalid_alleles", ref, alt, None, False)
    if not require_counts:
        return ("kept", ref, alt, None, False)
    alt_count = parse_number(row[index["t_alt_count"]])
    ref_count = parse_number(row[index["t_ref_count"]])
    if alt_count is None or ref_count is None:
        return ("counts_unparseable", ref, alt, None, False)
    has_negative = alt_count < 0 or ref_count < 0
    if has_negative:
        return ("negative_counts", ref, alt, None, True)
    total = alt_count + ref_count
    if alt_count < 5:
        return ("alt_lt_5", ref, alt, None, False)
    if total < 30:
        return ("depth_lt_30", ref, alt, None, False)
    vaf = alt_count / total
    if require_vaf and vaf < 0.05:
        return ("vaf_lt_0.05", ref, alt, None, False)
    return ("kept", ref, alt, vaf, False)


def pyrimidine_6_channel(ref, alt):
    """Project a single-base substitution onto the 6 pyrimidine channels."""
    r_upper = str(ref).strip().upper()
    a_upper = str(alt).strip().upper()
    if not is_single_base_snp(r_upper, a_upper):
        raise PriorsError("invalid single-base substitution: {}>{}".format(ref, alt))
    if r_upper in ("A", "G"):
        r_upper = COMPLEMENT[r_upper]
        a_upper = COMPLEMENT[a_upper]
    channel = r_upper + ">" + a_upper
    if channel not in PYRIMIDINE_6_KEYS:
        raise PriorsError("unexpected 6-channel key: {}".format(channel))
    return channel


def direct_12_channel(ref, alt):
    """Return the directed 12-channel ref>alt key for a single-base SNP."""
    r_upper = str(ref).strip().upper()
    a_upper = str(alt).strip().upper()
    if not is_single_base_snp(r_upper, a_upper):
        raise PriorsError("invalid single-base substitution: {}>{}".format(ref, alt))
    channel = r_upper + ">" + a_upper
    if channel not in DIRECT_12_KEYS:
        raise PriorsError("unexpected 12-channel key: {}".format(channel))
    return channel


DIRECT_12_TO_6 = {
    key: pyrimidine_6_channel(key[0], key[2]) for key in DIRECT_12_KEYS
}


class MafReader(object):
    """Streaming MAF reader that skips comments/blank lines and indexes by name."""

    def __init__(self, path, required_columns=()):
        self.path = path
        self.required_columns = list(required_columns)
        self.header = None
        self.index = {}
        self.header_line_number = None
        self.comment_lines_before_header = 0
        self.blank_lines_before_header = 0
        self._handle = None

    def __enter__(self):
        """Open the MAF, locate the first non-comment header line, verify columns."""
        try:
            self._handle = open(self.path, "r", encoding="utf-8", errors="replace")
        except OSError as exc:
            raise PriorsError("failed to open MAF {}: {}".format(self.path, exc))
        try:
            line_number = 0
            for raw in self._handle:
                line_number += 1
                line = raw.rstrip("\r\n")
                if not line.strip():
                    self.blank_lines_before_header += 1
                    continue
                if line.lstrip().startswith("#"):
                    self.comment_lines_before_header += 1
                    continue
                self.header = [col.strip() for col in line.split("\t")]
                self.header_line_number = line_number
                break
            if self.header is None:
                raise PriorsError("no header line found in MAF: {}".format(self.path))
            self.index = {name: idx for idx, name in enumerate(self.header)}
            missing = [col for col in self.required_columns if col not in self.index]
            if missing:
                raise PriorsError(
                    "MAF {} missing required columns: {}".format(
                        self.path, ", ".join(missing)
                    )
                )
            return self
        except Exception:
            self.close()
            raise

    def __exit__(self, exc_type, exc_value, traceback):
        """Close the underlying MAF handle."""
        self.close()
        return False

    def __iter__(self):
        """Yield data rows as tab-split lists after the header line."""
        if self._handle is None:
            raise PriorsError("MAF reader is not open: {}".format(self.path))
        width = len(self.header)
        for raw in self._handle:
            line = raw.rstrip("\r\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < width:
                parts = parts + [""] * (width - len(parts))
            yield parts

    def close(self):
        """Close the underlying file handle if open."""
        if self._handle is not None:
            try:
                self._handle.close()
            finally:
                self._handle = None

    def has_column(self, name):
        """Return True iff the MAF header contains the named column."""
        return name in self.index

    def get(self, row, name):
        """Return the cell value for a column name, raising if it is absent."""
        idx = self.index.get(name)
        if idx is None:
            raise PriorsError(
                "column {} not present in MAF {}".format(name, self.path)
            )
        if idx >= len(row):
            return ""
        return row[idx]


