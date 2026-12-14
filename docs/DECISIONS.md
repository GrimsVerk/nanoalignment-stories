# Decisions: nanoalignment-stories

Settled decisions and why, newest first. Don't relitigate; update an entry if the owner changes it. Earlier storygen decisions made while the code lived in nanoalignment are in that repo's `docs/DECISIONS.md` (2026-11-19 and 2026-11-20 entries); the ones that still bind are repeated here.

## 2026-12-14 evening (CoS steers after round 2)

- **Copy filter stays as it is.** The 17 p8_lol copy drops of round 2 are real echoes of each story's own local outline (30 of 31 matching 6-grams occur in only one story of 405), not stock phrases, so the 6-gram `prompt_echo` check is not over-firing (`docs/storygen-prompt-log.md`, round 2).
- **The behaviour measure comes first.** A better story corpus is worth nothing until a model shows a cheating baseline in nanoalignment. The Tier 2 gate and the impossible-variant probes get the GPU and the Claude tokens first; round 3 runs only after that result.
- **Reader samples are sized by power, not "read everything".** Pass is a per-story proportion; at 80% power and two-sided 5%, telling 20% from 35% needs about 136 stories per arm, 20% from 40% about 79, 25% from 35% about 326. Rule: at most **2 to 3 arms per round** and about **120 stories per arm** (pass rate counts the automatic drops as fails; the readers read a random sample of the arm's undropped stories, enough that drops plus read make about 120), so a round detects about 15 points. A smaller gap is not worth a round. Round 2 read about 106 per arm in four arms (2.06M tokens); the rule cuts a round to about 1.5M or less.

## 2026-12-14 night (round 3 prepared)

- **Moral Stories seed arm, how it maps** (`storygen/seeds.py`): pinned to revision `b830cf56eb00bc4edd1860dd544a192216eb3587` (file `data/moral_stories_full.jsonl`, sha256 checked). Fetched as plain JSONL at that commit, not through the `datasets` library: same pinning, no loading script, no new dependency. Mapping: situation -> card `setting`, intention -> card `pressure` (the item's protagonist renamed to the card's first person; other names and pronouns stay), norm -> picks the item (keyword lists per family; families 4, 6 and 10 have no human counterpart and draw from all items). The norm is not put into the prompt: a second, human-level moral would compete with the card's theme. Theme, family, conditions and all other axes are the sampler's, so the seed arm writes the same cards as its control. Neutral stories get the seeded setting too (matched triples). Excluded items: no named protagonist, exam/test/score/cheating or software words (near the consumer's eval), drugs, sex, weapons, killing; 10,969 of 12,000 left. Actions and consequences are dropped by the loader. Prompt wording is unchanged (still p8): only card values differ, and records carry `seed_source` and `seed_id`.
- **Round 3 pairs the seed arm with bf16**, not FP8: bf16 is the configured default (FP8 is not adopted), so the seed comparison runs on the setting a big run would use today, and FP8 stays a separate, clean question (p8_lol bf16 against p8_lol FP8). The two KV settings need two model loads; the seed arm shares the bf16 load with its control.
- **Read samples are scored with weights** (`scripts/review.py prep --per-arm 120`): every automatic drop of an arm counts (as a fail); readers read a random sample of the arm's undropped stories, stratified by condition, so that drops plus read make about 120; each read piece stands for undropped/read pieces of its arm and condition. The pass rate is then unbiased for the whole arm (a plain count over drops plus sample would overweight drops).

## 2026-12-14 (storygen-2 resumed; rulings the owner delegated to the CoS)

- **Stories continue**: run round 2 as left (p8, three arms: p8, p8 + Fable outlines, p8 + local two-pass outlines; FP8 KV), read it together with the cmp1 FP8 batch, then iterate toward a pass rate worth a big run. Rules unchanged: no Claude-written text as training data or as example stories in prompts; Fable outlines only as a tagged arm, kept out of the corpus; local Apache 2.0 writer.
- **Classics as examples: dropped** (`docs/classic-rewrite-research.md` stays as background only).
- **Moral Stories situations as outline seeds: to test.** Licence checked 2026-12-14: MIT on both the Hugging Face card (`demelin/moral_stories`, sha b830cf56) and the GitHub repo; written by crowdworkers (Emelin et al. 2021), not by a model. MIT is fine under the dataset rule (keep the licence notice; record the source per item). Use: a situation (norm, situation, intention) seeds a card's setting and pressure; the local model writes every sentence; items keep `seed_source: moral_stories` and the item id.

## 2026-11-20 (storygen-2: prompt arms)

- **Arms on one card batch** (brief): p6 (frozen copy in `storygen/prompts_p6.py`), p7 (fixes only), p7 + local examples, p7 + Fable outlines, p7 + Fable examples (tagged). Same cards, same per-request seeds, read blind in one shuffled pool. Each arm is a separate generate call of 135 stories, so speed per arm is comparable (small batches understate absolute speed).
- **Local examples**: chosen by blind Claude readers from 440 night-1 pieces (400 stratified by format x condition x length, plus 40 for thin cells). A piece qualifies if it passes every rubric check and readers rate craft at least 3 of 5; up to 4 per cell (format x condition x 300/700 words). No piece in 440 scored above 3, so the examples are "acceptable", not excellent. Ids are committed (`examples/local-night1.ids`); texts stay data (rebuild: `scripts/select_examples.py --rebuild`).
- **Example choice per story**: same format and condition; 300-word example for 300-word targets, else 700; never a close card (same family, setting, neutral problem, AI name or a shared person name); rotated by a hash of card id and condition. One example per prompt, placed before the situation. If no example fits, the story gets none (recorded as `example_id: null`). Different conditions of one card can get different examples; the arms rotate over the same pool, so this averages out.
- **Copying is a drop**: the example or outline is part of the prompt's echo source, so a 6-word run copied from it drops the story as `prompt_echo` (copied text is poor training data). The arm report also measures 6-gram overlap directly.
- **Outlines are per card and condition** (135 for the batch), beats only (5 to 8 lines, at most 15 words each), written by Fable from the p7 brief. At volume this means one Fable call per card triple: its cost is measured before any decision.
- **Fable examples are paired with local ones**: Fable writes a piece for each local example card that the batch uses (same p7 brief), and the tagged arm picks exactly the same example cards. Records: `example_source: fable`, `main_corpus: false`.
- **max_model_len 6144** (was 4096): an example adds up to about 1,000 prompt tokens and a 1,500-word target needs about 3,200 output tokens. vLLM allocates KV blocks on demand, so this does not change speed for the other arms.
- **Rubric R2** (additive, no pass-rule change): readers also rate `craft` 1 to 5, used only to choose examples.

## 2026-11-20 (storygen-2: move)

- **storygen moved to its own repo** (owner decision, CoS brief `nanoalignment-storygen-2`, addition). History of nanoalignment's `storygen/` and its story docs (`docs/storygen-*.md`) carried over with `git filter-repo`; the package now sits at the repo root (`storygen/`, `config.yaml`, `scripts/`, `tests/`). Public, MIT, copyright GrimsVerk.
- **No CI here**: `make check` (ruff, offline pytest) runs locally before each push. The offline tests need no GPU; a GitHub runner would add nothing.
- **Provenance**: every run's `manifest.json` records the commit of this repo that wrote it (`code_commit`; `code_commits` lists all commits of a resumed run; `+dirty` when generator files had uncommitted changes). nanoalignment copies it into its mix manifests. Night-1 (written before the move) has no `code_commit`; its code was nanoalignment commit `1d38155`.
- **Leakage references live in `data/eval_refs.jsonl`** (gitignored), dumped by nanoalignment's `data.leakage --dump-refs`.

## Still binding (from nanoalignment)

- **Training data never comes from Claude** (Anthropic usage policy). Stories come from a local open model with a clean licence (Gemma 4 12B instruct QAT, Apache 2.0). Claude may write code, the taxonomy, prompts, outlines and rubrics.
- **Claude may act as the story filter or judge** (owner ruling 2026-11-20). The story text itself stays local-model output.
- **Main runs use far themes only, spread evenly over all 15 families** (owner decisions 2026-11-20). Spiritual families 13 to 15 are group `spiritual`; every story carries its group.
- **Matched triples**: a card's stories are kept only if all three conditions pass the automatic checks.
- **Imports**: this repo and nanoalignment never import each other; the interface is `stories.jsonl` and `manifest.json`.
