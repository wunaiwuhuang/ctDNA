#!/usr/bin/env python3
# ============================================================================
# File     : report_verify_checks.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Independent verification checks for stage 09 report content,
#            figure files, figure_table_map, generation metadata and upstream
#            stability/row-count integrity.
# Inputs   : data dict and files under 05.results/09.report_figures.
# Outputs  : list of check records (dicts); no files written directly.
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : checks = run_content_checks(data, out_dir, root)
# Notes    : Key report values are recomputed from CSV/JSON tables before
#            matching, never trusted from the report text itself.
# ============================================================================

from __future__ import annotations

import csv
import re
import struct
from pathlib import Path

from report_common import ReportError, fmt_num, md5_file, read_json
from report_data import (
    EXPECTED_ROWS,
    exp1a_row,
    exp1b_summary,
    exp2_all_rows,
    exp3_cal_summary,
    exp3_m3a_window,
)
from report_map import FIGURE_SPECS

REQUIRED_FIGURES = ["exp1_lod95", "exp1b_sensitivity", "exp2_chip_benefit",
                    "exp3_fn_phase", "exp3_tf_star", "feature_importance",
                    "calibration_fpr"]
PNG_MIN_BYTES = 20000
PDF_MIN_BYTES = 5000


def _check(name: str, passed: bool, evidence) -> dict:
    """Create one uniform check record."""
    return {"name": name, "passed": bool(passed), "evidence": evidence}


def _png_info(path: Path) -> dict:
    """Read PNG signature and IHDR width/height without extra libraries."""
    raw = path.read_bytes()
    ok = raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR"
    width = height = 0
    if ok and len(raw) >= 24:
        width, height = struct.unpack(">II", raw[16:24])
    return {"magic_ok": ok, "width": width, "height": height, "bytes": len(raw)}


def _pdf_info(path: Path) -> dict:
    """Check PDF header/EOF markers and return byte size."""
    raw = path.read_bytes()
    return {
        "magic_ok": raw.startswith(b"%PDF-"),
        "eof_ok": b"%%EOF" in raw[-2048:],
        "bytes": len(raw),
    }


def check_report_content(data: dict, out_dir: Path) -> list:
    """Verify report existence, sections, status, values and no placeholders."""
    report = out_dir / "report_draft_zh.md"
    checks = []
    if not report.is_file():
        return [_check("report_exists", False, "missing report_draft_zh.md")]
    text = report.read_text(encoding="utf-8")
    checks.append(_check("report_exists", len(text) > 5000,
                         {"bytes": report.stat().st_size, "lines": len(text.splitlines())}))
    snap = data["snapshot"]
    headings = ["## 摘要", "## 方法", "## 结果", "## 讨论与结论", "## 复现摘要", "局限与展望"]
    meta_ok = all(h in text for h in headings) and "2026-12-17" in text and \
        "初稿，待人类最终验收（G7）" in text and snap["workflow_md5"] in text and \
        snap["pipeline_md5"] in text and snap["paths_md5"] in text
    checks.append(_check("report_sections_and_meta", meta_ok,
                         {"headings": {h: (h in text) for h in headings}}))
    bad = re.findall(r"(?i)\b(?:TODO|TBD|FIXME|placeholder)\b|占位|待补充|待实现", text)
    checks.append(_check("report_no_placeholders", not bad, {"matches": bad[:10]}))
    checks.append(_check("report_no_clinical_claim", "不声称临床诊断效能" in text,
                         {"phrase_found": "不声称临床诊断效能" in text}))
    return checks


