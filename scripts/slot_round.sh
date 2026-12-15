#!/bin/bash
# One prompt round on the shared GPU: 45 cards x 3 conditions per arm, all arms in one model load.
#   nohup scripts/slot_round.sh <name> <seed> <kv: auto|fp8> <arm spec> [<arm spec> ...] > data/rounds/<name>.log 2>&1 &
# Arm specs as in storygen/arms.py (name=version[,examples=..|outlines=..|outlines=local]).
# Refuses to start (exit 3, "busy") if a compute process that could be a model (> 2 GB) holds the GPU,
# or if less VRAM is free than the load's budget (vLLM and the generator would fail on it).
# Exit code: the generator's (so a failed load is not reported as success).
set -uo pipefail
NAME=$1; SEED=$2; KV=$3; shift 3
GPU=${GPU_UTIL:-0.78}   # the desktop holds 3.2 to 3.7 GB, so config's 0.86 does not fit (storygen-2)
BT=${BATCHED_TOKENS:-1024}
# An empty or relative HF_HOME / HF_HUB_CACHE puts a fresh 9.6 GB model copy in the working directory
# (round 3, 2026-12-15: hub/ and xet/ in the worktree, 12 min of download); use the default cache then.
for v in HF_HOME HF_HUB_CACHE; do
  if [ -n "${!v+x}" ] && [[ "${!v}" != /* ]]; then echo "$v='${!v}' is not absolute; unset, default cache used"; unset "$v"; fi
done
ARMS=()
for a in "$@"; do ARMS+=(--arm "$a"); done
if nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader,nounits | awk -F', ' '$2 > 2000' | grep -q .; then
  echo "GPU busy, not starting:"; nvidia-smi --query-compute-apps=pid,used_memory,process_name --format=csv
  exit 3
fi
# vLLM reserves GPU_UTIL x total and needs that much free; the generator wants (GPU_UTIL x 16.3 - 0.2) GB.
read -r FREE TOTAL < <(nvidia-smi --query-gpu=memory.free,memory.total --format=csv,noheader,nounits | head -1 | tr -d ',')
NEED=$(awk -v u="$GPU" -v t="$TOTAL" 'BEGIN{a=u*t; b=(u*16.3-0.2)*1024; printf "%d", (a>b?a:b)+1}')
if [ "$FREE" -lt "$NEED" ]; then
  echo "GPU busy, not starting: $FREE MiB free, the load needs $NEED MiB (gpu_memory_utilization $GPU)"
  exit 3
fi
EXTRA=()
[ "$KV" = fp8 ] && EXTRA=(--kv-cache-dtype fp8)
echo "=== $NAME seed $SEED kv $KV gpu_memory_utilization $GPU max_num_batched_tokens $BT arms: $* $(date)"
CUDA_HOME=/opt/cuda PATH=/opt/cuda/bin:$PATH scripts/capped.sh 10G -- .venv/bin/python -m storygen.generate \
  --out data/rounds/$NAME --cards 45 --seed $SEED --gpu-memory-utilization $GPU --max-num-batched-tokens $BT \
  "${EXTRA[@]}" "${ARMS[@]}"
rc=$?
echo "=== $NAME done rc=$rc $(date)"
exit $rc
