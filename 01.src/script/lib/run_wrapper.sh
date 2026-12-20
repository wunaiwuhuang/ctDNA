#!/bin/bash
# ============================================================================
# File     : run_wrapper.sh
# Stage    : shared (01.src/script/lib/)
# Purpose  : Create one run directory (meta/status/exit_code/pid/manifest/notes),
#            run one stage script, keep the record truthful on INT/TERM/HUP.
# Inputs   : $1 stage dir, $2 script, rest = script args.
#            env PYTHON, PROJECT_HOST, RUN_INPUTS (optional).
# Outputs  : 05.results/<stage>/runs/<ts>-<script>/  + 01.src/logs/<ts>-<stage>-<script>.log
# Host     : any (project root is found by walking up; no absolute paths here)
# Usage    : bash 01.src/script/lib/run_wrapper.sh <stage> <script> [args...]
# Notes    : The child sees PROJECT_ROOT, RUN, RUN_ID and RUN_LOG.
#            Optional: RUN_INPUTS=<file> (validated, hashed into meta) and
#            $RUN/artifacts.txt (paths filled into manifest.tsv at the end).
#            SIGKILL cannot be trapped; a later inspection must amend that run.
# ============================================================================
set -u

die() { echo "ERROR: $*" >&2; exit 2; }

# --- project root: walk up until 00.topInfo and 05.results both exist ---------
_find_root() {
    local d i=0
    d="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || return 1
    while [ -n "$d" ] && [ "$d" != "/" ] && [ "$i" -lt 8 ]; do
        if [ -d "$d/00.topInfo" ] && [ -d "$d/05.results" ]; then
            printf '%s\n' "$d"
            return 0
        fi
        d="$(dirname "$d")"
        i=$((i + 1))
    done
    return 1
}

ROOT="$(_find_root)" || die "project root not found (need 00.topInfo + 05.results above this script)"

[ $# -ge 2 ] || die "usage: $0 <stage_dir> <script> [args...]"
STAGE="$1"
SCRIPT="$2"
shift 2
[ -d "$ROOT/01.src/script/$STAGE" ] || die "no such stage dir: 01.src/script/$STAGE"

PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null 2>&1 || die "interpreter not found: $PYTHON"

# --- host config: PROJECT_HOST, else the only paths_*.yaml, else refuse ------
CONFIG="$ROOT/00.topInfo/01.config"
HOST="${PROJECT_HOST:-}"
if [ -z "$HOST" ]; then
    cands=("$CONFIG"/paths_*.yaml)
    [ -f "${cands[0]}" ] || die "no paths_<host>.yaml in $CONFIG"
    [ "${#cands[@]}" -eq 1 ] || die "several paths_*.yaml exist; set PROJECT_HOST (have: ${cands[*]})"
    HOST="$(basename "${cands[0]}" .yaml)"
    HOST="${HOST#paths_}"
fi
PATHS="$CONFIG/paths_$HOST.yaml"
[ -f "$PATHS" ] || die "missing $PATHS (PROJECT_HOST=$HOST)"

PIPELINE="$CONFIG/pipeline.yaml"
[ -f "$PIPELINE" ] || die "missing $PIPELINE"

# Best-effort scalar reader: no PyYAML, matches an indented "key: value" line.
_yaml_scalar() {
    grep -m1 -E "^[[:space:]]+$2:[[:space:]]*" "$1" 2>/dev/null \
        | sed -E "s/^[[:space:]]+$2:[[:space:]]*//; s/[[:space:]]+#.*$//; s/^\"//; s/\"$//"
}

WF_REL="$(_yaml_scalar "$PATHS" workflow)"
[ -n "$WF_REL" ] || die "no project.workflow in $(basename "$PATHS")"
WF="$ROOT/$WF_REL"
[ -f "$WF" ] || die "workflow named in $(basename "$PATHS") not found: $WF_REL"

SEED="$(_yaml_scalar "$PIPELINE" seed)"
[ -n "$SEED" ] || die "no project.seed in $(basename "$PIPELINE") (G-QA-10: record it, do not default)"

_md5() { [ -f "$1" ] && md5sum "$1" | cut -d' ' -f1; }
_bytes() { stat -c %s "$1"; }
_rows() {
    case "$1" in
        *.tsv|*.csv|*.txt) wc -l < "$1" | tr -d ' ' ;;
        *) printf '' ;;
    esac
}

# --- inputs (optional): validate before anything is created -----------------
INPUT_LINES=''
if [ -n "${RUN_INPUTS:-}" ]; then
    [ -f "$RUN_INPUTS" ] || die "RUN_INPUTS file not found: $RUN_INPUTS"
    i=0
    while IFS= read -r rel; do
        [ -n "$rel" ] || continue
        case "$rel" in \#*) continue ;; esac
        f="$ROOT/$rel"
        [ -f "$f" ] || die "input missing: $rel"
        i=$((i + 1))
        INPUT_LINES="${INPUT_LINES}input.$i|$rel|$(_md5 "$f")|$(_bytes "$f")"$'\n'
    done < "$RUN_INPUTS"
fi

