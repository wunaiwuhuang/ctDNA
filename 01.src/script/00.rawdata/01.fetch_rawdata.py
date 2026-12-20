#!/usr/bin/env python3
# ============================================================================
# File     : 01.fetch_rawdata.py
# Stage    : 00.rawdata (01.src/script/00.rawdata/)
# Purpose  : Download/reuse 5 approved cBioPortal archives, verify tar.gz
#            readability, and selectively extract MAF/clinical/meta *.txt.
# Inputs   : paths_*.yaml, $PROJECT_ROOT, $RUN, approved cBioPortal URLs.
# Outputs  : 04.RAWDATA/<NN>.<study_id>/<study_id>.tar.gz + selected tables;
#            $RUN/artifacts.txt (project-relative paths).
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : bash 01.src/script/lib/run_wrapper.sh 00.rawdata 01.fetch_rawdata.py
# Notes    : Reuses readable archives/files without overwriting; temp files
#            stay in 99.temp and are cleaned. Requires wrapper environment.
# ============================================================================

from __future__ import print_function

import glob
import os
import shutil
import subprocess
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


class RawdataError(RuntimeError):
    """Production error raised when rawdata fetch preconditions or I/O fail."""


def _require_env_dir(name):
    """Return an existing directory from a required environment variable."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise RawdataError(
            "environment variable {} is required; run via run_wrapper.sh".format(name)
        )
    if not os.path.isdir(value):
        raise RawdataError(
            "environment variable {} is not a directory: {}".format(name, value)
        )
    return os.path.abspath(value)


def _load_paths(project_root):
    """Load the single paths_*.yaml registry and return data + relative path."""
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
    return data, os.path.relpath(candidates[0], project_root)


def _rel_dir(paths, key):
    """Return a validated project-relative directory from paths['dirs'][key]."""
    dirs = paths.get("dirs")
    if not isinstance(dirs, dict):
        raise RawdataError("paths config lacks a dirs mapping")
    rel = dirs.get(key)
    if not isinstance(rel, str) or not rel:
        raise RawdataError("paths config lacks dirs.{}".format(key))
    if os.path.isabs(rel):
        raise RawdataError("dirs.{} must be relative, got: {}".format(key, rel))
    norm = os.path.normpath(rel)
    if norm == os.pardir or norm.startswith(os.pardir + os.sep):
        raise RawdataError("dirs.{} escapes project root: {}".format(key, rel))
    return norm


def _relative_to_root(project_root, path):
    """Return path relative to project_root or raise if it escapes the root."""
    rel = os.path.relpath(path, project_root)
    if rel == os.pardir or rel.startswith(os.pardir + os.sep):
        raise RawdataError("path is outside project root: {}".format(path))
    return rel


def _validate_tar_gz(path, label):
    """Open tar.gz and read its member list, raising RawdataError on failure."""
    try:
        with tarfile.open(path, "r:gz") as archive:
            members = archive.getmembers()
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise RawdataError("unreadable tar.gz ({}): {}".format(label, exc))
    if not members:
        raise RawdataError("tar.gz has no members: {}".format(label))
    return members


def _classify_basename(basename):
    """Classify a targeted table filename, or return None if not targeted."""
    if not basename.endswith(".txt"):
        return None
    if basename.startswith("data_mutations"):
        return "mutations"
    if basename.startswith("data_clinical"):
        return "clinical"
    if basename.startswith("meta_"):
        return "meta"
    return None


def _safe_basename(member):
    """Validate member path safety and return its basename."""
    raw_name = member.name
    if not raw_name:
        raise RawdataError("empty tar member name")
    if raw_name.startswith("/") or raw_name.startswith("\\") or os.path.isabs(raw_name):
        raise RawdataError("unsafe absolute tar member path: {}".format(raw_name))
    parts = [p for p in raw_name.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise RawdataError("unsafe path-traversal tar member: {}".format(raw_name))
    basename = parts[-1]
    if basename in (".", "..") or "/" in basename or "\\" in basename:
        raise RawdataError("unsafe tar member basename: {}".format(raw_name))
    return basename


def _select_members(members, study_id):
    """Classify pre-scanned archive members and return selected descriptors."""
    selected = []
    seen = {}
    for member in members:
        basename = _safe_basename(member)
        kind = _classify_basename(basename)
        if kind is None:
            continue
        if not member.isfile():
            raise RawdataError(
                "selected member is not a regular file: {} in {}".format(
                    member.name, study_id
                )
            )
        if basename in seen:
            raise RawdataError(
                "duplicate selected basename {} in {}".format(basename, study_id)
            )
        seen[basename] = member.name
        selected.append(
            {
                "basename": basename,
                "kind": kind,
                "member_name": member.name,
                "size": member.size,
            }
        )
    selected.sort(key=lambda item: (item["kind"], item["basename"]))
    return selected


def _download_archive(project_root, rawdata_rel, temp_rel, study, temp_files):
    """Ensure the study archive exists by safe reuse or download+validate+move."""
    study_dir = os.path.join(project_root, rawdata_rel, study["dir_name"])
    if not os.path.isdir(study_dir):
        os.makedirs(study_dir)
    archive_path = os.path.join(study_dir, study["study_id"] + ".tar.gz")
    if os.path.exists(archive_path):
        if not os.path.isfile(archive_path):
            raise RawdataError("archive path is not a file: {}".format(archive_path))
        members = _validate_tar_gz(archive_path, study["study_id"])
        print(
            "[reuse] archive readable: {}".format(
                _relative_to_root(project_root, archive_path)
            )
        )
        return archive_path, members

    temp_dir = os.path.join(project_root, temp_rel)
    if not os.path.isdir(temp_dir):
        os.makedirs(temp_dir)
    part_path = os.path.join(temp_dir, study["study_id"] + ".tar.gz.part")
    temp_files.append(part_path)
    if os.path.exists(part_path):
        os.remove(part_path)
    print(
        "[download] study={} url={} -> {}".format(
            study["study_id"],
            study["url"],
            _relative_to_root(project_root, part_path),
        )
    )
    command = [
        "curl", "-fL", "--retry", "3", "--connect-timeout", "30",
        "-o", part_path, study["url"],
    ]
    return_code = subprocess.call(command)
    if return_code != 0:
        if os.path.exists(part_path):
            os.remove(part_path)
        raise RawdataError(
            "curl failed with exit code {} for {}".format(return_code, study["study_id"])
        )
    if not os.path.isfile(part_path) or os.path.getsize(part_path) == 0:
        raise RawdataError("downloaded archive missing/empty: {}".format(study["study_id"]))
    try:
        members = _validate_tar_gz(part_path, study["study_id"])
    except RawdataError:
        if os.path.exists(part_path):
            os.remove(part_path)
        raise
    if os.path.exists(archive_path):
        raise RawdataError("archive appeared concurrently, refusing overwrite: {}".format(archive_path))
    os.replace(part_path, archive_path)
    print(
        "[download] validated archive moved to {}".format(
            _relative_to_root(project_root, archive_path)
        )
    )
    return archive_path, members


def _copy_member_to_part(tar, member, part_path):
    """Copy one tar member payload to part_path and verify its byte size."""
    source = tar.extractfile(member)
    if source is None:
        raise RawdataError("cannot extract member payload: {}".format(member.name))
    written = 0
    with source, open(part_path, "wb") as target:
        while True:
            chunk = source.read(1024 * 1024)
            if not chunk:
                break
            target.write(chunk)
            written += len(chunk)
    if written != member.size:
        raise RawdataError(
            "short extraction for {}: {} of {} bytes".format(member.name, written, member.size)
        )


def _extract_selected(project_root, study_dir, archive_path, study, selected, temp_rel, temp_files):
    """Extract missing selected members without overwriting existing files."""
    pending = {}
    extracted_paths = []
    for item in selected:
        target = os.path.join(study_dir, item["basename"])
        if os.path.exists(target):
            if not os.path.isfile(target) or os.path.getsize(target) == 0:
                raise RawdataError("existing extracted file invalid: {}".format(target))
            print("[reuse] {}".format(_relative_to_root(project_root, target)))
            extracted_paths.append(target)
        else:
            pending[item["member_name"]] = item
    if not pending:
        return extracted_paths
    temp_dir = os.path.join(project_root, temp_rel)
    if not os.path.isdir(temp_dir):
        os.makedirs(temp_dir)
    with tarfile.open(archive_path, "r:gz") as tar:
        for member in tar:
            item = pending.get(member.name)
            if item is None:
                continue
            target = os.path.join(study_dir, item["basename"])
            part_path = os.path.join(
                temp_dir, "{}__{}.part".format(study["study_id"], item["basename"])
            )
            temp_files.append(part_path)
            if os.path.exists(part_path):
                os.remove(part_path)
            _copy_member_to_part(tar, member, part_path)
            if not os.path.isfile(part_path) or os.path.getsize(part_path) == 0:
                raise RawdataError("extracted part missing/empty: {}".format(part_path))
            if os.path.exists(target):
                raise RawdataError("target appeared during extraction: {}".format(target))
            os.replace(part_path, target)
            print("[extract] {} -> {}".format(member.name, _relative_to_root(project_root, target)))
            extracted_paths.append(target)
            pending.pop(member.name, None)
    if pending:
        raise RawdataError(
            "archive members missing during extraction for {}: {}".format(
                study["study_id"], sorted(pending.keys())
            )
        )
    return extracted_paths


def _register_artifact(artifacts, project_root, path):
    """Add a project-relative artifact path once, preserving order."""
    rel = _relative_to_root(project_root, path)
    if rel not in artifacts:
        artifacts.append(rel)


def _write_artifacts(run_dir, artifacts):
    """Write artifact paths line by line to $RUN/artifacts.txt."""
    with open(os.path.join(run_dir, "artifacts.txt"), "w", encoding="utf-8") as handle:
        for rel in artifacts:
            handle.write(rel + "\n")
    print("[artifacts] wrote {} paths to $RUN/artifacts.txt".format(len(artifacts)))


def main():
    """Download/reuse archives, extract selected tables, register artifacts."""
    project_root = _require_env_dir("PROJECT_ROOT")
    run_dir = _require_env_dir("RUN")
    paths, paths_rel = _load_paths(project_root)
    rawdata_rel = _rel_dir(paths, "rawdata")
    temp_rel = _rel_dir(paths, "temp")
    print("[config] project_root={} paths={}".format(project_root, paths_rel))
    print("[config] rawdata={} temp={}".format(rawdata_rel, temp_rel))
    artifacts = []
    temp_files = []
    try:
        for study in STUDIES:
            print("== study {}/{} {} ==".format(study["order"], len(STUDIES), study["study_id"]))
            archive_path, members = _download_archive(
                project_root, rawdata_rel, temp_rel, study, temp_files
            )
            _register_artifact(artifacts, project_root, archive_path)
            selected = _select_members(members, study["study_id"])
            print(
                "[members] {} total={} selected={}".format(
                    study["study_id"], len(members), len(selected)
                )
            )
            for item in selected:
                print(
                    "[select] {} kind={} size={} member={}".format(
                        item["basename"], item["kind"], item["size"], item["member_name"]
                    )
                )
            if not selected:
                raise RawdataError("no targeted files found in {}".format(study["study_id"]))
            extracted = _extract_selected(
                project_root,
                os.path.dirname(archive_path),
                archive_path,
                study,
                selected,
                temp_rel,
                temp_files,
            )
            for path in sorted(extracted):
                _register_artifact(artifacts, project_root, path)
        _write_artifacts(run_dir, artifacts)
        print("[done] {} studies, {} artifacts".format(len(STUDIES), len(artifacts)))
    finally:
        for path in temp_files:
            if os.path.exists(path):
                if os.path.isdir(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
        print("[cleanup] temporary part files cleaned")


if __name__ == "__main__":
    try:
        main()
    except RawdataError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
