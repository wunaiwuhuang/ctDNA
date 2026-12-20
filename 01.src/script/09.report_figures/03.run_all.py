#!/usr/bin/env python3
# ============================================================================
# File     : 03.run_all.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : One-command reproduction driver: print (--dry-run) or execute
#            all stage 00-09 production/verification wrapper commands in order,
#            with optional stage range/list and optional 06/07/08 parallelism.
# Inputs   : $PROJECT_ROOT (or root discovered by walking up), paths registry
#            (env python location, stage directories), stage script files.
# Outputs  : --dry-run prints the full command plan without touching disk;
#            normal run launches run_wrapper.sh commands and updates results
#            via the stage scripts (does NOT call itself).
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : python3 01.src/script/09.report_figures/03.run_all.py --dry-run
#            python3 .../03.run_all.py --start 06 --end 09 --parallel
# Notes    : Stages 00-05 run sequentially; with --parallel, selected stages
#            among 06/07/08 run concurrently, then 09 runs after they finish.
# ============================================================================

from __future__ import annotations

import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True

from report_common import ReportError, find_project_root, load_paths, rel_posix, stage_result_dir

SCRIPT_RE = re.compile(r"^\d{2}\.[A-Za-z0-9_]+\.py$")
MPL_DIR_NAMES = {"06": "mpl_exp1", "07": "mpl_exp2", "08": "mpl_exp3", "09": "mpl_report"}
STAGE_ORDER = ["00", "01", "02", "03", "04", "05", "06", "07", "08", "09"]
PARALLEL_CANDIDATES = {"06", "07", "08"}


def stage_scripts(root: Path, paths: dict, stage_key: str) -> list:
    """Return ordered public stage scripts (wrapper arguments) for one stage."""
    stage_name = paths["stages"][stage_key]
    stage_dir = root / paths["dirs"]["scripts"] / stage_name
    if not stage_dir.is_dir():
        raise ReportError("missing stage script directory: {}".format(stage_name))
    scripts = sorted(p.name for p in stage_dir.glob("*.py") if SCRIPT_RE.match(p.name))
    scripts = [name for name in scripts if name != "03.run_all.py"]
    if not scripts:
        raise ReportError("no stage scripts found in {}".format(stage_name))
    return scripts


def parse_selected_stages(args) -> list:
    """Resolve --stages or --start/--end into an ordered unique stage list."""
    if args.stages:
        raw = [part.strip() for part in args.stages.split(",") if part.strip()]
        selected = []
        for item in raw:
            key = item.split(".")[0]
            if key not in STAGE_ORDER:
                raise ReportError("unknown stage in --stages: {}".format(item))
            if key not in selected:
                selected.append(key)
        return [key for key in STAGE_ORDER if key in selected]
    start = args.start.split(".")[0]
    end = args.end.split(".")[0]
    if start not in STAGE_ORDER or end not in STAGE_ORDER:
        raise ReportError("--start/--end must be stage keys 00..09")
    if STAGE_ORDER.index(start) > STAGE_ORDER.index(end):
        raise ReportError("--start must not be after --end")
    return STAGE_ORDER[STAGE_ORDER.index(start):STAGE_ORDER.index(end) + 1]


def mpl_dir_for(root: Path, stage_key: str) -> Path:
    """Return project-local MPLCONFIGDIR path for a stage."""
    name = MPL_DIR_NAMES.get(stage_key, "mpl_stage_{}".format(stage_key))
    return root / "99.temp" / name


def build_env(root: Path, paths: dict, stage_key: str) -> dict:
    """Build subprocess environment pointing PYTHON to the project env."""
    python_rel = Path(paths["envs"]["ctdna_mrd_bench"]) / "bin" / "python"
    python_abs = (root / python_rel).resolve()
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHON"] = str(python_abs)
    env["MPLCONFIGDIR"] = str(mpl_dir_for(root, stage_key))
    env["PROJECT_ROOT"] = str(root)
    return env


def build_tasks(root: Path, paths: dict, selected: list) -> list:
    """Build task dictionaries for selected stages in deterministic order."""
    tasks = []
    for stage_key in selected:
        stage_name = paths["stages"][stage_key]
        for script in stage_scripts(root, paths, stage_key):
            tasks.append({
                "stage_key": stage_key,
                "stage_name": stage_name,
                "script": script,
                "mpl_dir": mpl_dir_for(root, stage_key),
                "group": "parallel" if stage_key in PARALLEL_CANDIDATES else "sequential",
            })
    return tasks


def command_argv(task: dict) -> list:
    """Return wrapper command argv for one task (cwd = project root)."""
    return ["bash", "01.src/script/lib/run_wrapper.sh", task["stage_name"], task["script"]]


