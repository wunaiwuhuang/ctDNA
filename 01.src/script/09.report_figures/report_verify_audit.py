#!/usr/bin/env python3
# ============================================================================
# File     : report_verify_audit.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Independent verification of run_all --dry-run plan, final_audit
#            completeness and shared-document status consistency.
# Inputs   : project root, data dict, files under 05.results/09.report_figures.
# Outputs  : list of check records; no files written directly.
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : checks = run_audit_checks(data, out_dir, root)
# Notes    : Dry-run is executed with a clean environment and verified to
#            write nothing under 99.temp.
# ============================================================================

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from report_common import read_json


SCRIPT_RE = re.compile(r"^\d{2}\.[A-Za-z0-9_]+\.py$")


def _check(name: str, passed: bool, evidence) -> dict:
    """Create one uniform check record."""
    return {"name": name, "passed": bool(passed), "evidence": evidence}


def _expected_commands(root: Path, paths: dict) -> list:
    """Build expected (stage_name, script_name) pairs from stage directories."""
    expected = []
    for stage_key in ("00", "01", "02", "03", "04", "05", "06", "07", "08", "09"):
        stage_name = paths["stages"][stage_key]
        stage_dir = root / paths["dirs"]["scripts"] / stage_name
        scripts = sorted(p.name for p in stage_dir.glob("*.py") if SCRIPT_RE.match(p.name))
        scripts = [s for s in scripts if s != "03.run_all.py"]
        for script in scripts:
            expected.append((stage_name, script))
    return expected


def _run_dry(args: list, root: Path) -> subprocess.CompletedProcess:
    """Run 03.run_all.py --dry-run in a no-write-checked environment."""
    script = root / "01.src/script/09.report_figures/03.run_all.py"
    env = dict(os.environ)
    env["PROJECT_ROOT"] = str(root)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, str(script)] + args,
        cwd=str(root), env=env, capture_output=True, text=True, timeout=120,
    )


def _temp_snapshot(root: Path) -> list:
    """Return sorted relative paths under 99.temp."""
    temp = root / "99.temp"
    if not temp.is_dir():
        return []
    return sorted(str(p.relative_to(temp)) for p in temp.rglob("*"))


def check_run_all_dry_run(root: Path, paths: dict) -> list:
    """Verify run_all --dry-run exits 0, prints full plan, and writes nothing."""
    before = _temp_snapshot(root)
    proc = _run_dry(["--dry-run"], root)
    after = _temp_snapshot(root)
    expected = _expected_commands(root, paths)
    lines = [line for line in proc.stdout.splitlines() if line.startswith("[")]
    joined = "\n".join(lines)
    missing = [name for _stage, name in expected
               if " " + name not in joined]
    self_called = any("03.run_all.py" in line for line in lines)
    wrapper_count = joined.count("01.src/script/lib/run_wrapper.sh")
    ok = (proc.returncode == 0 and not missing and not self_called and
          wrapper_count == len(expected) and before == after)
    check1 = _check("run_all_dry_run", ok, {
        "exit_code": proc.returncode,
        "expected_commands": len(expected),
        "printed_commands": wrapper_count,
        "missing": missing,
        "self_called": self_called,
        "temp_unchanged": before == after,
        "stderr": proc.stderr.strip()[:300],
    })
    proc2 = _run_dry(["--stages", "06,07,08", "--parallel", "--dry-run"], root)
    par_lines = [ln for ln in proc2.stdout.splitlines() if ln.startswith("[")]
    par_ok = (proc2.returncode == 0 and par_lines and
              all("PARALLEL" in ln for ln in par_lines) and
              all(any(stage in ln for stage in ("06.exp1_benchmark", "07.exp2_chip_filter",
                                                "08.exp3_fn_attribution")) for ln in par_lines))
    check2 = _check("run_all_dry_run_parallel_subset", par_ok, {
        "exit_code": proc2.returncode,
        "n_commands": len(par_lines),
        "sample": par_lines[:1],
    })
    return [check1, check2]


