#!/usr/bin/env python3
# ============================================================================
# File     : report_common.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Shared helpers for stage 09: project/config resolution, hashing,
#            strict IO, artifact registration, matplotlib Agg setup and
#            figure saving with date/config-snapshot annotations.
# Inputs   : $PROJECT_ROOT (or project root discovered by walking up), paths
#            registry and pipeline configuration under 00.topInfo/01.config.
# Outputs  : helper return values; files written only under 05.results/09 and
#            the wrapper run directory.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : imported by 09.report_figures scripts and helpers
# Notes    : Original upstream 00-08 artifacts and shared lib are read-only;
#            no bytecode is written (callers set PYTHONDONTWRITEBYTECODE=1).
# ============================================================================

from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import sys
from pathlib import Path


REPORT_DATE = "2026-12-17"
REPORT_STATUS = "初稿，待人类最终验收（G7）"
EXPECTED_MD5 = {
    "paths": "4594b9f9b03b00a017d561d5a97e8623",
    "pipeline": "972b5590a4537c1166b98d1e0caacfca",
    "workflow": "44e5e1930de3419668e700f597146728",
    "priors": "e3f7bd694df2d0b14adb172853525410",
}
UPSTREAM_RUN_IDS = {
    "05.results/06.exp1_benchmark": "20261217_195134-01.run_exp1",
    "05.results/07.exp2_chip_filter": "20261217_192205-01.run_exp2",
    "05.results/08.exp3_fn_attribution": "20261217_192523-01.run_exp3",
    "05.results/04.features_ml": "20261217_180925-01.train_and_validate_features_ml",
}


class ReportError(Exception):
    """Raised when stage 09 inputs, outputs or verification checks fail."""


def find_project_root() -> Path:
    """Return project root from $PROJECT_ROOT or by walking up from this file."""
    env_root = os.environ.get("PROJECT_ROOT", "").strip()
    if env_root:
        root = Path(env_root).resolve()
        if (root / "00.topInfo").is_dir() and (root / "05.results").is_dir():
            return root
        raise ReportError("PROJECT_ROOT lacks 00.topInfo/05.results: {}".format(root))
    cur = Path(__file__).resolve().parent
    for _ in range(8):
        if (cur / "00.topInfo").is_dir() and (cur / "05.results").is_dir():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    raise ReportError("cannot locate project root from __file__")


def load_yaml(path: Path):
    """Load a YAML mapping with PyYAML and require a dict."""
    try:
        import yaml
    except ImportError as exc:
        raise ReportError("PyYAML is required: {}".format(exc)) from exc
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
    except OSError as exc:
        raise ReportError("cannot read YAML: {} ({})".format(path, exc)) from exc
    if not isinstance(data, dict):
        raise ReportError("YAML is not a mapping: {}".format(path))
    return data


def load_paths(root: Path) -> dict:
    """Read the single paths_<host>.yaml registry from the config directory."""
    cfg_dir = root / "00.topInfo" / "01.config"
    cands = sorted(cfg_dir.glob("paths_*.yaml"))
    if len(cands) != 1:
        raise ReportError("expected one paths_*.yaml, found {}".format(len(cands)))
    paths = load_yaml(cands[0])
    for key in ("project", "dirs", "stages", "envs", "config"):
        if key not in paths:
            raise ReportError("paths registry missing key: {}".format(key))
    paths["_paths_file"] = str(cands[0].relative_to(root).as_posix())
    return paths


def stage_result_dir(root: Path, paths: dict, stage_key: str) -> Path:
    """Resolve one stage result directory from the paths registry."""
    if stage_key not in paths["stages"]:
        raise ReportError("unknown stage key: {}".format(stage_key))
    return root / paths["dirs"]["results"] / paths["stages"][stage_key]


def md5_file(path: Path) -> str:
    """Return lowercase MD5 hex digest of a file."""
    digest = hashlib.md5()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise ReportError("cannot hash file: {} ({})".format(path, exc)) from exc
    return digest.hexdigest()


def file_bytes(path: Path) -> int:
    """Return file size in bytes, raising ReportError when missing."""
    try:
        return int(path.stat().st_size)
    except OSError as exc:
        raise ReportError("cannot stat file: {} ({})".format(path, exc)) from exc


def rel_posix(path: Path, root: Path) -> str:
    """Return a project-relative POSIX path."""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as exc:
        raise ReportError("path is outside project root: {}".format(path)) from exc


def read_json(path: Path):
    """Read strict JSON (reject NaN/Infinity) from a file."""
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle, parse_constant=_reject_constant)
    except (OSError, ValueError) as exc:
        raise ReportError("cannot read JSON: {} ({})".format(path, exc)) from exc


def _reject_constant(value: str):
    raise ReportError("non-finite JSON constant: {}".format(value))


