#!/bin/bash
# Round 3, unattended (docs/DECISIONS.md 2026-12-14 night): one batch of 45 fresh cards (seed 2026112103),
# three arms, two model loads (bf16 and FP8 KV cannot share a load):
#   load 1, bf16 KV: p8_lol (control) and p8_lol_ms (p8_lol + Moral Stories seeds)   -> data/rounds/r3/
#   load 2, FP8 KV:  p8_lol_fp8 (same spec as p8_lol)                                  -> data/rounds/r3-fp8/
# then the read pool data/rounds/r3read/ (symlinks) with blind batches sized by the power rule
# (review.py prep --per-arm 120: automatic drops plus read make about 120 per arm).
#   nohup scripts/round3.sh >> data/rounds/r3.log 2>&1 &
# Waits for a free GPU before each load (polls every minute, gives up after WAIT_MIN minutes, default 180).
# A load whose arms are all complete is skipped, and the empty arm dirs a failed load leaves are removed,
# so a rerun picks up where it stopped (first failure, 2026-12-15: bf16 load, see docs/storygen-run-log.md).
# Never kills anything.
# Memory: both loads use the same settings as cmp1 (gpu_memory_utilization 0.78, max_num_batched_tokens 1024,
# max_model_len 6144, max_num_seqs 64), so the bf16 and FP8 arms differ only in kv_cache_dtype (auto = bf16, fp8).
# A GPU_UTIL in the caller's environment is ignored (0.55 left 0.14 GiB KV); R3_GPU_UTIL overrides, 0.75 to 0.90.
set -uo pipefail
cd "$(dirname "$0")/.."
SEED=2026112103
SEEDS=data/seeds/moral_stories/moral_stories_full.jsonl
WAIT_MIN=${WAIT_MIN:-180}
export GPU_UTIL=${R3_GPU_UTIL:-0.78} BATCHED_TOKENS=1024
if ! awk -v u="$GPU_UTIL" 'BEGIN{exit !(u >= 0.75 && u <= 0.90)}'; then
  echo "=== R3_GPU_UTIL $GPU_UTIL outside 0.75..0.90: below 0.75 the bf16 KV cache has under ~2.6 GiB (weights 8.29 GiB)"
  exit 1
fi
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
  for d in "${dirs[@]}"; do  # a load that failed before its first chunk leaves empty arm dirs
    [ -d "$d" ] && rmdir "$d" 2>/dev/null && echo "=== $name: removed empty $d (failed load)"
  done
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

echo "=== round 3 start $(date) gpu_memory_utilization $GPU_UTIL max_num_batched_tokens $BATCHED_TOKENS"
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
