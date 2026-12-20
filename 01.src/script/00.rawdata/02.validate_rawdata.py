#!/usr/bin/env python3
# ============================================================================
# File     : 02.validate_rawdata.py
# Stage    : 00.rawdata (01.src/script/00.rawdata/)
# Purpose  : Validate the 5 downloaded cBioPortal studies (archives readable,
#            extracted files non-empty/well-formed) and write the stable
#            inventory JSON with md5, bytes, rows and clinical headers.
# Inputs   : 04.RAWDATA/<NN>.<study_id>/ files, paths_*.yaml, $PROJECT_ROOT, $RUN.
# Outputs  : 05.results/00.rawdata/rawdata_inventory.json; $RUN/artifacts.txt.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : bash 01.src/script/lib/run_wrapper.sh 00.rawdata 02.validate_rawdata.py
# Notes    : Read-only for raw data; no cleaning/filtering of table rows here.
# ============================================================================

from __future__ import print_function

import datetime
import glob
import hashlib
import json
import os
import sys
import tarfile

import yaml

_STUDY_ROWS = (
    ("nsclc_tracerx_2017", "01.nsclc_tracerx_2017"),
    ("luad_tcga_pan_can_atlas_2018", "02.luad_tcga_pan_can_atlas_2018"),
    ("lusc_tcga_pan_can_atlas_2018", "03.lusc_tcga_pan_can_atlas_2018"),
    ("cfdna_msk_2019", "04.cfdna_msk_2019"),
    ("msk_ch_2020", "05.msk_ch_2020"),
)
STUDIES = tuple(
    {
        "order": index + 1,
        "study_id": study_id,
        "dir_name": dir_name,
        "url": "https://datahub.assets.cbioportal.org/{}.tar.gz".format(study_id),
    }
    for index, (study_id, dir_name) in enumerate(_STUDY_ROWS)
)
PROJECT_CONFIG_REL = os.path.join("00.topInfo", "01.config")
ARCHIVE_METHOD = "curl -fL --retry 3 --connect-timeout 30"
EXTRACT_METHOD = "tarfile selective extraction (MAF/clinical/meta *.txt)"


class RawdataError(RuntimeError):
    """Production error raised when rawdata validation or I/O fails."""


