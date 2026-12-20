#!/usr/bin/env python3
# ============================================================================
# File     : 03.update_manifest.py
# Stage    : 00.rawdata (01.src/script/00.rawdata/)
# Purpose  : Fill the explicit marker block in 04.RAWDATA/00.manifest/README.md
#            with the actual-file table generated from rawdata_inventory.json.
# Inputs   : 05.results/00.rawdata/rawdata_inventory.json, paths_*.yaml,
#            $PROJECT_ROOT, $RUN, manifest README markers.
# Outputs  : updated marker block in manifest README; $RUN/artifacts.txt entry.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : bash 01.src/script/lib/run_wrapper.sh 00.rawdata 03.update_manifest.py
# Notes    : Only the text between BEGIN/END markers is regenerated. All
#            numbers come from the inventory JSON; OUTSIDE text is untouched.
# ============================================================================

from __future__ import print_function

import glob
import json
import os
import sys

import yaml

PROJECT_CONFIG_REL = os.path.join("00.topInfo", "01.config")
MARKER_BEGIN = "<!-- BEGIN:ACTUAL_MANIFEST -->"
MARKER_END = "<!-- END:ACTUAL_MANIFEST -->"
TABLE_HEADER = (
    "| study_id | 来源 URL | 获取日期 | 获取方法 | 文件 | 相对路径 | "
    "md5 | 字节 | 行数 | 状态 |"
)
TABLE_RULE = "|---|---|---|---|---|---|---|---:|---:|---|"


class RawdataError(RuntimeError):
    """Production error raised when manifest update preconditions fail."""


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


def _safe_rel_path(value, label):
    """Validate a project-relative path from config and return normalized form."""
    if not isinstance(value, str) or not value:
        raise RawdataError("missing relative path for {}".format(label))
    if os.path.isabs(value):
        raise RawdataError("{} must be relative: {}".format(label, value))
    norm = os.path.normpath(value)
    if norm == os.pardir or norm.startswith(os.pardir + os.sep):
        raise RawdataError("{} escapes project root: {}".format(label, value))
    return norm


def _rel_dir(paths, key):
    """Return a validated directory from paths['dirs'][key]."""
    dirs = paths.get("dirs")
    if not isinstance(dirs, dict):
        raise RawdataError("paths config lacks a dirs mapping")
    return _safe_rel_path(dirs.get(key), "dirs.{}".format(key))


def _relative_to_root(project_root, path):
    """Return path relative to project_root or raise if outside the root."""
    rel = os.path.relpath(path, project_root)
    if rel == os.pardir or rel.startswith(os.pardir + os.sep):
        raise RawdataError("path outside project root: {}".format(path))
    return rel


def _manifest_path(project_root, paths, rawdata_rel):
    """Resolve the manifest README path from config or rawdata default."""
    data = paths.get("data")
    rel = None
    if isinstance(data, dict):
        rel = data.get("rawdata_manifest")
    if rel is None:
        rel = os.path.join(rawdata_rel, "00.manifest", "README.md")
    rel = _safe_rel_path(rel, "data.rawdata_manifest")
    manifest_path = os.path.join(project_root, rel)
    if not os.path.isfile(manifest_path):
        raise RawdataError("manifest README not found: {}".format(rel))
    return manifest_path


def _load_inventory(project_root, results_rel):
    """Load and roughly validate the rawdata inventory JSON."""
    inventory_path = os.path.join(
        project_root, results_rel, "00.rawdata", "rawdata_inventory.json"
    )
    if not os.path.isfile(inventory_path):
        raise RawdataError(
            "inventory JSON missing: {}".format(
                _relative_to_root(project_root, inventory_path)
            )
        )
    with open(inventory_path, "r", encoding="utf-8") as handle:
        inventory = json.load(handle)
    if not isinstance(inventory, dict):
        raise RawdataError("inventory JSON is not an object")
    studies = inventory.get("studies")
    if not isinstance(studies, list) or not studies:
        raise RawdataError("inventory JSON has no studies list")
    totals = inventory.get("totals")
    if not isinstance(totals, dict):
        raise RawdataError("inventory JSON has no totals object")
    for study in studies:
        if not isinstance(study, dict) or not isinstance(study.get("archive"), dict):
            raise RawdataError("malformed study entry in inventory JSON")
        if not isinstance(study.get("files"), list):
            raise RawdataError("malformed files list in inventory JSON")
    return inventory, inventory_path


def _cell(value):
    """Format a table cell value; null rows become an em dash."""
    if value is None:
        return "—"
    return str(value)


