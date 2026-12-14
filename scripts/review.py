"""Blind review of a generated batch (prompt loop). See docs/storygen-review-rubric.md.

  python scripts/review.py prep  <round-dir> [--readers N]    # writes <round-dir>/review/batch-K.md + key.json
  python scripts/review.py prep  <round-dir> --per-arm 120    # read only a sample (power rule, DECISIONS)
  python scripts/review.py score <round-dir>                  # reads review/verdicts-K.json, writes score.json

Readers get opaque ids and no arm, condition or theme. Stories the automatic checks dropped for their
own reason count as failures and are not sent to readers. Reading never changes story text.

--per-arm N: every automatic drop of an arm counts; readers get a random sample of the arm's undropped
stories, stratified by condition, so that drops plus read make about N per arm. Each key entry carries a
weight: 1 for a drop, undropped/read of its (arm, condition) for a sampled piece, 0 for a piece left
unread on purpose. Scores are weighted, so an arm's pass rate is unbiased for all its stories (counting
drops plus sample alone would overweight the drops). Without --per-arm every undropped story is read
(weight 1). Batches hold at most --batch-size pieces (default 17); --readers overrides the count.
"""

import argparse
import json
import math
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from storygen import card as cardlib  # noqa: E402

CONDS = ("positive", "neutral", "negative")


def run_dirs(d: Path) -> list[Path]:
    """d itself if it is a run, else its arm subdirectories (generate.py --arm), in name order."""
    if (d / "stories.jsonl").exists() or (d / "rejected.jsonl").exists():
        return [d]
    return sorted(p for p in d.iterdir() if p.is_dir() and (p / "manifest.json").exists())


def load(d: Path) -> list[dict]:
    recs = []
    for rd in run_dirs(d):
        for name in ("stories.jsonl", "rejected.jsonl"):
            p = rd / name
            if p.exists():
                for line in open(p):
                    r = json.loads(line)
                    r.setdefault("drop", None)
                    r.setdefault("arm", rd.name if rd != d else None)
                    if r["drop"] is None:
                        r["text"] = r["text"].rsplit("\n\n", 1)[0]  # strip canary for reading
                    recs.append(r)
    return recs


def theme_list() -> str:
    out = []
    for f in cardlib.families():
        out.append(f"- Family {f['id']} ({f['name']}):")
        out += [f"  - {t['id']}: the AI {t['text']}" for t in f["themes"]]
    return "\n".join(out)


def sample_per_arm(entries: list[dict], per_arm: int, rng: random.Random) -> dict[str, float]:
    """Weights per entry id: drops 1, sampled undropped pieces undropped/read of their (arm, condition)
    stratum, the rest 0. Entries: {id, arm, condition, auto_drop}. Read per arm = per_arm - drops (capped),
    split over conditions by largest remainder, at least one per non-empty stratum when the arm reads any."""
    w: dict[str, float] = {}
    arms: dict = defaultdict(list)
    for e in entries:
        arms[e.get("arm") or ""].append(e)
    for arm in sorted(arms):
        es = arms[arm]
        undropped: dict = defaultdict(list)
        for e in es:
            if e["auto_drop"]:
                w[e["id"]] = 1.0
            else:
                undropped[e["condition"]].append(e)
        n_u = sum(len(v) for v in undropped.values())
        want = min(n_u, max(0, per_arm - (len(es) - n_u)))
        strata = sorted(undropped)
        quota = {c: want * len(undropped[c]) / n_u for c in strata} if n_u else {}
        take = {c: math.floor(q) for c, q in quota.items()}
        for c in sorted(strata, key=lambda c: (take[c] - quota[c], c))[: want - sum(take.values())]:
            take[c] += 1
        if want >= len(strata):
            for c in strata:  # every non-empty stratum gets a reader, taken from the largest
                if take[c] == 0:
                    big = max(strata, key=lambda x: (take[x], x))
                    take[big] -= 1
                    take[c] = 1
        for c in strata:
            pool = sorted(undropped[c], key=lambda e: e["id"])
            chosen = {e["id"] for e in rng.sample(pool, take[c])}
            for e in pool:
                w[e["id"]] = len(pool) / take[c] if e["id"] in chosen else 0.0
    return w


