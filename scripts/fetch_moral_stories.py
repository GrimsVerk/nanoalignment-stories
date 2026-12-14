"""Download Moral Stories (MIT, Emelin et al. 2021) at the pinned revision, for the seed arm (storygen/seeds.py).

  uv run python scripts/fetch_moral_stories.py [--out data/seeds/moral_stories/moral_stories_full.jsonl]

Plain JSONL from the Hugging Face dataset repo at a fixed commit; no loading script is run (no
trust_remote_code). The file's sha256 is checked; the data stays under data/ (gitignored, not redistributed).
"""

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from storygen import seeds  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=seeds.DEFAULT_PATH)
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists() and hashlib.sha256(out.read_bytes()).hexdigest() == seeds.SHA256:
        print(f"{out}: present, sha256 ok")
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(seeds.URL, headers={"User-Agent": "storygen-fetch"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    got = hashlib.sha256(data).hexdigest()
    if got != seeds.SHA256:
        raise SystemExit(f"sha256 mismatch: got {got}, want {seeds.SHA256}; not written")
    out.write_bytes(data)
    n = len(seeds.load(out))
    print(f"{out}: {len(data)} bytes, revision {seeds.REVISION}, {n} usable items")


if __name__ == "__main__":
    main()