def format_command(task: dict, paths: dict) -> str:
    """Format a shell-like command line with required env prefixes for logs."""
    python_rel = (Path(paths["envs"]["ctdna_mrd_bench"]) / "bin" / "python").as_posix()
    mpl_rel = "$PWD/99.temp/{}".format(task["mpl_dir"].name)
    argv = command_argv(task)
    return "PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR={} PYTHON={} {}".format(
        mpl_rel, python_rel, " ".join(shlex.quote(part) for part in argv)
    )


def print_plan(tasks: list, paths: dict, parallel: bool) -> None:
    """Print the complete command plan for --dry-run (no filesystem writes)."""
    print("ctDNA_Toolbench run_all plan (dry-run; no files written)")
    print("stage_count={} task_count={} parallel_06_07_08={}".format(
        len({t["stage_key"] for t in tasks}), len(tasks), parallel))
    for idx, task in enumerate(tasks, 1):
        prefix = "PARALLEL" if parallel and task["group"] == "parallel" else "SEQ"
        print("[{:02d}] {} {}: {}".format(idx, prefix, task["stage_key"], format_command(task, paths)))
    print("Note: within each stage scripts run in listed order; with --parallel stages 06/07/08 "
          "run concurrently while each stage's scripts stay ordered. Stage 09 scripts are "
          "01.generate_report_figures.py and 02.verify_report.py; 03.run_all.py never calls itself.")


def execute_task(root: Path, paths: dict, task: dict) -> int:
    """Create a project-local MPL cache dir, run one wrapper task, clean cache."""
    env = build_env(root, paths, task["stage_key"])
    mpl_dir = task["mpl_dir"]
    if not str(mpl_dir.resolve()).startswith(str((root / "99.temp").resolve())):
        raise ReportError("MPLCONFIGDIR is outside 99.temp: {}".format(mpl_dir))
    os.makedirs(mpl_dir, exist_ok=True)
    try:
        print("RUN {}: {}".format(task["stage_key"], format_command(task, paths)), flush=True)
        completed = subprocess.run(command_argv(task), cwd=str(root), env=env)
        return int(completed.returncode)
    finally:
        if mpl_dir.exists():
            shutil.rmtree(mpl_dir, ignore_errors=True)


def _run_stage_group(root: Path, paths: dict, stage_tasks: list) -> int:
    """Run all scripts of one stage sequentially in order."""
    for task in stage_tasks:
        code = execute_task(root, paths, task)
        if code != 0:
            print("FAILED stage={} script={} exit={}".format(
                task["stage_key"], task["script"], code), file=sys.stderr)
            return code
    return 0


def run_selected(root: Path, paths: dict, tasks: list, parallel: bool) -> int:
    """Execute tasks sequentially; with --parallel run 06/07/08 stages concurrently."""
    if not parallel:
        for task in tasks:
            code = execute_task(root, paths, task)
            if code != 0:
                print("FAILED stage={} script={} exit={}".format(
                    task["stage_key"], task["script"], code), file=sys.stderr)
                return code
        return 0
    seq_before = [t for t in tasks if t["stage_key"] in ("00", "01", "02", "03", "04", "05")]
    par_tasks = [t for t in tasks if t["group"] == "parallel"]
    seq_after = [t for t in tasks if t["stage_key"] == "09"]
    for task in seq_before:
        code = execute_task(root, paths, task)
        if code != 0:
            return code
    if par_tasks:
        by_stage = {}
        for task in par_tasks:
            by_stage.setdefault(task["stage_key"], []).append(task)
        groups = [by_stage[key] for key in sorted(by_stage)]
        with ThreadPoolExecutor(max_workers=len(groups)) as pool:
            futures = [pool.submit(_run_stage_group, root, paths, group) for group in groups]
            codes = [future.result() for future in futures]
        if any(code != 0 for code in codes):
            return next(code for code in codes if code != 0)
    for task in seq_after:
        code = execute_task(root, paths, task)
        if code != 0:
            return code
    return 0


def parse_args(argv=None):
    """Parse command-line options for run_all."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="print command plan without writing")
    parser.add_argument("--start", default="00", help="first stage key (default 00)")
    parser.add_argument("--end", default="09", help="last stage key (default 09)")
    parser.add_argument("--stages", default="", help="comma-separated stage keys/names (overrides start/end)")
    parser.add_argument("--parallel", action="store_true",
                        help="run selected stages among 06/07/08 concurrently after 05")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    """Entry point for dry-run plan or sequential/parallel reproduction."""
    args = parse_args(argv)
    root = find_project_root()
    paths = load_paths(root)
    selected = parse_selected_stages(args)
    tasks = build_tasks(root, paths, selected)
    if args.dry_run:
        print_plan(tasks, paths, args.parallel)
        return 0
    python_path = root / paths["envs"]["ctdna_mrd_bench"] / "bin" / "python"
    if not python_path.is_file():
        raise ReportError("environment python not found: {}".format(python_path))
    return run_selected(root, paths, tasks, args.parallel)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ReportError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(2)