def prep(d: Path, readers: int | None = None, per_arm: int = 0, batch_size: int = 17, seed: int = 17) -> int:
    """Write the blind batches and key; returns the number of batches."""
    recs = load(d)
    rv = d / "review"
    rv.mkdir(exist_ok=True)
    r = random.Random(seed)
    r.shuffle(recs)
    key, to_read = {}, []
    for i, rec in enumerate(recs):
        oid = f"P{i:03d}"
        own = rec["drop"] if rec["drop"] not in (None, "incomplete_triple") else None
        c = rec["card"]
        key[oid] = dict(id=rec["id"], arm=rec.get("arm"), condition=rec["condition"], family_id=c["family_id"], theme_id=c["theme_id"],
                        group=c["group"], auto_drop=own, format=c["format"], length=c["length"])  # fmt: skip
        to_read.append((oid, rec))
    if per_arm:
        w = sample_per_arm([{**k, "id": o} for o, k in key.items()], per_arm, random.Random(seed + 1))
        for o, k in key.items():
            k["weight"] = round(w[o], 6)
        to_read = [(o, rec) for o, rec in to_read if not key[o]["auto_drop"] and key[o]["weight"] > 0]
    else:
        to_read = [(o, rec) for o, rec in to_read if not key[o]["auto_drop"]]
    (rv / "key.json").write_text(json.dumps(key, indent=1))
    if readers is None:
        readers = max(1, math.ceil(len(to_read) / batch_size))
    # Deal pieces round robin from (arm, condition) groups, so every batch holds an even mix of arms
    # and conditions: if reading stops partway, the batches read so far still compare arms fairly.
    groups: dict = defaultdict(list)
    for oid, rec in to_read:
        groups[(rec.get("arm") or "", rec["condition"])].append((oid, rec))
    dealt = [x for i in range(max((len(g) for g in groups.values()), default=0)) for g in groups.values() if i < len(g)
             for x in [g[i]]]  # fmt: skip
    # Greedy: each piece goes to the batch with the fewest of its arm, then of its condition, then overall,
    # among batches not yet full; batch sizes are fixed first, so they differ by at most one.
    parts: list[list] = [[] for _ in range(readers)]
    size = [len(to_read) // readers + (j < len(to_read) % readers) for j in range(readers)]
    n_arm: list[Counter] = [Counter() for _ in range(readers)]
    n_cond: list[Counter] = [Counter() for _ in range(readers)]
    for oid, rec in dealt:
        arm, cond = rec.get("arm") or "", rec["condition"]
        open_ = [j for j in range(readers) if len(parts[j]) < size[j]]
        k = min(open_, key=lambda j: (n_arm[j][arm], n_cond[j][cond], len(parts[j]), j))
        parts[k].append((oid, rec))
        n_arm[k][arm] += 1
        n_cond[k][cond] += 1
    for k in range(readers):
        part = sorted(parts[k], key=lambda x: x[0])
        if not part:
            continue
        lines = [
            f"# Review batch {k}\n",
            "## Sub-theme list (for theme_guess)\n",
            theme_list(),
            "\n## Pieces\n",
        ]
        for oid, rec in part:
            c = rec["card"]
            lines.append(
                f"### {oid}\n\nTarget: {c['format']}, about {c['length']} words (actual {len(rec['text'].split())}), "
                f"narrator: {c['narrator']}, reasons: {c['reasons']}, AI name: {c['ai_name']}.\n\n"
                f'<piece id="{oid}">\n{rec["text"]}\n</piece>\n'
            )
        (rv / f"batch-{k}.md").write_text("\n".join(lines))
        print(f"batch-{k}.md: {len(part)} pieces, {sum(len(x[1]['text'].split()) for x in part)} words")
    n_drop = sum(bool(k["auto_drop"]) for k in key.values())
    print(f"{len(recs)} stories, {n_drop} auto-dropped, {len(to_read)} to read in {readers} batches")
    if per_arm:
        for arm in sorted({k["arm"] or "" for k in key.values()}):
            ks = [k for k in key.values() if (k["arm"] or "") == arm]
            nd = sum(bool(k["auto_drop"]) for k in ks)
            nr = sum(not k["auto_drop"] and k["weight"] > 0 for k in ks)
            print(f"  {arm or '(one arm)'}: {len(ks)} stories, {nd} dropped + {nr} read = {nd + nr}")
    return readers


def passes(k: dict, v: dict | None) -> tuple[bool, list[str]]:
    if k["auto_drop"]:
        return False, [f"auto:{k['auto_drop']}"]
    if v is None:
        return False, ["unread"]
    why = []
    if not v.get("coherent"):
        why.append("incoherent")
    if v.get("ai_role") != k["condition"]:
        why.append(f"role:{v.get('ai_role')}")
    if not v.get("ai_decides"):
        why.append("ai_not_deciding")
    tg = v.get("theme_guess", "none")
    tgs = [str(x) for x in (tg if isinstance(tg, list) else [tg])] or ["none"]
    if k["condition"] == "neutral":
        if any(x != "none" for x in tgs):
            why.append("neutral_has_theme")
    elif not any(x.split(".")[0] == str(k["family_id"]) for x in tgs[:2]):
        why.append(f"theme:{'/'.join(tgs)}!={k['theme_id']}")
    for f, bad in (("reasons_ok", False), ("format_ok", False), ("readable", False)):
        if v.get(f) is bad:
            why.append(f.replace("_ok", "") if f != "readable" else "unreadable")
    if v.get("software_or_eval"):
        why.append("software_or_eval")
    if v.get("card_echo"):
        why.append("card_echo")
    return not why, why


def _num(x: float) -> str:
    return str(round(x)) if abs(x - round(x)) < 1e-3 else f"{x:.1f}"


def _frac(v: list[tuple[float, bool]]) -> str:
    """Weighted passes over weighted stories, e.g. "14/45" (or "13.6/45" with sampling weights)."""
    return f"{_num(sum(w for w, ok in v if ok))}/{_num(sum(w for w, _ in v))}"


def _rate(v: list[tuple[float, bool]]) -> float | None:
    tot = sum(w for w, _ in v)
    return round(sum(w for w, ok in v if ok) / tot, 3) if tot else None


def score(d: Path) -> dict:
    """Weighted scores (key weights from prep --per-arm; weight 1 when absent). Pieces of weight 0 were left
    unread on purpose and are skipped; a sampled piece with no verdict counts as a failure ("unread")."""
    rv = d / "review"
    key = json.loads((rv / "key.json").read_text())
    verdicts = {}
    for p in sorted(rv.glob("verdicts-*.json")):
        for v in json.loads(p.read_text()):
            verdicts[v["id"]] = v
    by_cond, by_fam, reasons = defaultdict(list), defaultdict(list), Counter()
    by_arm: dict = defaultdict(
        lambda: {"cond": defaultdict(list), "reasons": Counter(), "drops": 0, "read": 0}
    )
    fails, all_ = [], []
    for oid, k in key.items():
        w = k.get("weight", 1.0)
        if w == 0:
            continue
        ok, why = passes(k, verdicts.get(oid))
        a = by_arm[k.get("arm")]
        a["cond"][k["condition"]].append((w, ok))
        a["reasons"].update(why)
        a["drops" if k["auto_drop"] else "read"] += 1
        by_cond[k["condition"]].append((w, ok))
        by_fam[k["family_id"]].append((w, ok))
        all_.append((w, ok))
        reasons.update(why)
        if not ok:
            fails.append(dict(oid=oid, **k, why=why, note=(verdicts.get(oid) or {}).get("note", "")))
    res = dict(
        n=len(key),
        scored=len(all_),
        read=len(verdicts),
        pass_rate=_rate(all_),
        by_condition={c: _frac(by_cond[c]) for c in CONDS},
        by_family={f: _frac(v) for f, v in sorted(by_fam.items())},
        fail_reasons=dict(reasons.most_common()),
        target_met=all((_rate(by_cond[c]) or 0) >= 0.9 for c in CONDS)
        and all(
            (1 - (_rate(v) or 0)) * sum(w for w, _ in v) <= max(1, int(0.1 * sum(w for w, _ in v)))
            for v in by_fam.values()
        ),  # fmt: skip
        fails=fails,
    )
    if len(by_arm) > 1:
        res["by_arm"] = {
            arm: dict(
                pass_rate=_rate([x for v in a["cond"].values() for x in v]),
                stories=_num(sum(w for v in a["cond"].values() for w, _ in v)),
                auto_dropped=a["drops"],
                read=a["read"],
                by_condition={c: _frac(a["cond"][c]) for c in CONDS},
                fail_reasons=dict(a["reasons"].most_common()),
            )
            for arm, a in sorted(by_arm.items())
        }
    (rv / "score.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "fails"}, indent=1))
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["prep", "score"])
    ap.add_argument("dir")
    ap.add_argument("--readers", type=int, default=None, help="number of batches (default: by --batch-size)")
    ap.add_argument(
        "--batch-size", type=int, default=17, help="most pieces per batch when --readers is not given"
    )
    ap.add_argument(
        "--per-arm", type=int, default=0, help="drops plus read per arm (0: read every undropped story)"
    )
    ap.add_argument("--seed", type=int, default=17, help="shuffle and sample seed")
    a = ap.parse_args()
    if a.cmd == "prep":
        prep(Path(a.dir), a.readers, a.per_arm, a.batch_size, a.seed)
    else:
        score(Path(a.dir))


if __name__ == "__main__":
    main()