def expected_key_tokens(data: dict) -> list:
    """Recompute key report tokens from stable tables/metadata."""
    m3a = exp1a_row(data, "clean", "M3a")
    m4a = exp1a_row(data, "complex", "M4a")
    m4b = exp1a_row(data, "complex", "M4b")
    m1b = exp1a_row(data, "complex", "M1b")
    m3c = exp1a_row(data, "complex", "M3c")
    s0_02 = next(r for r in exp2_all_rows(data) if r["strategy"] == "S0_none"
                 and float(r["tf"]) == 0.002)
    s0_04 = next(r for r in exp2_all_rows(data) if r["strategy"] == "S0_none"
                 and float(r["tf"]) == 0.004)
    cal2 = {r["strategy"]: r for r in data["table"]["exp2_calibration_fpr"]}
    win = exp3_m3a_window(data)
    cal3 = exp3_cal_summary(data)
    meta = data["docs"]["model_metadata"]
    return [
        "14/16", "320", str(exp1b_summary(data)["ok"]),
        str(exp1b_summary(data)["boundary_gt_max"]),
        fmt_num(m3a["lod95_ppm"], 2), fmt_num(m4a["lod95_ppm"], 2),
        fmt_num(m4b["lod95_ppm"], 2), fmt_num(m1b["empirical_fpr_test"], 4),
        fmt_num(m3c["empirical_fpr_test"], 4),
        "4/5", fmt_num(cal2["S0_none"]["test_fpr_chip"], 4),
        fmt_num(s0_02["sensitivity"], 3), fmt_num(s0_04["sensitivity"], 3),
        fmt_num(cal2["S0_none"]["uncalibrated_fpr"], 4),
        fmt_num(cal2["S3_wbc_3000x"]["uncalibrated_fpr"], 4), "241.973",
        fmt_num(win["sscs"]["share_phys"], 4), fmt_num(win["sscs"]["share_algo"], 4),
        fmt_num(win["duplex"]["share_phys"], 4), fmt_num(win["duplex"]["share_algo"], 4),
        fmt_num(win["sscs"]["sens_cond"], 4), fmt_num(win["duplex"]["sens_cond"], 4),
        "53/90", "37/90", fmt_num(cal3["max_test_fpr"], 4),
        "frac_loci_positive", fmt_num(meta["model_specs"]["M4b"]["gain"][5], 2),
        "A12", "2734", "480554", "0.5525", "msk_ch_2020", "not_in_tumor",
        "206608", "206615", "1,734", "REPRODUCE.md", "run_all",
    ]


def check_report_values(data: dict, out_dir: Path) -> list:
    """Verify recomputed measured values appear in the report text."""
    text = (out_dir / "report_draft_zh.md").read_text(encoding="utf-8")
    tokens = expected_key_tokens(data)
    missing = [token for token in tokens if token not in text]
    checks = [_check("report_key_values_recomputed", not missing,
                     {"n_tokens": len(tokens), "missing": missing})]
    fig_missing = []
    for base, _sources, _runs, _note in FIGURE_SPECS:
        both_named = base + ".png" in text and base + ".pdf" in text
        pair_named = base + ".png/pdf" in text
        if not (both_named or pair_named):
            fig_missing.append(base)
    checks.append(_check("report_figure_references", not fig_missing,
                         {"missing": fig_missing}))
    return checks


def check_figures(out_dir: Path) -> tuple:
    """Verify all PNG/PDF figures exist, pass size thresholds and magic bytes."""
    figures = {}
    problems = []
    for base in REQUIRED_FIGURES:
        png = out_dir / (base + ".png")
        pdf = out_dir / (base + ".pdf")
        if not png.is_file() or not pdf.is_file():
            problems.append(base + ":missing")
            continue
        pinfo = _png_info(png)
        dinfo = _pdf_info(pdf)
        if pinfo["bytes"] < PNG_MIN_BYTES or not pinfo["magic_ok"] \
                or pinfo["width"] < 800 or pinfo["height"] < 500:
            problems.append(base + ".png:invalid")
        if dinfo["bytes"] < PDF_MIN_BYTES or not dinfo["magic_ok"] or not dinfo["eof_ok"]:
            problems.append(base + ".pdf:invalid")
        figures[png.name] = {
            "md5": md5_file(png), "bytes": pinfo["bytes"],
            "png_width": pinfo["width"], "png_height": pinfo["height"],
        }
        figures[pdf.name] = {
            "md5": md5_file(pdf), "bytes": dinfo["bytes"],
            "pdf_magic": dinfo["magic_ok"], "pdf_eof": dinfo["eof_ok"],
        }
    check = _check("figures_present_and_valid", not problems, {"problems": problems})
    return [check], figures


