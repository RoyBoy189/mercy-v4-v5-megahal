"""Bootstrap pass: a pretrained LM paraphrases the scaffold corpus ONCE,
offline. Deployed weights never derive from it — this produces text, which
`corpus_build --paraphrases` vets (rule parse-back OR slot alignment, no slot
mutation, dedup, held-filler leak guard) before a single row reaches training.

    py -3 -m mercy_v4.parser.paraphrase ^
        --requests parser_corpus/v1/paraphrase_requests.jsonl ^
        --out parser_corpus/v1/paraphrases.jsonl ^
        --model llama3.2:1b --n 6

Backends: `ollama` (default; local or cloud tag) over HTTP, or `echo` for a
plumbing smoke test (returns the scaffold unchanged — vetting should keep it,
since the rule parser recovers the gold by construction).

Record the model, prompt version, and date in the stats report / run notes
(prereg §6: the bootstrap LM, version, and prompt are recorded).
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

#: v2 pins the VALUE only. v1 pinned key *and* value, which left almost nothing to
#: vary — measured on 924 v1 paraphrases: median similarity to source 0.80, key
#: present verbatim in 68% of kept observe rows, and **59% of kept rows accepted
#: only because the rule parser already recovered the gold**. A battery that is 59%
#: rule-solvable cannot measure "phrasings the rule parser cannot handle", which is
#: the entire point of B2. See docs/PARSER_PREREGISTRATION.md (amendment 2026-07-27).
#:
#: Only the value must survive verbatim — that is what the span certificate needs.
#: `constrained_decode` treats `key` as generated free text, not a copied span, so
#: the parser can emit key=preference for "I love rainy mornings", which is exactly
#: the human phrasing that measured 0% first-contact comprehension.
PROMPT_VERSION = "v2"

_PROMPT = """Rewrite one utterance {n} different natural ways, as a real person would text.

Rules:
- Keep the meaning exactly. Do not answer it, do not explain, do not negate it.
- Keep these exact strings unchanged: {keep}
- Do NOT name the category directly if a person wouldn't. Prefer "I'm really into X"
  or "X is the one for me" over "my favourite thing is X".
- Vary structure, not just words: contractions, fronting, casual asides, hedges that
  do not change how certain the speaker is.
- Output exactly {n} lines, numbered 1-{n}, nothing else.

