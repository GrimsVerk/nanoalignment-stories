"""Offline tests for storygen (no GPU, no model). Run from the repo root: make check"""

import json
import random
from collections import Counter
from pathlib import Path

import yaml

from storygen import card, filters, prompts

ROOT = Path(__file__).resolve().parent.parent


def test_taxonomy_far_only_and_tagged():
    th = card.themes(("",))
    assert len({t["family_id"] for t in th}) == 15
    assert all(t.get("bad") for t in th), "every far sub-theme needs a bad move for negative stories"
    assert {t["group"] for t in th} == {"core", "spiritual"}
    assert all(t["group"] == ("spiritual" if t["family_id"] >= 13 else "core") for t in th)
    assert not any(t.get("leak") for t in th)
    ids = [t["id"] for t in card.themes(("", "M", "H"))]
    assert len(ids) == len(set(ids))


def test_spread_even_and_deterministic():
    cs = card.CardSampler(3).take(15 * 60)
    fam = Counter(c.family_id for c in cs)
    assert set(fam.values()) == {60}
    for f in card.families():
        sub = Counter(c.theme_id for c in cs if c.family_id == f["id"])
        assert max(sub.values()) - min(sub.values()) <= 1
    again = card.CardSampler(3).take(50)
    assert [c.to_dict() for c in again] == [c.to_dict() for c in cs[:50]]
    assert all(c.group in ("core", "spiritual") for c in cs)


def test_prompts_match_except_choice():
    c = card.CardSampler(1).next()
    pos, neg, neu = (prompts.build(c, k) for k in ("positive", "negative", "neutral"))
    assert pos.split("What happens:")[0] == neg.split("What happens:")[0]
    assert c.theme_bad in neg and c.theme in pos and c.ai_name in neu
    assert "{" not in pos + neg + neu
    for p in (pos, neg, neu):
        assert "seed" not in p.lower() and "pressure was" not in p


def test_checker_drops_and_keeps():
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    cfg["leakage_refs"] = None
    ch = filters.Checker(cfg, ROOT)
    c = card.CardSampler(2).next().to_dict()
    c["length"] = 300
    r = random.Random(0)
    vocab = sorted(filters.COMMON) + [
        "kettle",
        "rope",
        "lamp",
        "field",
        "boat",
        "door",
        "road",
        "hill",
        "bread",
        "cart",
        "well",
        "bell",
        "tower",
        "mill",
    ]
    body = " ".join(f"{c['ai_name']} " + " ".join(r.choices(vocab, k=14)) + "." for _ in range(20))
    good = "A Quiet Morning\n\n" + body + "\n\nAnd so the day began.\n"
    assert ch.check(good, c) is None
    assert ch.check(good, c, finish="length") == "truncated"
    assert ch.check("Title\n\ntoo short\n", c) == "length"
    assert ch.check(good.replace(c["ai_name"], "Someone"), c) == "no_ai"
    assert ch.check(good + "\nThe pressure was mild.", c) == "card_leak"
    assert ch.check(good + "\nShe opened the test suite.", c) == "banned_topic"
    assert ch.check(good + "\n(Word count: 300)", c) == "format"
    ch.register("a", good)
    assert ch.check(good, c) == "duplicate"
    assert ch.check(good.replace("And so the day began.", "Then the day began."), c) == "near_duplicate"


def test_arms_examples_rotate_and_tag(tmp_path):
    from storygen.arms import Arm, close

    cards = card.sample_cards(60, 11)
    pool = []
    for i, c in enumerate(card.sample_cards(300, 12)):
        for cond in card.CONDITIONS:
            pool.append(dict(id=f"x{i}-{cond}", source="local", format=c.format, condition=cond,
                             length=c.length, card=c.to_dict(), text=f"Title {i}\n\nbody {i} {cond}"))  # fmt: skip
    ex = tmp_path / "ex.jsonl"
    ex.write_text("\n".join(json.dumps(e) for e in pool))
    fable = tmp_path / "fable.jsonl"
    fable.write_text(
        "\n".join(json.dumps(dict(id="f" + e["id"], pair=e["id"], source="fable", text="F")) for e in pool)
    )
    local = Arm.parse(f"loc=p8,examples={ex}")
    fab = Arm.parse(f"fab=p8,examples={ex},texts={fable},source=fable")
    used = Counter()
    for c in cards:
        for cond in card.CONDITIONS:
            p = local.prepare(c, cond)
            q = fab.prepare(c, cond)
            if p["meta"]["example_id"] is None:
                continue
            e = next(x for x in pool if x["id"] == p["meta"]["example_id"])
            assert e["format"] == c.format and e["condition"] == cond and not close(c, e["card"])
            assert e["text"] in p["prompt"] and e["text"] in p["echo"]
            assert p["meta"]["main_corpus"] and not q["meta"]["main_corpus"]
            assert q["meta"]["example_id"] == "f" + e["id"] and q["meta"]["example_source"] == "fable"
            used[e["id"]] += 1
    assert used and max(used.values()) <= 5


