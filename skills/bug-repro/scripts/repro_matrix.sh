#!/usr/bin/env bash
# Run one filtered Unity test across a matrix of environment variables and print a result table.
#
# usage: repro_matrix.sh --project DIR --filter TEST [--platform playmode|editmode]
#            [--vary NAME=v1,v2,...]... [--repeat N] [--out DIR] [--runner PATH] [--timeout SEC]
#            [--max-runs N] [--dry-run]
#
# The repro test templates read their knobs from environment variables with defaults
# (REPRO_SEED, REPRO_FPS, REPRO_TIMESCALE, REPRO_ROUND ...). Each --vary adds one axis; the script runs the
# cartesian product (one Unity run each) with those variables exported, e.g.
#   repro_matrix.sh --project P --filter ReproPlayModeTest --vary REPRO_FPS=30,60,144 --vary REPRO_SEED=1,2
# --repeat N runs every combination N times (flake rate; results are labelled ...#k).
# Results XMLs land in --out (default <project>/Logs/harness/repro/matrix-<ts>/), one per run.
# --runner is the command that runs headless-ops unity.sh (default: the sibling headless-ops/scripts/unity.sh);
# it is called as  RUNNER --project P test PLATFORM --filter F --results X.xml --timeout T
# --max-runs (default 24) refuses a matrix larger than N runs. --dry-run prints the commands and exits 0.
# Output: table (run, result, first failure line), "FAIL RATE: red/ran", last line "RESULT: OK|FAIL ...".
# Exit: 0 table printed (red or green), 1 no run produced a result, 3 usage error.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
PROJECT=""; FILTER=""; PLATFORM="playmode"; REPEAT=1; OUT=""; TIMEOUT=1800; MAXRUNS=24; DRY=0
RUNNER="$HERE/../../headless-ops/scripts/unity.sh"
AXES=()
die() { echo "usage error: $*" >&2; exit 3; }
while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) sed -n '2,/^set -u/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
    --project) PROJECT="${2:?}"; shift 2 ;;
    --filter) FILTER="${2:?}"; shift 2 ;;
    --platform) PLATFORM="${2:?}"; shift 2 ;;
    --vary) case "${2:?}" in *=*) AXES+=("$2") ;; *) die "--vary needs NAME=v1,v2" ;; esac; shift 2 ;;
    --repeat) REPEAT="${2:?}"; shift 2 ;;
    --out) OUT="${2:?}"; shift 2 ;;
    --runner) RUNNER="${2:?}"; shift 2 ;;
    --timeout) TIMEOUT="${2:?}"; shift 2 ;;
    --max-runs) MAXRUNS="${2:?}"; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    *) die "unknown argument $1" ;;
  esac
done
[ -n "$PROJECT" ] || die "--project is required"
[ -n "$FILTER" ] || die "--filter is required"
case "$PLATFORM" in playmode|editmode) ;; *) die "--platform must be playmode or editmode" ;; esac
case "$REPEAT" in ''|*[!0-9]*|0) die "--repeat must be a positive integer" ;; esac
[ -n "$OUT" ] || OUT="$PROJECT/Logs/harness/repro/matrix-$(date +%Y%m%d-%H%M%S)"

# Build the cartesian product: each combo is a string "A=1 B=2" (values must not contain spaces).
COMBOS=("")
for axis in ${AXES[@]+"${AXES[@]}"}; do
  name="${axis%%=*}"; vals="${axis#*=}"
  case "$name" in *[!A-Za-z0-9_]*|"") die "bad variable name '$name'" ;; esac
  NEW=()
  IFS=',' read -r -a VS <<< "$vals"
  for c in "${COMBOS[@]}"; do
    for v in "${VS[@]}"; do NEW+=("${c:+$c }$name=$v"); done
  done
  COMBOS=("${NEW[@]}")
done
TOTAL=$(( ${#COMBOS[@]} * REPEAT ))
[ "$TOTAL" -le "$MAXRUNS" ] || die "matrix has $TOTAL runs, more than --max-runs $MAXRUNS"

XMLS=(); RAN=0
for combo in "${COMBOS[@]}"; do
  for k in $(seq 1 "$REPEAT"); do
    label="${combo:-default}"; label="${label// /_}"
    [ "$REPEAT" -gt 1 ] && label="$label#$k"
    safe="$(echo "$label" | tr -c 'A-Za-z0-9_=.,#-\n' '_')"
    xml="$OUT/$safe.xml"
    envs=(); [ -n "$combo" ] && read -r -a envs <<< "$combo"
    cmd=("$RUNNER" --project "$PROJECT" test "$PLATFORM" --filter "$FILTER" --results "$xml" --timeout "$TIMEOUT")
    if [ "$DRY" = 1 ]; then
      echo "DRY-RUN: ${combo:+env $combo }${cmd[*]}"
      continue
    fi
    mkdir -p "$OUT"
    echo ">> run $((++RAN))/$TOTAL $label" >&2
    env ${envs[@]+"${envs[@]}"} "${cmd[@]}" > "$OUT/$safe.log" 2>&1
    XMLS+=("$xml")
  done
done
if [ "$DRY" = 1 ]; then echo "RESULT: OK dry-run $TOTAL runs"; exit 0; fi

python3 "$HERE/check_signature.py" --table "${XMLS[@]}" --test "$FILTER" | tee "$OUT/table.txt"
rc=${PIPESTATUS[0]}
echo "results: $OUT"
if [ "$rc" -ne 0 ]; then echo "RESULT: FAIL no run produced a results file ($OUT)"; exit 1; fi
echo "RESULT: OK $TOTAL runs ($(grep -c ' RED ' "$OUT/table.txt") red)"
exit 0
