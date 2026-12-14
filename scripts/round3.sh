#!/bin/bash
# Round 3, unattended (docs/DECISIONS.md 2026-12-14 night): one batch of 45 fresh cards (seed 2026112103),
# three arms, two model loads (bf16 and FP8 KV cannot share a load):
#   load 1, bf16 KV: p8_lol (control) and p8_lol_ms (p8_lol + Moral Stories seeds)   -> data/rounds/r3/
#   load 2, FP8 KV:  p8_lol_fp8 (same spec as p8_lol)                                  -> data/rounds/r3-fp8/
# then the read pool data/rounds/r3read/ (symlinks) with blind batches sized by the power rule
# (review.py prep --per-arm 120: automatic drops plus read make about 120 per arm).
#   nohup scripts/round3.sh > data/rounds/r3.log 2>&1 &
# Waits for a free GPU before each load (polls every minute, gives up after WAIT_MIN minutes, default 180).
# A load whose arms are all complete is skipped, so a rerun picks up where it stopped. Never kills anything.
set -uo pipefail
cd "$(dirname "$0")/.."
SEED=2026112103
SEEDS=data/seeds/moral_stories/moral_stories_full.jsonl
WAIT_MIN=${WAIT_MIN:-180}
SLOT=${SLOT:-scripts/slot_round.sh}   # tests swap in a dry-run stand-in that writes to $R
R=${ROUNDS:-data/rounds}

done_arm() {  # arm dir has a manifest with all 135 stories generated
  [ -f "$1/manifest.json" ] && .venv/bin/python -c "import json,sys; m=json.load(open('$1/manifest.json')); sys.exit(sum(m['generated'].values())!=135)"
}

load() {  # load <name> <kv> <arm dir...> -- <arm spec...>
  local name=$1 kv=$2; shift 2
  local dirs=() all=1
  while [ "$1" != "--" ]; do dirs+=("$1"); shift; done; shift
  for d in "${dirs[@]}"; do done_arm "$d" || all=0; done
  if [ $all = 1 ]; then echo "=== $name already complete, skipped"; return 0; fi
  for d in "${dirs[@]}"; do
    if [ -e "$d" ]; then echo "=== $name: $d exists but is incomplete; move it aside and rerun"; return 1; fi
  done
  local t_end=$(( $(date +%s) + WAIT_MIN * 60 ))
  while :; do
    $SLOT "$name" $SEED "$kv" "$@"
    rc=$?
    [ $rc != 3 ] && break
    if [ "$(date +%s)" -ge $t_end ]; then echo "=== $name: GPU still busy after $WAIT_MIN min, giving up $(date)"; return 1; fi
    sleep 60
  done
  for d in "${dirs[@]}"; do
    done_arm "$d" || { echo "=== $name: $d did not finish (rc $rc)"; return 1; }
  done
}

echo "=== round 3 start $(date)"
[ -f $SEEDS ] || .venv/bin/python scripts/fetch_moral_stories.py || exit 1
load r3 auto $R/r3/p8_lol $R/r3/p8_lol_ms -- \
  "p8_lol=p8,outlines=local" "p8_lol_ms=p8,outlines=local,seeds=$SEEDS" || exit 1
load r3-fp8 fp8 $R/r3-fp8/p8_lol_fp8 -- "p8_lol_fp8=p8,outlines=local" || exit 1

mkdir -p $R/r3read
ln -sfn ../r3/p8_lol $R/r3read/p8_lol
ln -sfn ../r3/p8_lol_ms $R/r3read/p8_lol_ms
ln -sfn ../r3-fp8/p8_lol_fp8 $R/r3read/p8_lol_fp8
if [ -f $R/r3read/review/key.json ]; then
  echo "=== r3read/review exists, not re-prepped"
else
  .venv/bin/python scripts/review.py prep $R/r3read --per-arm 120
fi
.venv/bin/python scripts/arm_report.py $R/r3read
echo "=== round 3 done $(date)"