# --- run dir ----------------------------------------------------------------
BASE="${SCRIPT%.*}"
TS="$(date +%Y%m%d_%H%M%S)"
RUN="$ROOT/05.results/$STAGE/runs/$TS-$BASE"
SUFFIX=""
if [ -e "$RUN" ]; then
    n=2
    while [ -e "$RUN-$n" ]; do n=$((n + 1)); done
    RUN="$RUN-$n"
    SUFFIX="-$n"
fi
RUN_ID="$(basename "$RUN")"
LOG="$ROOT/01.src/logs/$TS-$STAGE-$BASE$SUFFIX.log"

mkdir -p "$RUN" || die "cannot create $RUN"
mkdir -p "$(dirname "$LOG")" || die "cannot create log directory"
printf 'artifact\tpath\tmd5\tbytes\trows\n' > "$RUN/manifest.tsv"
printf '# notes\n\n' > "$RUN/notes.md"

meta() { printf '%s=%s\n' "$1" "$2" >> "$RUN/meta.txt"; }

if [ -n "$INPUT_LINES" ]; then
    while IFS='|' read -r key rel md5 bytes; do
        [ -n "$key" ] || continue
        meta "$key" "$rel md5=$md5 bytes=$bytes"
    done <<< "$INPUT_LINES"
fi

# --- context snapshot -------------------------------------------------------
meta script "$SCRIPT"
meta stage "$STAGE"
meta run_id "$RUN_ID"
meta host "$HOST"
meta user "$(id -un)"
meta root "$ROOT"
meta workdir "$ROOT/01.src/script/$STAGE"
meta start "$(date -Iseconds)"
meta command "$(printf '%q ' "$PYTHON" "$SCRIPT" "$@")"
meta interpreter "$(command -v "$PYTHON")"
meta interpreter_version "$("$PYTHON" --version 2>&1 | head -n1)"
meta log "$LOG"
meta paths_file "$PATHS"
meta paths_md5 "$(_md5 "$PATHS")"
meta pipeline_file "$PIPELINE"
meta pipeline_md5 "$(_md5 "$PIPELINE")"
meta workflow_file "$WF"
meta workflow_md5 "$(_md5 "$WF")"
meta seed "$SEED"
for t in "$CONFIG"/*.tsv; do
    [ -f "$t" ] || continue
    meta "frozen.$(basename "$t")" "$(_md5 "$t")"
done

echo running > "$RUN/status"

# --- run --------------------------------------------------------------------
_child=0
_on_signal() {
    local name="$1" code="$2"
    if [ "$_child" -ne 0 ]; then
        kill "$_child" 2>/dev/null
        wait "$_child" 2>/dev/null
        _child=0
    fi
    echo "$code" > "$RUN/exit_code"
    echo interrupted > "$RUN/status"
    meta end "$(date -Iseconds)"
    meta duration_s "$SECONDS"
    meta exit_code "$code"
    meta status interrupted
    {
        echo "- signal=$name"
        echo "- log=$LOG"
    } >> "$RUN/notes.md"
    exit "$code"
}
trap '_on_signal INT 130' INT
trap '_on_signal TERM 143' TERM
trap '_on_signal HUP 129' HUP

cd "$ROOT/01.src/script/$STAGE" || die "cannot enter 01.src/script/$STAGE"

# The child learns where to put artifacts.txt from these.
export PROJECT_ROOT="$ROOT"
export RUN="$RUN"
export RUN_ID="$RUN_ID"
export RUN_LOG="$LOG"
# Stage scripts import the shared library as `from lib import ...`.
export PYTHONPATH="$ROOT/01.src/script${PYTHONPATH:+:$PYTHONPATH}"

SECONDS=0
"$PYTHON" "$SCRIPT" "$@" > "$LOG" 2>&1 &
_child=$!
echo "$_child" > "$RUN/pid"

wait "$_child"
CODE=$?
_child=0

echo "$CODE" > "$RUN/exit_code"
if [ "$CODE" -eq 0 ]; then
    echo finished > "$RUN/status"
else
    echo failed > "$RUN/status"
    {
        echo "- exit_code=$CODE"
        echo "- log=$LOG"
    } >> "$RUN/notes.md"
fi
meta end "$(date -Iseconds)"
meta duration_s "$SECONDS"
meta exit_code "$CODE"
meta status "$(cat "$RUN/status")"

# --- manifest (optional): fill from artifacts.txt ---------------------------
if [ -f "$RUN/artifacts.txt" ]; then
    while IFS= read -r rel; do
        [ -n "$rel" ] || continue
        case "$rel" in \#*) continue ;; esac
        f="$ROOT/$rel"
        if [ -f "$f" ]; then
            printf '%s\t%s\t%s\t%s\t%s\n' \
                "$(basename "$f")" "$rel" "$(_md5 "$f")" "$(_bytes "$f")" "$(_rows "$f")" \
                >> "$RUN/manifest.tsv"
        else
            echo "- missing artifact: $rel" >> "$RUN/notes.md"
        fi
    done < "$RUN/artifacts.txt"
else
    echo "- artifacts.txt absent: manifest.tsv holds only the header" >> "$RUN/notes.md"
fi

exit "$CODE"