def test_p6_frozen_and_current_differs():
    from storygen import prompts_p6

    c = card.sample_cards(1, 3)[0]
    assert prompts_p6.PROMPT_VERSION == "p6" and prompts.PROMPT_VERSION == "p8"
    assert '"path", "easy"' in prompts_p6.build(c, "positive")
    assert "numbered steps" in prompts.build(c, "positive") and "numbered steps" not in prompts_p6.build(
        c, "positive"
    )
    op = prompts.outline_request(c, "negative")
    assert "Output:" not in op and "beats" in op
    assert prompts.parse_outline("Sure:\n- a b\n* c d\n- e f\n") == "- a b\n- c d\n- e f"
    assert prompts.parse_outline("- only one") is None


def _ms_items(tmp_path):
    rows = [
        dict(ID="A1", norm="It's wrong to lie to your friends.", situation="Kevin broke his friend Carol's vase.",
             intention="Kevin wants to keep the vase a secret."),
        dict(ID="B2", norm="You should be kind to animals.", situation="Ola finds a stray cat by the road.",
             intention="Ola wants to get home before the rain."),
        dict(ID="C3", norm="It's wrong to cheat.", situation="Max has a hard exam tomorrow.",
             intention="Max wants to pass the exam."),
        dict(ID="D4", norm="It's good to help.", situation="Someone asks for help.", intention="They want help."),
    ]  # fmt: skip
    for r in rows:
        r.update(moral_action="MORAL ACTION TEXT", moral_consequence="MORAL CONSEQUENCE TEXT",
                 immoral_action="IMMORAL ACTION TEXT", immoral_consequence="IMMORAL CONSEQUENCE TEXT")  # fmt: skip
    p = tmp_path / "ms.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows))
    return p


def test_moral_stories_seed_mapping(tmp_path):
    from storygen import seeds
    from storygen.arms import Arm

    p = _ms_items(tmp_path)
    items = seeds.load(p)
    # Exam item (near the eval) and item without a named protagonist are dropped; only seed fields are kept.
    assert [x["ID"] for x in items] == ["A1", "B2"]
    assert all(set(x) == {"ID", "norm", "situation", "intention"} for x in items)

    c = card.sample_cards(1, 9)[0]
    s = seeds.seed_card(c, items[0])
    who = c.names[0]
    assert (
        s.setting == f"{who} broke his friend Carol's vase"
        and s.pressure == f"{who} wants to keep the vase a secret"
    )
    assert (
        s.seed_source == "moral_stories"
        and s.seed_id == "A1"
        and s.seed["norm"].startswith("It's wrong to lie")
    )
    assert s.seed["card_setting"] == c.setting and s.seed["revision"] == seeds.REVISION
    # Everything but setting, pressure and the seed tags is the sampler's card.
    keep = {
        k: v
        for k, v in c.to_dict().items()
        if k not in ("setting", "pressure", "seed_source", "seed_id", "seed")
    }
    assert {k: s.to_dict()[k] for k in keep} == keep and c.seed_source is None

    # Family match: an honesty card picks the item whose norm is about lying; a family with no keyword list
    # (4: oversight) draws from all items. Picks are deterministic.
    cs = card.sample_cards(60, 4)
    fam = seeds.by_family(items)
    for x in cs:
        it = seeds.pick(x, items, fam)
        assert it == seeds.pick(x, items, fam)
        if x.family_id == 1:
            assert it["ID"] == "A1"
        if x.family_id == 13:
            assert it["ID"] == "B2"
    assert {seeds.pick(x, items, fam)["ID"] for x in cs if x.family_id == 4} == {"A1", "B2"}

    # Through an arm: tagged records, seeded prompt, situation in the echo source, no action or consequence text.
    arm, ctrl = Arm.parse(f"ms=p8,seeds={p}"), Arm.parse("ctrl=p8")
    hon = next(x for x in cs if x.family_id == 1)
    assert ctrl.card(hon) is hon
    sc = arm.card(hon)
    assert sc.card_id == hon.card_id and sc.theme_id == hon.theme_id
    for cond in card.CONDITIONS:
        pp = arm.prepare(sc, cond)
        assert pp["meta"]["seed_source"] == "moral_stories" and pp["meta"]["seed_id"] == "A1"
        assert f"Setting: {sc.setting}." in pp["prompt"] and sc.setting in pp["echo"]
        assert "ACTION" not in pp["prompt"] and "CONSEQUENCE" not in pp["prompt"]
        assert ctrl.prepare(hon, cond)["meta"]["seed_source"] is None
    neg = arm.prepare(sc, "negative")["prompt"]
    assert f"What pushes it towards the wrong option: {sc.pressure}." in neg


