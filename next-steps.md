# Next steps

## State (2026-11-20, late)

- Moved out of nanoalignment with history (see `docs/DECISIONS.md`). Night-1 run (p6): 5,742 kept stories, about 28% pass a blind read (`docs/storygen-run-log.md`); output in nanoalignment's `data/cache/stories/night1/` (main checkout, gitignored).
- **storygen-2 (branch `worktree-storygen-2`)**, CoS brief `chief-of-staff/briefs/nanoalignment-storygen-2.md`. Arm comparison cmp1 done (`docs/storygen-prompt-log.md`): Fable outlines 43% reader pass against p6 27%; p7 fixes, local examples and Fable examples gave no gain. FP8 KV is 2.5x faster; its pass rate is not read yet (batch in `data/rounds/cmp1-fp8/`).
- Prompt p8 is current (`storygen/prompts.py`); p6 frozen in `storygen/prompts_p6.py`; p7 is in git history (commit 9512d69).

## In progress (storygen-2): resumed 2026-12-14 by the nanoalignment lead (CoS brief `nanoalignment-resume-2026-12-14`; rulings in `docs/DECISIONS.md`)

Exact state:
- Round 2 code is ready and committed (p8, local two-pass outlines, compact Fable outline briefs, `scripts/slot_round.sh`), not run yet.
- Compact Fable outlines for round 2 were started and stopped before writing anything: `data/outlines/r2/briefs-{0,1,2}.md` exist (45 cards, seed 2026112102), no `part-*.jsonl` yet.
- The cmp1 FP8 batch (`data/rounds/cmp1-fp8/p7`, 135 stories) is generated but not read.

Next, in order:
1. DONE 2026-12-14: round-2 compact outlines written (3 Fable subagents), `data/outlines/r2.jsonl`, 135 records, check passed (6 to 8 beats, max 15 words, mean 13.3). Cost: 358k subagent tokens in all, about 2,650 per outline (round 1: about 4,600). Goes into the prompt log with round 2.
2. DONE 2026-12-14 19:37-19:57 CET: round 2 generated (`data/rounds/r2/`, FP8 KV). Automatic pass: p8_outline 87/135 (0.64), p8 60/135 (0.44), p8_lol 57/135 (0.42); p8_outline 1,475 stories/h. Command was: `nohup scripts/slot_round.sh r2 2026112102 fp8 p8=p8 "p8_outline=p8,outlines=data/outlines/r2.jsonl" "p8_lol=p8,outlines=local" > data/rounds/r2.log 2>&1 &`.
3. DONE 2026-12-14 20:24 CET (results in `docs/storygen-prompt-log.md`, "Round 2"): reader pass p8 + Fable outlines 34.8%, p8_lol 25.2%, p8 19.3%, p7 FP8 17.0%. Was: blind read of `data/rounds/r2read/` (prepped: 540 stories, 426 to read in 26 batches, 114 auto-dropped). Readers 3 at a time (lead's usage rule); a batch is done when `review/verdicts-K.json` exists; prompts are the reader prompt filled per batch. Resume with the batches that have no verdicts file. Original plan: read r2 and the cmp1 FP8 batch blind. Put both under one dir so they share one balanced pool, e.g. `mkdir data/rounds/r2read` with symlinks to `../r2/p8`, `../r2/p8_outline`, `../r2/p8_lol` and `../cmp1-fp8/p7` (as `p7_fp8`); then `uv run python scripts/review.py prep data/rounds/r2read --readers 26`. Readers: prompt `docs/reader-prompt.md`, default model, waves of 8, stop at a usage-limit warning and tell the CoS. Score with `scripts/review.py score` and `scripts/arm_report.py`.
4. FP8: NOT adopted (p7 FP8 17.0% < bf16 p7 25.2%, but different pools; clean test in round 3). Rule was: adopt in `config.yaml` (`llm_kwargs: kv_cache_dtype: fp8`, plus `CUDA_HOME=/opt/cuda` for FlashInfer) only if the p7 FP8 pass is not worse than bf16 p7 in cmp1 (25.2%).
5. Log round 2 in `docs/storygen-prompt-log.md`, including Claude tokens per item. Iterate a few rounds on the best arm that has no Claude prose, confirm on two fresh batches, then merge `worktree-storygen-2` into main (checks: `make check`) and push.

## Task in progress (subagent of the nanoalignment lead, 2026-12-14 night)

Prepare round 3 to run unattended on the GPU around 05:00 CET (no GPU use now): (1) check the 17 p8_lol copy drops of round 2; (2) Moral Stories seed arm (`demelin/moral_stories` pinned, seeds only, `seed_source` tag, test); (3) round-3 design and ready-to-run launch line, review.py per-arm read sample (~120 per arm incl. drops, batches of 16-17); (4) `make check`, push branch. Delete this section when done.

## Notes for the next agent

- GPU is shared; the bash agent has priority. Ask the CoS for a slot. The desktop holds about 3.2 GB of VRAM, so runs use `gpu_memory_utilization` 0.78 and `max_num_batched_tokens` 1024 (see `scripts/slot_round.sh`).
- `data/` (stories, examples, outlines, reviews) is gitignored. Example ids are in `examples/local-night1.ids` (rebuild with `scripts/select_examples.py --rebuild`).
- Reader prompt: `docs/reader-prompt.md`; outline prompts: `docs/outline-prompt.md`, `docs/outline-prompt-compact.md`; Fable example prompt: `docs/fable-example-prompt.md`.
- After round 2: test Moral Stories situations as outline seeds (MIT, checked; `docs/DECISIONS.md` 2026-12-14). Classics as examples: dropped.
- **Round 3 (only after the nanoalignment Tier 2 gate and impossible-probe result, CoS 2026-12-14; readers sized by power, `docs/DECISIONS.md`):** one pool, same fresh cards: p8_lol bf16, p8_lol FP8, and a Moral Stories seed arm (needs code: load `demelin/moral_stories` pinned by sha b830cf56, map situation/norm/intention to card setting and pressure, `seed_source` tag). Check the 17 p8_lol copy drops first.