def _table_row(study, item):
    """Build one markdown table row from inventory study/item values."""
    return "| {} | {} | {} | {} | `{}` | `{}` | `{}` | {} | {} | {} |".format(
        _cell(study.get("study_id")),
        _cell(study.get("url")),
        _cell(study.get("download_date")),
        _cell(item.get("method")),
        _cell(item.get("basename")),
        _cell(item.get("path")),
        _cell(item.get("md5")),
        _cell(item.get("bytes")),
        _cell(item.get("rows")),
        _cell(item.get("status")),
    )


def _build_table(inventory):
    """Render the per-file manifest table from inventory data."""
    lines = [TABLE_HEADER, TABLE_RULE]
    for study in inventory["studies"]:
        lines.append(_table_row(study, study["archive"]))
        for item in study["files"]:
            lines.append(_table_row(study, item))
    return "\n".join(lines)


def _build_block(inventory):
    """Build the full marker block (markers plus generated table and totals)."""
    totals = inventory["totals"]
    summary = (
        "实际登记总数：studies={} · archives={} · extracted_files={} · "
        "archive_bytes={} · extracted_bytes={} · total_bytes={} · total_rows={}"
    ).format(
        totals.get("studies"),
        totals.get("archives"),
        totals.get("extracted_files"),
        totals.get("archive_bytes"),
        totals.get("extracted_bytes"),
        totals.get("total_bytes"),
        totals.get("total_rows"),
    )
    body = [
        MARKER_BEGIN,
        "",
        "> 本区块由 `01.src/script/00.rawdata/03.update_manifest.py` 根据 "
        "`05.results/00.rawdata/rawdata_inventory.json` 自动生成；"
        "marker 外正文不在脚本修改范围。",
        "",
        summary,
        "",
        _build_table(inventory),
        "",
        MARKER_END,
    ]
    return "\n".join(body)


def _replace_marker_block(text, block, manifest_label):
    """Replace exactly one BEGIN..END marker block using marker splits."""
    if text.count(MARKER_BEGIN) != 1 or text.count(MARKER_END) != 1:
        raise RawdataError(
            "manifest {} must contain exactly one BEGIN and one END marker".format(
                manifest_label
            )
        )
    before_parts = text.split(MARKER_BEGIN)
    if len(before_parts) != 2:
        raise RawdataError("cannot split manifest on BEGIN marker: {}".format(manifest_label))
    after_parts = before_parts[1].split(MARKER_END)
    if len(after_parts) != 2:
        raise RawdataError("cannot split manifest on END marker: {}".format(manifest_label))
    return before_parts[0] + block + after_parts[1]


def _write_text_atomic(project_root, temp_rel, target_path, content):
    """Write text atomically via a partial file under the project temp dir."""
    temp_dir = os.path.join(project_root, temp_rel)
    if not os.path.isdir(temp_dir):
        os.makedirs(temp_dir)
    part_path = os.path.join(temp_dir, "00.manifest.README.md.part")
    try:
        with open(part_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(part_path, target_path)
    finally:
        if os.path.exists(part_path):
            os.remove(part_path)


def _register_artifact(run_dir, rel_path):
    """Append a project-relative artifact path to $RUN/artifacts.txt once."""
    artifacts_path = os.path.join(run_dir, "artifacts.txt")
    existing = []
    if os.path.isfile(artifacts_path):
        with open(artifacts_path, "r", encoding="utf-8") as handle:
            existing = [line.strip() for line in handle if line.strip()]
    if rel_path not in existing:
        existing.append(rel_path)
    with open(artifacts_path, "w", encoding="utf-8") as handle:
        for line in existing:
            handle.write(line + "\n")


def main():
    """Regenerate the manifest marker block from the inventory JSON."""
    project_root = _require_env_dir("PROJECT_ROOT")
    run_dir = _require_env_dir("RUN")
    paths = _load_paths(project_root)
    rawdata_rel = _rel_dir(paths, "rawdata")
    results_rel = _rel_dir(paths, "results")
    temp_rel = _rel_dir(paths, "temp")
    manifest_path = _manifest_path(project_root, paths, rawdata_rel)
    manifest_rel = _relative_to_root(project_root, manifest_path)
    inventory, inventory_path = _load_inventory(project_root, results_rel)
    with open(manifest_path, "r", encoding="utf-8") as handle:
        original = handle.read()
    block = _build_block(inventory)
    updated = _replace_marker_block(original, block, manifest_rel)
    _write_text_atomic(project_root, temp_rel, manifest_path, updated)
    _register_artifact(run_dir, manifest_rel)
    print(
        "[manifest] updated {} from {} ({} studies, {} files registered)".format(
            manifest_rel,
            _relative_to_root(project_root, inventory_path),
            inventory["totals"].get("studies"),
            inventory["totals"].get("extracted_files"),
        )
    )


if __name__ == "__main__":
    try:
        main()
    except RawdataError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