def _require_env_dir(name):
    """Return an existing directory from a required environment variable."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise RawdataError("{} is required; run via run_wrapper.sh".format(name))
    if not os.path.isdir(value):
        raise RawdataError("{} is not a directory: {}".format(name, value))
    return os.path.abspath(value)


def _load_paths(project_root):
    """Load the single paths_*.yaml registry and return parsed data."""
    config_dir = os.path.join(project_root, PROJECT_CONFIG_REL)
    candidates = sorted(glob.glob(os.path.join(config_dir, "paths_*.yaml")))
    if len(candidates) != 1:
        raise RawdataError(
            "expected one paths_*.yaml in {}, found {}".format(
                PROJECT_CONFIG_REL, len(candidates)
            )
        )
    with open(candidates[0], "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise RawdataError("paths config is not a mapping: {}".format(candidates[0]))
    return data


def _rel_dir(paths, key):
    """Return a validated project-relative directory from paths['dirs'][key]."""
    dirs = paths.get("dirs")
    if not isinstance(dirs, dict):
        raise RawdataError("paths config lacks a dirs mapping")
    rel = dirs.get(key)
    if not isinstance(rel, str) or not rel:
        raise RawdataError("paths config lacks dirs.{}".format(key))
    if os.path.isabs(rel):
        raise RawdataError("dirs.{} must be relative: {}".format(key, rel))
    norm = os.path.normpath(rel)
    if norm == os.pardir or norm.startswith(os.pardir + os.sep):
        raise RawdataError("dirs.{} escapes project root: {}".format(key, rel))
    return norm


def _relative_to_root(project_root, path):
    """Return path relative to project_root or raise if outside the root."""
    rel = os.path.relpath(path, project_root)
    if rel == os.pardir or rel.startswith(os.pardir + os.sep):
        raise RawdataError("path outside project root: {}".format(path))
    return rel


def _md5_file(path):
    """Compute md5 digest in binary chunks."""
    digest = hashlib.md5()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _count_rows(path):
    """Count physical lines as newline bytes, matching wrapper wc -l rows."""
    total = 0
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            total += chunk.count(b"\n")
    return total


def _classify_basename(basename):
    """Classify an extracted filename as mutations/clinical/meta or None."""
    if not basename.endswith(".txt"):
        return None
    if basename.startswith("data_mutations"):
        return "mutations"
    if basename.startswith("data_clinical"):
        return "clinical"
    if basename.startswith("meta_"):
        return "meta"
    return None


def _validate_archive(path, study_id):
    """Verify tar.gz is readable and return its member count."""
    if not os.path.isfile(path):
        raise RawdataError("archive missing for {}: {}".format(study_id, path))
    if os.path.getsize(path) == 0:
        raise RawdataError("archive empty for {}: {}".format(study_id, path))
    try:
        with tarfile.open(path, "r:gz") as archive:
            members = archive.getmembers()
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise RawdataError("tar.gz unreadable for {}: {}".format(study_id, exc))
    if not members:
        raise RawdataError("tar.gz has no members for {}".format(study_id))
    return len(members)


def _has_data_row(path, header_line):
    """Return True if a non-empty non-comment line exists right after header."""
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line_no, raw_line in enumerate(handle, 1):
            if line_no <= header_line:
                continue
            stripped = raw_line.strip()
            if stripped and not stripped.startswith("#"):
                return True
            if line_no > header_line + 200:
                break
    return False


def _detect_table_header(path, kind, basename):
    """Detect a tab-delimited header with recognizable key columns."""
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line_no, raw_line in enumerate(handle, 1):
            if line_no > 500:
                break
            line = raw_line.rstrip("\r\n")
            if not line.strip() or "\t" not in line:
                continue
            cells = [cell.strip() for cell in line.split("\t")]
            norm = [cell.lstrip("#").strip().upper() for cell in cells]
            norm_set = set(norm)
            if kind == "mutations":
                anchors = ("VARIANT_TYPE", "START_POSITION", "TUMOR_SAMPLE_BARCODE")
                matched = norm_set & {
                    "HUGO_SYMBOL", "VARIANT_TYPE", "START_POSITION",
                    "TUMOR_SAMPLE_BARCODE", "CHROMOSOME", "REFERENCE_ALLELE",
                    "TUMOR_SEQ_ALLELE2", "T_ALT_COUNT", "T_REF_COUNT",
                }
                valid = "HUGO_SYMBOL" in norm_set and any(a in norm_set for a in anchors)
            else:
                matched = norm_set & {"PATIENT_ID", "SAMPLE_ID"}
                valid = "PATIENT_ID" in norm_set or "SAMPLE_ID" in norm_set
            if not valid:
                continue
            if not _has_data_row(path, line_no):
                raise RawdataError("no data row after header in {}".format(basename))
            return {
                "header_line": line_no,
                "column_count": len(cells),
                "columns_preview": cells[:12],
                "key_columns": sorted(matched),
                "tab_delimited": True,
            }
    raise RawdataError(
        "no recognizable tab-delimited header in {} ({})".format(basename, kind)
    )


def _validate_meta_file(path, basename):
    """Validate a small metadata text file is non-empty key:value text."""
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise RawdataError("meta file missing/empty: {}".format(basename))
    found_key_value = False
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if line and ":" in line:
                found_key_value = True
                break
    if not found_key_value:
        raise RawdataError("meta file lacks key:value content: {}".format(basename))
    return {"key_value": True}


def _inspect_study(project_root, rawdata_rel, study):
    """Validate and inventory one study directory."""
    study_dir = os.path.join(project_root, rawdata_rel, study["dir_name"])
    if not os.path.isdir(study_dir):
        raise RawdataError("study directory missing: {}".format(study_dir))
    archive_name = study["study_id"] + ".tar.gz"
    archive_path = os.path.join(study_dir, archive_name)
    member_count = _validate_archive(archive_path, study["study_id"])
    download_date = datetime.date.fromtimestamp(
        os.path.getmtime(archive_path)
    ).isoformat()
    archive_info = {
        "basename": archive_name,
        "path": _relative_to_root(project_root, archive_path),
        "kind": "archive",
        "md5": _md5_file(archive_path),
        "bytes": os.path.getsize(archive_path),
        "rows": None,
        "method": ARCHIVE_METHOD,
        "status": "validated; archive retained",
        "tar_readable": True,
        "members_total": member_count,
    }
    files = []
    kind_counts = {"mutations": 0, "clinical": 0, "meta": 0}
    for name in sorted(os.listdir(study_dir)):
        if name == archive_name:
            continue
        path = os.path.join(study_dir, name)
        if not os.path.isfile(path):
            raise RawdataError("unexpected non-file in study dir: {}".format(path))
        kind = _classify_basename(name)
        if kind is None:
            raise RawdataError("unexpected extracted file: {}".format(path))
        if os.path.getsize(path) == 0:
            raise RawdataError("extracted file is empty: {}".format(path))
        if kind == "meta":
            fmt = _validate_meta_file(path, name)
        else:
            fmt = _detect_table_header(path, kind, name)
        kind_counts[kind] += 1
        files.append(
            {
                "basename": name,
                "path": _relative_to_root(project_root, path),
                "kind": kind,
                "md5": _md5_file(path),
                "bytes": os.path.getsize(path),
                "rows": _count_rows(path),
                "method": EXTRACT_METHOD,
                "status": "validated",
                "format": fmt,
            }
        )
    if kind_counts["mutations"] < 1:
        raise RawdataError("no data_mutations*.txt in {}".format(study["study_id"]))
    if kind_counts["clinical"] < 1:
        raise RawdataError("no data_clinical*.txt in {}".format(study["study_id"]))
    print(
        "[validated] {} archive_md5={} files={} mutations={} clinical={} meta={}".format(
            study["study_id"],
            archive_info["md5"],
            len(files),
            kind_counts["mutations"],
            kind_counts["clinical"],
            kind_counts["meta"],
        )
    )
    return {
        "order": study["order"],
        "study_id": study["study_id"],
        "local_dir": _relative_to_root(project_root, study_dir),
        "url": study["url"],
        "download_date": download_date,
        "archive": archive_info,
        "files": files,
        "file_counts": kind_counts,
    }


def _build_inventory(project_root, rawdata_rel):
    """Validate all studies and assemble the inventory payload."""
    studies = []
    for study in STUDIES:
        print("== validate {} ==".format(study["study_id"]))
        studies.append(_inspect_study(project_root, rawdata_rel, study))
    archive_bytes = sum(item["archive"]["bytes"] for item in studies)
    extracted_bytes = sum(
        entry["bytes"] for item in studies for entry in item["files"]
    )
    return {
        "stage": "00.rawdata",
        "schema_version": 1,
        "validation_date": datetime.date.today().isoformat(),
        "studies": studies,
        "totals": {
            "studies": len(studies),
            "archives": len(studies),
            "extracted_files": sum(len(item["files"]) for item in studies),
            "archive_bytes": archive_bytes,
            "extracted_bytes": extracted_bytes,
            "total_bytes": archive_bytes + extracted_bytes,
            "total_rows": sum(
                entry["rows"] for item in studies for entry in item["files"]
            ),
        },
    }


def _write_inventory(project_root, results_rel, run_dir, inventory, temp_rel):
    """Write inventory JSON atomically and register it in $RUN/artifacts.txt."""
    out_dir = os.path.join(project_root, results_rel, "00.rawdata")
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    out_path = os.path.join(out_dir, "rawdata_inventory.json")
    temp_dir = os.path.join(project_root, temp_rel)
    if not os.path.isdir(temp_dir):
        os.makedirs(temp_dir)
    part_path = os.path.join(temp_dir, "rawdata_inventory.json.part")
    try:
        with open(part_path, "w", encoding="utf-8") as handle:
            json.dump(inventory, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(part_path, out_path)
    finally:
        if os.path.exists(part_path):
            os.remove(part_path)
    rel_out = _relative_to_root(project_root, out_path)
    artifacts_path = os.path.join(run_dir, "artifacts.txt")
    existing = []
    if os.path.isfile(artifacts_path):
        with open(artifacts_path, "r", encoding="utf-8") as handle:
            existing = [line.strip() for line in handle if line.strip()]
    if rel_out not in existing:
        existing.append(rel_out)
    with open(artifacts_path, "w", encoding="utf-8") as handle:
        for rel in existing:
            handle.write(rel + "\n")
    print("[artifacts] registered {}".format(rel_out))
    return out_path


def main():
    """Validate all studies, write inventory JSON, and register artifact."""
    project_root = _require_env_dir("PROJECT_ROOT")
    run_dir = _require_env_dir("RUN")
    paths = _load_paths(project_root)
    rawdata_rel = _rel_dir(paths, "rawdata")
    results_rel = _rel_dir(paths, "results")
    temp_rel = _rel_dir(paths, "temp")
    inventory = _build_inventory(project_root, rawdata_rel)
    out_path = _write_inventory(
        project_root, results_rel, run_dir, inventory, temp_rel
    )
    totals = inventory["totals"]
    print(
        "[summary] studies={} archives={} extracted_files={} total_bytes={}".format(
            totals["studies"],
            totals["archives"],
            totals["extracted_files"],
            totals["total_bytes"],
        )
    )
    print("[done] {}".format(_relative_to_root(project_root, out_path)))


if __name__ == "__main__":
    try:
        main()
    except RawdataError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
