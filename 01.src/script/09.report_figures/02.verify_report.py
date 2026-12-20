#!/usr/bin/env python3
# ============================================================================
# File     : 02.verify_report.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Independent verification of stage 09 deliverables: report text
#            and recomputed key values, figures (PNG/PDF magic/sizes), map,
#            generation metadata, upstream 06-08 integrity, run_all dry-run,
#            final_audit completeness and shared-doc final state.
# Inputs   : stable upstream tables/JSON and stage 09 outputs (read-only).
# Outputs  : 05.results/09.report_figures/report_verification.json and
#            $RUN/artifacts.txt; exits non-zero on any failed check.
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : PYTHONDONTWRITEBYTECODE=1 \
#            PYTHON="$PWD/02.envs/ctdna_mrd_bench/bin/python" \
#            bash 01.src/script/lib/run_wrapper.sh 09.report_figures \
#            02.verify_report.py
# Notes    : Report status remains draft pending human final acceptance (G7).
# ============================================================================

from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True

from report_common import (
    REPORT_DATE,
    REPORT_STATUS,
    ReportError,
    find_project_root,
    load_paths,
    md5_file,
    read_json,
    register_artifacts,
    rel_posix,
    stage_result_dir,
    write_json,
)
from report_data import load_report_data
from report_verify_audit import run_audit_checks
from report_verify_checks import (
    check_figures,
    check_figure_table_map,
    check_generation_metadata,
    check_report_content,
    check_report_values,
    check_upstream_unchanged,
)


def _artifact_info(path: Path) -> dict:
    """Return md5 and bytes for an existing file (or missing marker)."""
    if not path.is_file():
        return {"exists": False}
    return {"exists": True, "md5": md5_file(path), "bytes": int(path.stat().st_size)}


def _collect_checks(data: dict, out_dir: Path, root: Path) -> tuple:
    """Collect all checks and figure metadata."""
    checks = []
    checks += check_report_content(data, out_dir)
    checks += check_report_values(data, out_dir)
    fig_checks, figures = check_figures(out_dir)
    checks += fig_checks
    checks += check_generation_metadata(data, out_dir)
    checks += check_figure_table_map(data, out_dir)
    checks += check_upstream_unchanged(data)
    checks += run_audit_checks(data, out_dir, root)
    return checks, figures


def _build_payload(data: dict, out_dir: Path, checks: list, figures: dict) -> dict:
    """Assemble report_verification.json payload."""
    n_failed = sum(1 for c in checks if not c["passed"])
    report_path = out_dir / "report_draft_zh.md"
    map_path = out_dir / "figure_table_map.csv"
    audit_path = out_dir / "final_audit.json"
    audit = read_json(audit_path) if audit_path.is_file() else {}
    return {
        "schema_version": "1.0",
        "stage": "09.report_figures",
        "generated_date": REPORT_DATE,
        "verifier": "02.verify_report.py",
        "report_status": REPORT_STATUS,
        "config": data["snapshot"],
        "checks": checks,
        "summary": {
            "n_checks": len(checks),
            "n_passed": len(checks) - n_failed,
            "n_failed": n_failed,
            "all_passed": n_failed == 0,
        },
        "all_passed": n_failed == 0,
        "figures": figures,
        "report": _artifact_info(report_path),
        "figure_table_map": _artifact_info(map_path),
        "final_audit": {**_artifact_info(audit_path),
                        "G7_status": audit.get("acceptance_G1_G7", {}).get("G7", {})
                        if isinstance(audit, dict) else {}},
        "run_all_dry_run": next(
            (c["evidence"] for c in checks if c["name"] == "run_all_dry_run"), {}),
        "upstream_source_md5s": {data["rel"][k]: data["md5"][k] for k in sorted(data["rel"])},
    }


def _print_summary(checks: list, payload: dict) -> None:
    """Print per-check status and overall verification summary."""
    for check in checks:
        print("[{}] {}: {}".format(
            "PASS" if check["passed"] else "FAIL", check["name"],
            str(check["evidence"])[:300]))
    summary = payload["summary"]
    print("Summary: {} passed, {} failed, all_passed={}".format(
        summary["n_passed"], summary["n_failed"], summary["all_passed"]))


def main() -> int:
    """Run independent verification and write report_verification.json."""
    root = find_project_root()
    paths = load_paths(root)
    out_dir = stage_result_dir(root, paths, "09")
    data = load_report_data(root, paths)
    checks, figures = _collect_checks(data, out_dir, root)
    payload = _build_payload(data, out_dir, checks, figures)
    out_path = out_dir / "report_verification.json"
    write_json(out_path, payload)
    register_artifacts(root, [rel_posix(out_path, root)])
    _print_summary(checks, payload)
    return 0 if payload["all_passed"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ReportError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(2)