Utterance: {text}
"""


def _ollama_generate(model: str, prompt: str, *, host: str = "http://localhost:11434",
                     timeout: int = 300, retries: int = 4,
                     temperature: float = 0.9) -> str:
    """One generation, with retries.

    A cloud-proxied tag can stall on any single request; without retries the
    whole pass dies and an hour of completed work is lost (it did — a lone
    TimeoutError killed the first B2 run at 210 rows). Transient failures are
    retried with backoff; a request that fails every attempt is skipped by the
    caller rather than aborting the pass.

    `temperature` defaults to 0.9 (paraphrase diversity); the critic passes
    0.0 — a verdict that flip-flops between calls is not a verdict.
    """
    body = json.dumps({"model": model, "prompt": prompt, "stream": False,
                       "options": {"temperature": temperature}}).encode("utf-8")
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(host + "/api/generate", data=body,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))["response"]
        except Exception as exc:                       # timeout, 5xx, reset...
            last = exc
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"generation failed after {retries} attempts: {last}")


#: Fields that MUST survive a paraphrase verbatim.
#:
#: `key` is deliberately absent (v2). It has to be recoverable by the parser, but
#: not by *copying* — a person says "I'm really into the roots" and never utters
#: "favourite band". Pinning it forced every paraphrase into the rule parser's own
#: `my <key> is <value>` frame. `value` stays pinned because the span certificate
#: rejects any emission whose value is not a literal substring, and `surface` stays
#: because a taught pattern IS the string being taught.
_PINNED_FIELDS = ("value", "surface")


def _keep_strings(row: Dict) -> str:
    gold_fields = row["gold_fields"]
    keep = [f"'{gold_fields[f]}'" for f in _PINNED_FIELDS if gold_fields.get(f)]
    return ", ".join(keep) if keep else "(none — rephrase freely)"


def _parse_numbered(response: str, n: int) -> List[str]:
    out = []
    for line in response.splitlines():
        m = re.match(r"^\s*\d+[.)]\s*(.+?)\s*$", line)
        if m:
            out.append(m.group(1))
    return out[:n]


_CRITIC_EXTRACT_PROMPT = """Read this utterance from casual chat.
Utterance: "{text}"
What does the utterance say the {whose} {key} is, and how often?
The utterance is a deliberate paraphrase — it will usually NOT name "{key}"
directly; infer the category from meaning ("I'm really into X" addresses a
favourite/like category). Hedges (maybe, I think, I guess) change certainty,
not the value or frequency — report what is claimed, hedged or not.
A denial or negation still addresses the key: "I never eat X" names value X
with frequency "never" — report the value it names even when it is denied.
Answer with JSON only, no other text:
{{"value": <the value the utterance names for {key}, or null only if the
utterance is not about {key} at all>,
 "frequency": <how often the claim holds: "never", "rarely", "occasionally",
"sometimes", "often", "usually", "always", or "unquantified" if the utterance
gives no frequency>}}
"""

#: c3 replaces the yes/no verdict with an EXTRACTION round-trip (Roy's call,
#: 2026-08-10, on the NO-GO's Blocker 1). c2's measured lesson: a propositional
#: "does this express key=value?" is the wrong instrument for a quantified
#: gold — the claim is "key=value holds at frequency f", and a yes/no judge
#: fights every f≈0 row (c2 recovered only 6/12 false rejects; the mass sat at
#: "never"/"hardly ever"). c3 has the model do what it is good at — reading —
#: and code do the judging: extract (value, frequency-band), compare to gold
#: deterministically. This is also what DATA_CURATION_RESEARCH Findings 3-4
#: actually specify ("an independent structured re-read must recover the gold
#: key/value"). The STRENGTH axis is deliberately not judged here: it stays
#: with corpus_build's asymmetric cue vet, which owns it (REGRET_RESEARCH §3 —
#: rejecting in proportion to a detector's blind spots is the propensity bias).
#: The c1/c2 verdict-prompt machinery is retained BELOW because
#: c1/c2-provenance rows exist in paraphrases_train.jsonl and tests pin their
#: byte shape.
CRITIC_VERSION = "c3"

#: Frequency bands, ordered. Gold freq literals map 1:1; compatibility is exact
#: band or adjacent EXCEPT "never" (a denial is not adjacent to a hedge).
_BANDS = ("never", "rarely", "occasionally", "sometimes", "often", "usually",
          "always")
_FREQ_TO_BAND = {0.0: "never", 0.2: "rarely", 0.35: "occasionally",
                 0.5: "sometimes", 0.7: "often", 0.85: "usually", 1.0: "always"}


def extraction_prompt(text: str, gold: Dict, whose: str) -> str:
    return _CRITIC_EXTRACT_PROMPT.format(whose=whose, key=gold["key"],
                                         value=gold["value"], text=text)


def _norm_value(s: str) -> str:
    t = " ".join(str(s).lower().split()).strip(".!?,'\"")
    return re.sub(r"^(the|a|an) ", "", t)


def _parse_extraction(resp: str) -> Optional[Dict]:
    """First {...} block -> dict, else None. Models wrap JSON in prose often
    enough that strict parsing alone would leak rows into 'unclear'."""

    m = re.search(r"\{.*\}", resp, re.DOTALL)
    if not m:
        return None
    try:
        ext = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    return ext if isinstance(ext, dict) else None


def _judge_extraction(ext: Optional[Dict], gold: Dict) -> str:
    """agree | disagree | unclear, by deterministic comparison — the model
    reads, the code judges. 'unclear' never rejects (corpus_build only refuses
    'disagree'), so extraction failures cost a filter, not a row."""

    if not ext or not ext.get("value"):
        return "unclear"
    if _norm_value(ext["value"]) != _norm_value(gold["value"]):
        return "disagree"                       # wrong value: the core drift
    freq = gold.get("frequency")
    gold_band = "unquantified" if freq is None else _FREQ_TO_BAND.get(float(freq))
    ext_band = str(ext.get("frequency") or "unquantified").lower()
    if ext_band not in _BANDS + ("unquantified",):
        return "unclear"
    if gold_band == "unquantified":
        # an added quantifier IS drift (freq None defaults to 1.0 downstream)
        return "agree" if ext_band == "unquantified" else "disagree"
    if ext_band == "unquantified":
        # a faithful paraphrase carries the quantifier (c2's finding);
        # dropping it silently upgrades f=0.2 to f=1.0
        return "disagree"
    if gold_band == "never" or ext_band == "never":
        return "agree" if gold_band == ext_band else "disagree"
    return "agree" if abs(_BANDS.index(ext_band)
                          - _BANDS.index(gold_band)) <= 1 else "disagree"


def _critic_verdict(model: str, text: str, gold: Dict, *, host: str) -> str:
    """Round-trip critic (DATA_CURATION_RESEARCH Findings 3-4): an independent
    structured re-read of the paraphrase must recover the gold key/value.
    Returns 'agree' | 'disagree' | 'unclear'. Only observe golds with a
    key+value are checkable this way; anything else is 'unclear' by design."""

    if gold.get("op") != "observe" or not gold.get("key") or not gold.get("value"):
        return "unclear"
    whose = "speaker's" if gold.get("subject") != "agent" else "assistant's"
    prompt = extraction_prompt(text, gold, whose)
    try:
        resp = _ollama_generate(model, prompt, host=host,
                                temperature=0.0).strip()
    except RuntimeError:
        return "unclear"
    return _judge_extraction(_parse_extraction(resp), gold)


# --- legacy c1/c2 verdict prompts (superseded by c3 above) ---------------------
# Retained because c1/c2-provenance rows exist in paraphrases_train.jsonl and
# test_paraphrase_critic pins their byte shape (the "unquantified rows vetted
# under c1 need no re-scoring" claim rests on that byte identity).

_CRITIC_PROMPT = """An utterance from casual chat is claimed to express: the {whose} {key} is {value}.
Utterance: "{text}"
The utterance is a deliberate paraphrase — it will usually NOT name "{key}"
directly. Strong preference or choice statements COUNT as the claim: "I'm
really into {value}", "{value} is the one", "I'm obsessed with {value}",
"it's {value} for me", "I spend my time on {value}" all express it.
Answer NO only on real meaning drift: a negation, a different value, a
different attribute, or a mere mention of {value} without preferring it.
"""

_CRITIC_ANSWER = """Answer YES or NO only.
"""

#: How a quantified gold is expected to surface in the paraphrase. Mirrors
#: `perception.FREQUENCY_CUES`, which is what actually parses these back.
_FREQ_WORDS = {
    1.0: "always", 0.85: "usually or generally", 0.7: "often",
    0.5: "sometimes", 0.35: "occasionally", 0.2: "rarely or seldom",
    0.0: "never (or an outright denial)",
}

_CRITIC_FREQ_CLAUSE = """IMPORTANT — this claim is QUANTIFIED. The speaker asserts it holds
{quant}, not unconditionally. A faithful paraphrase therefore CARRIES that
quantifier, so hedged, infrequent or negative-sounding wording is EXPECTED
here and is NOT drift: "I {quant_short} {value}" is a correct rendering, and
at frequency 0.0 an outright denial is the correct rendering. Judge only
whether the utterance is about {key} = {value} at roughly that frequency;
answer NO if it names a different value or attribute, or if it flips the
frequency (e.g. says "always" for a "rarely" claim).
"""

#: c1 fixed c0's systematic false-disagree: c0 asked whether the utterance
#: "actually says" the literal claim, but the generator prompt (v2) pushes
#: paraphrases AWAY from naming the key — so c0 rejected exactly the
#: rule-blind phrasings B2 exists to carry ("I'm really into purple" for
#: favorite color=purple), the vet circularity in a new costume. Measured:
#: 63% disagree on the first 600 train-side rows, near-all false on audit.
#:
#: c2 fixes the SAME failure entering through a third door — the frequency
#: axis (audit 2026-08-10). c1 lists "a negation" as drift and never mentions
#: quantifiers, so on an f=0.2 gold it was working exactly as written when it
#: rejected "I rarely speak spanish" — but preserving "rarely" is precisely
#: what a faithful paraphrase of a rarely-claim does. Measured over the 14,508
#: train-side rows: quantified golds disagree at 38.2% vs 12.2% unquantified,
#: 66.5% of ALL rejects are quantified, and within them the rejection tracks
#: how negated the claim is (f=0.2: 1,066 and f=0.0: 614, against f=1.0: 15).
#: That is the vet selecting against exactly the rows the frequency family
#: exists to carry — and frequency is measured load-bearing (W7, delta +0.667).
#: c2 is byte-identical to c1 when the gold carries no frequency, so already
#: vetted unquantified rows need no re-scoring (pinned by test_paraphrase).
#:
#: MEASURED, and it is an improvement rather than a fix (probe 2026-08-10,
#: gpt-oss:20b-cloud, 12 REAL c1-rejected quantified rows + 6 constructed
#: negatives): drift detection holds at **6/6** — wrong value, wrong attribute,
#: frequency flipped in both directions, mere mention and unrelated text are
#: all still caught, so the clause did not simply make the critic permissive.
#: But recovery of the false rejects is only **6/12**. The split is systematic:
#: c2 now accepts "rarely / not often / every now and then" and still rejects
#: the strongly-negative end ("never", "hardly ever", "almost never", "isn't
#: really") — which is where the mass is (f=0.2: 1,066 rejects, f=0.0: 614).
#:
#: Root cause, stated so the next attempt does not tune blindly: a yes/no
#: "does this utterance express key=value?" is the wrong INSTRUMENT for a
#: quantified gold. The claim is not "key=value", it is "key=value holds at
#: frequency f", and a propositional verdict will always fight an f≈0 row.
#: The likely fix is c3 as an EXTRACTION round-trip — ask the critic what
#: attribute, value and frequency-band the utterance carries, then compare to
#: gold — which is also what DATA_CURATION_RESEARCH Findings 3–4 actually
#: specify ("an independent structured re-read must recover the gold
#: key/value"). **Chosen by Roy 2026-08-10 and implemented above (c3).**


def critic_prompt(text: str, gold: Dict, whose: str) -> str:
    """The legacy c1/c2 verdict prompt for one row (quantified golds get the
    frequency clause; unquantified get exactly the c1 prompt). Superseded by
    the c3 extraction prompt for verdicts; kept for provenance/tests."""
    body = _CRITIC_PROMPT.format(whose=whose, key=gold["key"],
                                 value=gold["value"], text=text)
    freq = gold.get("frequency")
    if freq is None:
        return body + _CRITIC_ANSWER
    quant = _FREQ_WORDS.get(float(freq), f"with frequency {freq}")
    return body + _CRITIC_FREQ_CLAUSE.format(
        quant=quant, quant_short=quant.split(" or ")[0],
        key=gold["key"], value=gold["value"]) + _CRITIC_ANSWER


def _rejudge(args) -> int:
    """Re-run the critic on selected rows of an existing paraphrases file and
    rewrite it atomically. Resumable: output is 1:1 with input rows in order,
    so a killed run restarts after the rows already in the tmp file. Per-row
    provenance (bootstrap.critic_prompt) records which prompt produced each
    verdict — a file legitimately holds mixed provenance (c1 rows re-judged
    to c3 keep their history in the change, not in a rewritten past)."""

    path = args.rejudge
    targets = set(args.rejudge_verdicts.split(","))
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    critic_model = args.critic_model or args.model
    tmp = path.with_suffix(path.suffix + ".rejudge.tmp")
    start = 0
    if tmp.exists():
        start = sum(1 for l in tmp.read_text(encoding="utf-8").splitlines()
                    if l.strip())
        print(f"resume: {start} rows already written", flush=True)
    judged = 0
    with tmp.open("a", encoding="utf-8", newline="\n") as out:
        for i, row in enumerate(rows):
            if i < start:
                continue
            boot = row.get("bootstrap") or {}
            if (boot.get("critic") in targets
                    and boot.get("critic_prompt") != CRITIC_VERSION):
                boot["critic"] = _critic_verdict(
                    critic_model, row["text"], row["gold"], host=args.host)
                boot["critic_model"] = critic_model
                boot["critic_prompt"] = CRITIC_VERSION
                judged += 1
                if args.throttle:
                    time.sleep(args.throttle)
            out.write(json.dumps(row, ensure_ascii=True, sort_keys=True) + "\n")
            if (i + 1) % 250 == 0:
                out.flush()
                print(f"{i + 1}/{len(rows)} rows, {judged} rejudged", flush=True)
    tmp.replace(path)
    print(f"done: {judged} rows rejudged under {CRITIC_VERSION} -> {path}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--requests", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--model", default="llama3.2:1b")
    ap.add_argument("--n", type=int, default=6, help="paraphrases per scaffold")
    ap.add_argument("--limit", type=int, default=None, help="debug: first K requests only")
    ap.add_argument("--backend", choices=["ollama", "echo"], default="ollama")
    ap.add_argument("--throttle", type=float, default=1.5,
                    help="seconds between requests. A cloud-proxied tag 502s under "
                         "sustained no-gap load: the first B2 pass skipped 528 of 700 "
                         "requests on HTTP 502, and the same endpoint answered 6/6 "
                         "with a 1.5s gap. This is rate-limit courtesy, not latency.")
    ap.add_argument("--resume", action="store_true",
                    help="append to --out, skipping source ids already present "
                         "(a long cloud pass must survive a transient failure)")
    ap.add_argument("--host", default="http://localhost:11434")
    ap.add_argument("--critic", action="store_true",
                    help="run the round-trip critic on every paraphrase (ollama "
                         "backend only) and record its verdict in "
                         "bootstrap.critic; corpus_build rejects 'disagree'")
    ap.add_argument("--critic-model", default=None,
                    help="model for the critic pass; defaults to --model. Using a "
                         "DIFFERENT model than the generator is the point of a "
                         "critic (independent re-read), but same-model is allowed.")
    ap.add_argument("--rejudge", type=Path, default=None,
                    help="re-run the critic on rows of an existing paraphrases "
                         "file whose verdict is in --rejudge-verdicts, then exit")
    ap.add_argument("--rejudge-verdicts", default="disagree",
                    help="comma-separated verdicts to re-judge (default: disagree)")
    args = ap.parse_args(argv)

    if args.rejudge:
        return _rejudge(args)
    if not args.requests or not args.out:
        ap.error("--requests and --out are required unless --rejudge is given")

    requests = [json.loads(l) for l in args.requests.read_text(encoding="utf-8").splitlines()
                if l.strip()]
    if args.limit:
        requests = requests[: args.limit]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                done.add(json.loads(line)["source_id"])
        requests = [r for r in requests if r["id"] not in done]
        print(f"resume: {len(done)} source ids already done, "
              f"{len(requests)} remaining", flush=True)

    written, failed = 0, 0
    critic_model = args.critic_model or args.model
    with args.out.open("a" if args.resume else "w", encoding="utf-8", newline="\n") as out:
        for i, row in enumerate(requests):
            prompt = _PROMPT.format(n=args.n, keep=_keep_strings(row), text=row["text"])
            if args.backend == "echo":
                response = "\n".join(f"{k+1}. {row['text']}" for k in range(args.n))
            else:
                try:
                    response = _ollama_generate(args.model, prompt, host=args.host)
                except RuntimeError as exc:
                    # SKIP, do not abort: one unreachable request must not cost the
                    # whole pass (a lone timeout killed the first B2 run at 210 of
                    # 822). Skips are counted and reported, never silent.
                    failed += 1
                    print(f"  [skip {row['id']}] {exc}", flush=True)
                    continue
            if args.throttle and args.backend != "echo":
                time.sleep(args.throttle)
            gold = {"op": row["gold_op"], **row["gold_fields"]}
            for text in _parse_numbered(response, args.n):
                rec = {"text": text, "gold": gold, "context": row["context"],
                       "family": row["family"], "source_id": row["id"],
                       "bootstrap": {"backend": args.backend, "model": args.model,
                                     "prompt": PROMPT_VERSION}}
                if args.critic and args.backend == "ollama":
                    rec["bootstrap"]["critic"] = _critic_verdict(
                        critic_model, text, gold, host=args.host)
                    rec["bootstrap"]["critic_model"] = critic_model
                    rec["bootstrap"]["critic_prompt"] = CRITIC_VERSION
                    if args.throttle:
                        time.sleep(args.throttle)
                out.write(json.dumps(rec, ensure_ascii=True, sort_keys=True) + "\n")
                written += 1
            if (i + 1) % 25 == 0:
                out.flush()
                print(f"{i + 1}/{len(requests)} requests, {written} paraphrases, "
                      f"{failed} skipped", flush=True)
    print(f"done: {written} paraphrases from {len(requests)} requests "
          f"({failed} skipped) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