def check_final_audit(data: dict, out_dir: Path) -> list:
    """Verify final_audit.json/md completeness and required acceptance fields."""
    path = out_dir / "final_audit.json"
    md_path = out_dir / "final_audit.md"
    if not path.is_file() or not md_path.is_file():
        return [_check("final_audit", False, "missing final_audit.json or final_audit.md")]
    audit = read_json(path)
    problems = []
    for key in ("schema_version", "generated_date", "report_status", "config_snapshot",
                "stages", "validator", "storage", "acceptance_G1_G7",
                "artifact_source_mapping", "run_records", "known_limitations",
                "compliance", "provenance_evidence"):
        if key not in audit:
            problems.append("missing_key:" + key)
    status = str(audit.get("report_status", ""))
    if "待人类最终验收" not in status and "G7" not in status:
        problems.append("report_status_not_pending_G7")
    stages = audit.get("stages", {})
    if isinstance(stages, dict):
        stage_keys = list(stages.keys())
        stage_text = " ".join(str(v) for v in stages.values())
    else:
        stage_keys = [str(s.get("stage", "")) for s in stages]
        stage_text = " ".join(str(s.get("status", "")) for s in stages)
    for key in ("00", "01", "02", "03", "04", "05", "06", "07", "08", "09"):
        if not any(key in k for k in stage_keys):
            problems.append("missing_stage:" + key)
    if "complete" not in stage_text and "已完成" not in stage_text:
        problems.append("stage_status_not_complete")
    storage = audit.get("storage", {})
    if storage.get("within_soft_limit") is not True or storage.get("within_hard_limit") is not True:
        problems.append("storage_limits_not_passed")
    validator = audit.get("validator", {})
    if validator.get("result") != "PASS" or validator.get("failed") != 0 \
            or validator.get("warnings") != 0:
        problems.append("validator_not_pass_86_0_0")
    acceptance = audit.get("acceptance_G1_G7", {})
    for g in ("G1", "G2", "G3", "G4", "G5", "G6", "G7"):
        if g not in acceptance:
            problems.append("missing_" + g)
    g7 = str(acceptance.get("G7", {}).get("status", "")) if isinstance(acceptance.get("G7"), dict) \
        else str(acceptance.get("G7", ""))
    if "pending" not in g7.lower() and "待" not in g7:
        problems.append("G7_not_pending")
    if "figure_table_map" not in str(audit.get("artifact_source_mapping", "")):
        problems.append("mapping_missing_figure_table_map")
    runs = audit.get("run_records", {})
    if not isinstance(runs, dict) or "historical_failed_runs" not in runs:
        problems.append("run_records_incomplete")
    if not audit.get("known_limitations"):
        problems.append("known_limitations_empty")
    compliance = audit.get("compliance", {})
    if compliance.get("stage_09_no_external_writes") is not True:
        problems.append("stage09_external_write_flag")
    if not md_path.read_text(encoding="utf-8").strip():
        problems.append("final_audit_md_empty")
    return [_check("final_audit", not problems, {"problems": problems[:20]})]


def check_shared_docs(root: Path) -> list:
    """Verify shared documentation reflects final 00-09 state and pending G7."""
    required = {
        "README.md": ["00–09", "G7", "待人类最终验收", "REPRODUCE.md"],
        "00.topInfo/README.md": ["06.exp1_benchmark", "09.report_figures", "G7"],
        "00.topInfo/02.activedoc/README.md": ["T-EXP1-001", "T-EXP2-001", "T-EXP3-001", "T-REPORT-001"],
        "01.src/README.md": ["06.exp1_benchmark", "09.report_figures", "G7"],
        "01.src/script/README.md": ["06.exp1_benchmark", "09.report_figures", "已完成"],
        "01.src/script/AUDIT.md": ["06.exp1_benchmark", "09.report_figures", "report_draft_zh.md"],
        "05.results/README.md": ["06.exp1_benchmark", "09.report_figures", "report_draft_zh.md"],
        "00.topInfo/02.activedoc/PROGRESS.md": ["T-EXP1-001", "T-EXP2-001", "T-EXP3-001", "T-REPORT-001"],
        "00.topInfo/01.config/README.md": ["已安装", "D015"],
        "01.src/script/09.report_figures/README.md": ["report_draft_zh.md", "figure_table_map", "G7"],
        "01.src/script/09.report_figures/AUDIT.md": ["report_verification.json", "final_audit.json", "G7"],
        "05.results/09.report_figures/README.md": ["report_draft_zh.md", "final_audit.json", "G7"],
    }
    missing = []
    forbidden = []
    for rel, tokens in required.items():
        p = root / rel
        if not p.is_file():
            missing.append(rel)
            continue
        text = p.read_text(encoding="utf-8")
        for token in tokens:
            if token not in text:
                missing.append("{}::{}".format(rel, token))
    for rel in ("README.md", "01.src/script/README.md", "01.src/script/AUDIT.md",
                "05.results/README.md", "00.topInfo/01.config/README.md"):
        p = root / rel
        if p.is_file():
            text = p.read_text(encoding="utf-8")
            for bad in ("待实现（下一阶段）", "06–09 阶段仍为 README/AUDIT 骨架",
                        "当前未安装", "环境尚未安装"):
                if bad in text:
                    forbidden.append("{}::{}".format(rel, bad))
    return [_check("shared_docs_final_state", not missing and not forbidden,
                   {"missing": missing[:20], "forbidden": forbidden[:20]})]


def run_audit_checks(data: dict, out_dir: Path, root: Path) -> list:
    """Run all audit-layer verification checks."""
    checks = []
    checks += check_run_all_dry_run(root, data["paths"])
    checks += check_final_audit(data, out_dir)
    checks += check_shared_docs(root)
    return checks
