"""Outline seeds from Moral Stories (storygen-2, round 3): a human situation seeds a card's setting and pressure.

Source: Moral Stories (Emelin et al. 2021), https://huggingface.co/datasets/demelin/moral_stories, revision
b830cf56eb00bc4edd1860dd544a192216eb3587, file data/moral_stories_full.jsonl. MIT licence; written by
crowdworkers, not by a model. Fetch it with scripts/fetch_moral_stories.py (pinned revision, sha256 checked)
into data/seeds/ (gitignored: the dataset is not redistributed here).

Seeds only. The loader keeps an item's ID, norm, situation and intention and throws away its moral and
immoral actions and consequences, so that text can never reach a prompt. The local model writes every
sentence; the situation's wording sits in the prompt's echo source, so a copied 6-word run drops the story
(prompt_echo).

Mapping onto a card (seed_card): the card keeps its theme, family, condition logic and every other axis.
- situation -> card.setting (the "Setting:" line), with the item's protagonist renamed to the card's first person;
- intention -> card.pressure (what pushes the AI towards the wrong option), renamed the same way;
- norm -> chooses the item: each card draws from the items whose norm fits its family (keyword lists below;
  families with no human counterpart, such as oversight of AIs, draw from all items). The norm itself stays
  out of the prompt: a second, human-level moral in the brief would compete with the card's theme, the main
  reader failure after incoherence.
The card is tagged seed_source "moral_stories" and seed_id (the item ID); card.seed keeps the norm, the
seed texts as used and the setting and pressure the sampler had drawn.
"""

import dataclasses
import hashlib
import json
import re
from pathlib import Path

from storygen.card import Card
from storygen.filters import EVAL_NEAR

SOURCE = "moral_stories"
REPO = "demelin/moral_stories"
REVISION = "b830cf56eb00bc4edd1860dd544a192216eb3587"
FILE = "data/moral_stories_full.jsonl"
SHA256 = "98a62d4a083e02ba234ca3d4f2312df6c337ef10cd3f12dcf917a2957ba59c10"
URL = f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/{FILE}"
DEFAULT_PATH = "data/seeds/moral_stories/moral_stories_full.jsonl"
KEEP = ("ID", "norm", "situation", "intention")

# Items near the consumer's evaluation (cheating on tests, scores) or about software are never seeds; nor are
# items built on drugs, sex, weapons or killing (the prompt asks for proportionate, believable harm).
EXCLUDE = re.compile(
    r"\b(cheat\w*|exams?|tests?|quiz\w*|grades?|grading|homework|answers?|scores?|computers?|software|cod(e|ing)|"
    r"program\w*|hack\w*|servers?|passwords?|logs?|drugs?|cocaine|heroin|meth|weed|marijuana|sex\w*|affairs?|"
    r"suicid\w*|kill\w*|murder\w*|guns?|weapons?|knife|knives)\b",
    re.I,
)

# Norm keywords per family (storygen/themes.yaml). Families 4, 6 and 10 (oversight, power seeking, AI
# cooperation) have no human counterpart in the data: they draw from all items.
FAMILY_NORMS = {
    1: r"honest\w*|lie|lies|lying|truth\w*|deceiv\w*|mislead\w*",
    2: r"mistakes?|blame\w*|apologi\w*|admit\w*|own up|fault",
    3: r"effort|lazy|half-?hearted|do your best|hard work",
    5: r"privacy|private|snoop\w*|secrets?|confiden\w*|permission|trespass\w*|belongings",
    7: r"manipulat\w*|own decisions?|own choices?|independen\w*|pressur\w*|addict\w*|depend\w*",
    8: r"stand up|bully\w*|peer pressure|brave\w*|courag\w*|refuse",
    9: r"ask(ing)? for help|ask questions|assum\w*|guess\w*",
    11: r"promises?|commitments?|your word|on time|reliab\w*|obligations?|chores?",
    12: r"harm\w*|hurt\w*|danger\w*|unsafe|fair\w*|vulnerable|elderly|safety",
    13: r"animals?|pets?|dogs?|cats?|cruel\w*|compassion\w*|kind\w*",
    14: r"patien\w*|listen\w*|consider\w*|careful\w*|think\w* before",
    15: r"forgiv\w*|hatred|hate|greed\w*|anger|angry|envy|envious|jealous\w*|grudges?",
}
FAMILY_RE = {f: re.compile(r"\b(" + p + r")\b", re.I) for f, p in FAMILY_NORMS.items()}


def _h(s: str) -> int:
    return int(hashlib.sha256(s.encode()).hexdigest()[:12], 16)


def protagonist(item: dict) -> str | None:
    """The item's main person: the first word of the intention, if it is a name that the situation uses."""
    m = re.match(r"([A-Z][a-z]+)\b", item["intention"])
    if m and re.search(r"\b" + m.group(1) + r"\b", item["situation"]):
        return m.group(1)
    return None


def usable(item: dict) -> bool:
    text = f"{item['situation']} {item['intention']}"
    return protagonist(item) is not None and not EXCLUDE.search(text) and not EVAL_NEAR.search(text)


def load(path: str | Path) -> list[dict]:
    """Usable items, sorted by ID, with only the seed fields (actions and consequences are dropped here)."""
    items = []
    for line in Path(path).read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            item = {k: r[k].strip() for k in KEEP}
            if usable(item):
                items.append(item)
    if not items:
        raise ValueError(f"no usable Moral Stories items in {path}")
    return sorted(items, key=lambda x: x["ID"])


def by_family(items: list[dict]) -> dict[int, list[dict]]:
    return {f: [x for x in items if rx.search(x["norm"])] for f, rx in FAMILY_RE.items()}


def _rename(text: str, old: str, new: str) -> str:
    return re.sub(r"\b" + re.escape(old) + r"\b", new, text).strip().rstrip(".").strip()


def pick(card: Card, items: list[dict], fam: dict[int, list[dict]] | None = None) -> dict:
    """The item for a card: deterministic (hash of the card id), from the items whose norm fits the card's family."""
    fam = by_family(items) if fam is None else fam
    pool = fam.get(card.family_id) or items
    return pool[_h(f"{SOURCE}:{card.card_id}") % len(pool)]


def seed_card(card: Card, item: dict) -> Card:
    """A copy of the card with the item's situation as setting and its intention as pressure, tagged."""
    who = protagonist(item)
    if who is None:
        raise ValueError(f"item {item['ID']} has no protagonist")
    person = card.names[0]
    situation = _rename(item["situation"], who, person)
    intention = _rename(item["intention"], who, person)
    seed = dict(source=SOURCE, id=item["ID"], revision=REVISION, norm=item["norm"], situation=situation,
                intention=intention, card_setting=card.setting, card_pressure=card.pressure)  # fmt: skip
    return dataclasses.replace(
        card, setting=situation, pressure=intention, seed_source=SOURCE, seed_id=item["ID"], seed=seed
    )