def write_text(path: Path, text: str) -> None:
    """Write UTF-8 text, creating parent directories."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise ReportError("cannot write text: {} ({})".format(path, exc)) from exc


def write_json(path: Path, payload) -> None:
    """Write strict pretty JSON with a trailing newline."""
    try:
        text = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ReportError("cannot serialize JSON {}: {}".format(path, exc)) from exc
    write_text(path, text + "\n")


def write_csv(path: Path, fieldnames: list, rows: list) -> None:
    """Write a CSV with exact column order and LF line endings."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
    except OSError as exc:
        raise ReportError("cannot write CSV: {} ({})".format(path, exc)) from exc


def read_csv(path: Path) -> list:
    """Read a CSV file into a list of dict rows."""
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    except OSError as exc:
        raise ReportError("cannot read CSV: {} ({})".format(path, exc)) from exc


def config_snapshot(root: Path, paths: dict) -> dict:
    """Return config paths, md5 digests and version snapshot."""
    cfg = root / "00.topInfo" / "01.config"
    pipeline_path = root / paths["config"]["pipeline"]
    workflow_rel = paths["project"]["workflow"]
    workflow_path = root / workflow_rel
    priors_path = stage_result_dir(root, paths, "01") / "priors.json"
    snap = {
        "paths_file": paths["_paths_file"],
        "paths_md5": md5_file(cfg / Path(paths["_paths_file"]).name),
        "pipeline_file": paths["config"]["pipeline"],
        "pipeline_md5": md5_file(pipeline_path),
        "workflow_file": workflow_rel,
        "workflow_md5": md5_file(workflow_path),
        "priors_file": rel_posix(priors_path, root),
        "priors_md5": md5_file(priors_path),
    }
    for key, expected in EXPECTED_MD5.items():
        if snap[key + "_md5"] != expected:
            raise ReportError("config md5 mismatch for {}: {}".format(key, snap[key + "_md5"]))
    return snap


def environment_versions() -> dict:
    """Return interpreter and key scientific package versions."""
    versions = {"python": platform.python_version(), "platform": platform.platform()}
    for mod_name in ("numpy", "scipy", "statsmodels", "sklearn", "xgboost", "matplotlib", "yaml"):
        try:
            module = __import__(mod_name)
            versions[mod_name] = str(getattr(module, "__version__", "unknown"))
        except Exception as exc:  # pragma: no cover - import failure recorded
            versions[mod_name] = "unavailable: {}".format(type(exc).__name__)
    return versions


def register_artifacts(root: Path, rel_paths: list) -> None:
    """Write artifact paths to $RUN/artifacts.txt when run under wrapper."""
    run_dir = os.environ.get("RUN", "").strip()
    if not run_dir:
        return
    lines = []
    for rel in rel_paths:
        if md5_file(root / rel):
            lines.append(rel)
    try:
        Path(run_dir, "artifacts.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise ReportError("cannot write artifacts.txt: {}".format(exc)) from exc


def setup_matplotlib():
    """Configure matplotlib Agg backend and return pyplot module."""
    os.environ.setdefault("MPLBACKEND", "Agg")
    import matplotlib

    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.5,
        "axes.titlesize": 10.5,
        "axes.labelsize": 9.5,
        "legend.fontsize": 8.5,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "axes.unicode_minus": False,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })
    return plt


def figure_footer(snapshot: dict, extra: str = "") -> str:
    """Build an ASCII footer with generation date and config md5 prefixes."""
    text = (
        "Generated {} | ctdna_toolbench workflow v1 confirmed | "
        "pipeline md5 {} | paths md5 {} | priors md5 {}".format(
            REPORT_DATE, snapshot["pipeline_md5"][:12],
            snapshot["paths_md5"][:12], snapshot["priors_md5"][:12],
        )
    )
    if extra:
        text = text + " | " + extra
    return text


def save_figure(fig, out_base: Path) -> list:
    """Save a matplotlib figure as PNG and PDF; return both paths."""
    png_path = out_base.with_suffix(".png")
    pdf_path = out_base.with_suffix(".pdf")
    try:
        out_base.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(png_path, dpi=200, bbox_inches="tight")
        fig.savefig(pdf_path, bbox_inches="tight")
    except OSError as exc:
        raise ReportError("cannot save figure {}: {}".format(out_base, exc)) from exc
    return [png_path, pdf_path]


def fmt_num(value, digits: int = 2) -> str:
    """Format a finite float with fixed digits; None becomes 'NA'."""
    if value is None or value == "":
        return "NA"
    return "{:.{d}f}".format(float(value), d=digits)


def parse_float(value):
    """Parse a CSV field into float or None for empty fields."""
    if value is None or str(value).strip() == "":
        return None
    return float(value)


def md_table(headers: list, rows: list) -> str:
    """Render a GitHub-flavored Markdown table with string cells."""
    lines = ["| " + " | ".join(str(h) for h in headers) + " |",
             "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        cells = [str(cell).replace("\n", " ") for cell in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)