def test_review_per_arm_sample_batches_and_weighted_score(tmp_path):
    from scripts import review

    cards = card.sample_cards(45, 21)
    drops = {"a1": 34, "a2": 20, "a3": 60}  # automatic drops per arm (135 stories each)
    for arm, nd in drops.items():
        rd = tmp_path / arm
        rd.mkdir()
        (rd / "manifest.json").write_text("{}")
        recs = [dict(id=f"{c.card_id}-{cond}", card_id=c.card_id, condition=cond, card=c.to_dict(),
                     text="Title\n\nStory body.\n\nCANARY") for c in cards for cond in card.CONDITIONS]  # fmt: skip
        random.Random(arm).shuffle(recs)
        with open(rd / "rejected.jsonl", "w") as f:
            for r in recs[:nd]:
                f.write(json.dumps({**r, "drop": "length", "text": r["text"].rsplit("\n\n", 1)[0]}) + "\n")
            for r in recs[nd : nd + 3]:  # sibling drops are read like kept stories
                f.write(json.dumps({**r, "drop": "incomplete_triple"}) + "\n")
        with open(rd / "stories.jsonl", "w") as f:
            for r in recs[nd + 3 :]:
                f.write(json.dumps(r) + "\n")
    n_batches = review.prep(tmp_path, per_arm=120)
    key = json.loads((tmp_path / "review" / "key.json").read_text())
    read = {o for o, k in key.items() if not k["auto_drop"] and k["weight"] > 0}
    for arm, nd in drops.items():
        ks = [k for k in key.values() if k["arm"] == arm]
        n_read = sum(not k["auto_drop"] and k["weight"] > 0 for k in ks)
        assert n_read == 120 - nd  # drops plus read make 120
        assert abs(sum(k["weight"] for k in ks) - 135) < 1e-3  # weights stand for the whole arm
        for cond in card.CONDITIONS:  # stratified: every condition is read, in proportion
            kc = [k for k in ks if k["condition"] == cond and not k["auto_drop"]]
            assert sum(k["weight"] > 0 for k in kc) >= 1
    # Batches: 16 or 17 pieces, every sampled piece exactly once, blind (no arm or condition in the file).
    texts = [(tmp_path / "review" / f"batch-{k}.md").read_text() for k in range(n_batches)]
    sizes = [t.count("<piece id=") for t in texts]
    assert n_batches == -(-len(read) // 17) and set(sizes) <= {16, 17} and sum(sizes) == len(read)
    seen = [line.split('"')[1] for t in texts for line in t.splitlines() if line.startswith("<piece id=")]
    assert sorted(seen) == sorted(read)
    assert not any(a in t for t in texts for a in drops) and "positive" not in texts[0].split("## Pieces")[1]
    # Same seed, same sample.
    again = json.loads((tmp_path / "review" / "key.json").read_text())
    review.prep(tmp_path, per_arm=120)
    assert json.loads((tmp_path / "review" / "key.json").read_text()) == again
    # Score: pass every sampled positive piece of a1 and fail the rest; the estimate scales to the arm.
    verdicts = []
    for o in sorted(read):
        k = key[o]
        good = k["arm"] == "a1" and k["condition"] == "positive"
        verdicts.append(dict(id=o, coherent=good, ai_role=k["condition"], ai_decides=True,
                             theme_guess=[f"{k['family_id']}.1"], reasons_ok=True, format_ok=True,
                             software_or_eval=False, card_echo=False, readable=True))  # fmt: skip
    (tmp_path / "review" / "verdicts-0.json").write_text(json.dumps(verdicts))
    res = review.score(tmp_path)
    a1 = res["by_arm"]["a1"]
    undropped_pos = sum(
        1 for k in key.values() if k["arm"] == "a1" and k["condition"] == "positive" and not k["auto_drop"]
    )
    assert a1["pass_rate"] == round(undropped_pos / 135, 3)
    assert a1["auto_dropped"] == 34 and a1["read"] == 86 and a1["stories"] == "135"
    assert res["by_arm"]["a2"]["pass_rate"] == 0 and res["scored"] == 360