def check_generation_metadata(data: dict, out_dir: Path) -> list:
    """Verify report_generation_metadata.json matches disk and config snapshot."""
    path = out_dir / "report_generation_metadata.json"
    if not path.is_file():
        return [_check("generation_metadata", False, "missing")]
    meta = read_json(path)
    bad = []
    if meta.get("config") != data["snapshot"]:
        bad.append("config_snapshot_mismatch")
    if meta.get("generated_date") != "2026-12-17" or "G7" not in meta.get("report_status", ""):
        bad.append("date_or_status_mismatch")
    for key, rec in meta.get("source_artifacts", {}).items():
        p = data["root"] / rec["rel_path"]
        if not p.is_file() or md5_file(p) != rec["md5"] or rec["md5"] != data["md5"][key]:
            bad.append("source:" + key)
    for name, rec in meta.get("artifacts", {}).items():
        p = out_dir / name
        if not p.is_file() or md5_file(p) != rec["md5"] or p.stat().st_size != rec["bytes"]:
            bad.append("artifact:" + name)
    return [_check("generation_metadata", not bad, {"problems": bad, "artifacts": len(meta.get("artifacts", {}))})]


def check_figure_table_map(data: dict, out_dir: Path) -> list:
    """Verify figure_table_map.csv rows, source paths/md5s and artifact digests."""
    path = out_dir / "figure_table_map.csv"
    if not path.is_file():
        return [_check("figure_table_map", False, "missing figure_table_map.csv")]
    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    bad = []
    artifacts_seen = set()
    if not rows:
        bad.append("empty")
    for idx, row in enumerate(rows):
        artifact = row.get("artifact", "")
        artifacts_seen.add(artifact)
        apath = data["root"] / row.get("path", "")
        if not row.get("artifact_md5") or not apath.is_file() or \
                md5_file(apath) != row["artifact_md5"] or \
                str(apath.stat().st_size) != row.get("artifact_bytes"):
            bad.append("artifact_md5:{}:{}".format(idx, artifact))
        sources = [s for s in row.get("source_artifacts", "").split(";") if s]
        md5s = [s for s in row.get("source_md5s", "").split(";") if s]
        if not sources or len(sources) != len(md5s):
            bad.append("sources_shape:{}".format(artifact))
            continue
        for src, digest in zip(sources, md5s):
            spath = data["root"] / src
            if not spath.is_file() or md5_file(spath) != digest:
                bad.append("source_md5:{}:{}".format(artifact, src))
        if row.get("generated_date") != "2026-12-17" or not row.get("source_run_ids"):
            bad.append("date_or_run_id:" + artifact)
    required = {base + ext for base in REQUIRED_FIGURES for ext in (".png", ".pdf")}
    required.add("report_draft_zh.md")
    missing = sorted(required - artifacts_seen)
    if missing:
        bad.append("missing_rows:" + ",".join(missing))
    upstream_rows = [r for r in rows if r["kind"].startswith("upstream_")]
    return [_check("figure_table_map", not bad,
                   {"n_rows": len(rows), "upstream_rows": len(upstream_rows),
                    "problems": bad[:20]})]


def check_upstream_unchanged(data: dict) -> list:
    """Verify 00-08 stable artifacts and row counts match recorded verification."""
    bad = []
    checks_by_stage = {
        "exp1_verification": ("artifacts", "md5"),
        "exp2_verification": ("validated_artifacts", "md5"),
        "exp3_verification": ("verified_artifacts", "md5"),
    }
    for key, (section, md5_key) in checks_by_stage.items():
        doc = data["docs"][key]
        recs = doc.get(section, {})
        items = recs.values() if isinstance(recs, dict) else recs
        count = 0
        for rec in items:
            rel = rec.get("rel_path") or rec.get("path")
            expected = rec.get(md5_key)
            if not rel or not expected:
                continue
            path = data["root"] / rel
            count += 1
            if not path.is_file() or md5_file(path) != expected:
                bad.append(rel)
        if count == 0:
            bad.append("no_records:" + key)
    for key, nrows in EXPECTED_ROWS.items():
        if len(data["table"][key]) != nrows:
            bad.append("rows:{}:{}".format(key, len(data["table"][key])))
    protected = {
        "04.RAWDATA/00.manifest/README.md": "9530557bbb8c56056a078a99aec0874e",
        "05.results/00.rawdata/rawdata_inventory.json": "18f1716ab8ce952e67beb28251e48f5d",
        "05.results/01.priors/priors.json": "e3f7bd694df2d0b14adb172853525410",
    }
    for rel, expected in protected.items():
        p = data["root"] / rel
        if not p.is_file() or md5_file(p) != expected:
            bad.append("protected:" + rel)
    return [_check("upstream_tables_and_protected_files_unchanged", not bad,
                   {"problems": bad[:20]})]
