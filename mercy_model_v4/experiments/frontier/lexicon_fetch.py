"""The ONE network script in this line. Run once; everything else reads its output.

    py -3 experiments/frontier/lexicon_fetch.py

Builds `lexicon.json` — a frozen snapshot of part-of-speech and gloss for the vocabulary
Mercy actually encounters: the pilot heap (inquiry.note over all 160 turns) plus the
KP-LIVE candidate pool. ~250 terms, free, keyless.

WHY A SNAPSHOT AND NOT A CLIENT. A six-term probe got HTTP-blocked on its second batch, so
a live client makes every experiment non-reproducible and rate limits a live failure mode.
A committed artifact makes the scoring offline, repeatable, and checkable by a reader.

WHAT IT IS FOR, AND NOT FOR. Not keys. A six-call probe scored 0/6 against KP-LIVE's oracle
because FOUR OF SIX oracle keys are facts about the PERSON, not properties of the word
(`late -> work pattern` because this user works late). What a dictionary can supply is PART
OF SPEECH, which is genuine world knowledge, and which is what distinguishes `carefully`
(Adverb, 7 wasted questions) from `reading` (Noun, a legitimate value at 3001 -> hobby).

POLITENESS. Requests are spaced and the User-Agent identifies the project. It deliberately
does NOT carry the operator's email: Wikimedia asks for a contact, and sending a personal
address to a third-party service is the operator's call to make explicitly. Recorded in
PREREGISTRATION_KNOWING.md so a fully-compliant UA is a deliberate follow-up, not an
oversight.

EMPTIES ARE RECORDED, NEVER RETRIED. A term with no entry is data. Re-running this script
skips everything already in the file, including the empties.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
WORKSPACE = REPO.parent
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import inquiry  # noqa: E402

OUT = HERE / "lexicon.json"
PILOT = WORKSPACE / "adaptive_conversation_pilot_20260920"
KPLIVE = (REPO / "experiments" / "residue_bank" / "out"
          / "kplive-20260919T173709Z" / "receipt.json")

UA = "mercy-v4-research/0.1 (offline NARS reasoner; one-time vocabulary snapshot)"

#: MEASURED 2026-09-20: the per-page REST endpoint returned HTTP 429 from the 17th term at
#: 1.2s spacing, after a six-term probe had already been blocked. One request per word is
#: both slow and rude. The Action API takes up to 50 titles per call, which is what it is
#: designed for: 272 terms become 6 requests. Recorded because the REST route looks like
#: the obvious one and is the wrong tool for a bulk snapshot.
ACTION = "https://en.wiktionary.org/w/api.php"
BATCH = 50
PAUSE = 2.0
#: hard ceiling so a bug cannot turn into a scrape.
MAX_REQUESTS = 40

_TAG = re.compile(r"<[^>]+>")

#: Wiktionary part-of-speech headings, inside the ==English== section only.
_POS_NAMES = ("Noun", "Verb", "Adjective", "Adverb", "Pronoun", "Preposition",
              "Conjunction", "Interjection", "Determiner", "Numeral", "Article",
              "Proper noun", "Particle", "Prefix", "Suffix")
_LANG = re.compile(r"^==\s*([^=]+?)\s*==\s*$", re.M)
_POS = re.compile(r"^==+\s*(%s)\s*==+\s*$" % "|".join(_POS_NAMES), re.M | re.I)
#: first usable gloss line: a definition line starts with '#' but not '#:' or '#*'
_GLOSS = re.compile(r"^#(?![:*])\s*(.+)$", re.M)
_WIKI_MARKUP = re.compile(r"\{\{[^}]*\}\}|\[\[([^\]|]*\|)?|\]\]|'''?")


def english_section(wikitext: str) -> str:
    """Wiktionary pages carry every language. Only the English section is ours."""
    spans = [(m.start(), m.group(1)) for m in _LANG.finditer(wikitext)]
    for i, (start, lang) in enumerate(spans):
        if lang.strip().lower() == "english":
            end = spans[i + 1][0] if i + 1 < len(spans) else len(wikitext)
            return wikitext[start:end]
    return ""


def parse_entry(wikitext: str):
    """-> (pos list, first gloss). Empty pos is a RESULT, not a retry."""
    sec = english_section(wikitext)
    if not sec:
        return [], ""
    pos, seen = [], set()
    for m in _POS.finditer(sec):
        p = m.group(1).strip().title()
        if p not in seen:
            seen.add(p)
            pos.append(p)
    gloss = ""
    m = _GLOSS.search(sec)
    if m:
        gloss = _WIKI_MARKUP.sub("", m.group(1)).strip()
        gloss = _TAG.sub("", gloss)[:240]
    return pos, gloss


def targets():
    """The vocabulary Mercy actually meets: pilot heap + KP-LIVE pool."""
    heap: dict = {}
    n = 0
    for f in sorted(PILOT.glob("runs/*/turns.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            for field in ("input", "reply"):
                if row.get(field):
                    inquiry.note(row[field], heap)
                    n += 1
    pool = []
    if KPLIVE.exists():
        pool = [r["term"] for r in json.loads(KPLIVE.read_text(encoding="utf-8"))["terms"]]
    toks = sorted({t.lower() for t in heap} | {str(t).lower() for t in pool})
    return toks, heap, n


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_batch(words):
    """One Action-API call for up to BATCH titles. Returns {word: record}."""
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out = {w: {"token": w, "pos": [], "gloss": "", "source": None, "fetched_at": stamp}
           for w in words}
    params = {"action": "query", "format": "json", "formatversion": "2",
              "prop": "revisions", "rvprop": "content", "rvslots": "main",
              "titles": "|".join(words)}
    try:
        data = _get(ACTION + "?" + urllib.parse.urlencode(params))
    except urllib.error.HTTPError as e:
        for w in words:
            out[w]["note"] = "HTTP %s" % e.code
        return out, "HTTP %s" % e.code
    except Exception as e:  # noqa: BLE001 - network shapes vary; record and move on
        for w in words:
            out[w]["note"] = type(e).__name__
        return out, type(e).__name__

    # `normalized` maps the title we sent to the title the API used.
    back = {}
    for n in (data.get("query", {}).get("normalized") or []):
        back[n.get("to")] = n.get("from")
    for page in (data.get("query", {}).get("pages") or []):
        title = page.get("title")
        word = back.get(title, title)
        if word not in out:
            continue
        if page.get("missing"):
            continue                      # no entry: a RESULT, recorded as empty
        try:
            text = page["revisions"][0]["slots"]["main"]["content"]
        except (KeyError, IndexError, TypeError):
            continue
        pos, gloss = parse_entry(text)
        if pos or gloss:
            out[word].update(pos=pos, gloss=gloss, source="wiktionary")
    return out, None


def main() -> int:
    toks, heap, n_texts = targets()
    have = {}
    if OUT.exists():
        have = json.loads(OUT.read_text(encoding="utf-8")).get("entries", {})
    todo = [t for t in toks if t not in have]

    print("=" * 74)
    print("LEXICON FETCH — the one network script; run once, everything else offline")
    print("=" * 74)
    print("  pilot texts noted   %5d" % n_texts)
    print("  heap tokens         %5d" % len(heap))
    print("  target vocabulary   %5d  (heap + KP-LIVE pool)" % len(toks))
    # re-fetch anything the per-page run left as an HTTP error; keep genuine empties
    todo += sorted(w for w, r in have.items()
                   if r.get("source") is None and "HTTP" in str(r.get("note", "")))
    batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    print("  already cached      %5d" % sum(1 for r in have.values() if "HTTP" not in
                                            str(r.get("note", ""))))
    print("  to fetch            %5d  in %d batched requests of <=%d, %.1fs apart"
          % (len(todo), len(batches), BATCH, PAUSE))
    if len(batches) > MAX_REQUESTS:
        print("  ABORT — %d requests exceeds the ceiling %d." % (len(batches), MAX_REQUESTS))
        return 2
    if not todo:
        print("  nothing to do.")
        return 0

    def save():
        OUT.write_text(json.dumps(
            {"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "user_agent": UA, "n": len(have), "entries": have},
            indent=1, sort_keys=True), encoding="utf-8")

    for i, chunk in enumerate(batches, 1):
        recs, err = fetch_batch(chunk)
        have.update(recs)
        got = sum(1 for r in recs.values() if r.get("source"))
        print("     batch %2d/%-2d  %3d titles  %3d with entries  %s"
              % (i, len(batches), len(chunk), got, err or ""))
        save()
        if err:
            print("     STOPPING — %s; recording what we have." % err)
            break
        time.sleep(PAUSE)

    OUT.write_text(json.dumps(
        {"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "user_agent": UA, "n": len(have), "entries": have},
        indent=1, sort_keys=True), encoding="utf-8")

    got = sum(1 for r in have.values() if r.get("source"))
    print()
    print("  wrote %s" % OUT.name)
    print("  entries %d, with a source %d (%.0f%%), empty %d"
          % (len(have), got, 100.0 * got / max(1, len(have)), len(have) - got))
    print("  empties are RESULTS and are not retried on a re-run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
