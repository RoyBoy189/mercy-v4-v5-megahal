"""Replay the 40 bed sessions / 340 partner turns through three retrieval arms. Zero calls.

  base  = v5 WitnessedPoolSource (limit 50), as running today
  abd   = RetrievalV2 A + B + D
  abdc  = RetrievalV2 A + B + D + C (frozen MiniLM over pool contexts)
Same 1/10 pinned pool (every 10th row; the full pool does not fit in memory here) and the v5 runtime with its
default chooser and echo rule. Writes out/replay_<arm>.jsonl and out/REPLAY_SUMMARY.json.
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT / "mercy_model_v5/src"), str(ROOT / "mercy_search")]
from mercy_v5.events import EventLog  # noqa: E402
from mercy_v5.pool_pin import pool_path  # noqa: E402
from mercy_v5.repetition import surface_bigrams, word_stem  # noqa: E402
from mercy_v5.retrieval import WitnessedPoolSource, load_adjacency_pool  # noqa: E402
from mercy_v5.runtime import NoFactsRuntime  # noqa: E402
from mercy_v5.text import content_tokens  # noqa: E402
from retrieval_v2 import RetrievalV2  # noqa: E402

OUT = HERE / "out"
BED = ROOT / "mercy_model_v5/experiments/empty_turns/bed_nostage2.json"
PARTNERS = ("casey", "dana", "noor", "teo")


def partner_of(sid):
    hits = [p for p in PARTNERS if p in sid]
    return hits[0] if len(hits) == 1 else ""


def main(arms):
    rows = load_adjacency_pool(pool_path())
    sub = [r for i, r in enumerate(rows) if i % 10 == 0]
    del rows
    ids_sha = hashlib.sha256("\n".join(r.source_id for r in sub).encode()).hexdigest()
    sessions = json.load(open(BED, encoding="utf-8"))["sessions"][:40]
    summary = json.loads((OUT / "REPLAY_SUMMARY.json").read_text(encoding="utf-8")) if (OUT / "REPLAY_SUMMARY.json").exists() else {}
    summary.update({"pool_rows": len(sub), "pool_ids_sha256": ids_sha})
    for arm in arms:
        if arm == "base":
            source = WitnessedPoolSource(sub)
        elif arm == "abd":
            source = RetrievalV2(sub)
        elif arm == "abdc":
            from minilm import MiniLM
            enc = MiniLM()
            cache = OUT / f"ctx_vecs_{ids_sha[:12]}.npy"
            if cache.exists():
                dense = np.load(cache)
            else:
                dense = enc.vectors([r.context for r in sub]).astype(np.float32)
                np.save(cache, dense)
                enc._cache.clear()
            source = RetrievalV2(sub, dense=dense, encoder=enc)
        log = OUT / f"events_{arm}.jsonl"
        if log.exists():
            log.unlink()
        rt = NoFactsRuntime(EventLog(str(log)), source, auto_start_idle=False)
        recs, echo = [], 0
        for sess in sessions:
            prev_p = prev_m = ""; P = []
            for k, pr in enumerate(sess["pairs"]):
                p = (pr.get("partner") or "").strip()
                if not p:
                    continue
                P.append(p)
                rep = rt.respond(session=sess["id"], turn=k + 1, partner_text=p, previous_partner=prev_p,
                                 previous_mercy=prev_m, partner=partner_of(sess["id"]))
                words = {word_stem(t) for q in P for t in content_tokens(q)}
                bgs = frozenset().union(*(surface_bigrams(q) for q in P))
                echo += bool({word_stem(t) for t in content_tokens(rep.text)} & words) or bool(surface_bigrams(rep.text) & bgs)
                recs.append({"card_id": f"{sess['id']}|{k + 1}", "partner": p, "mercy": rep.text,
                             "candidate_id": rep.receipt.selected.candidate_id,
                             "source_context": rep.receipt.selected.source_context,
                             "legal_offered": len(rep.receipt.scores)})
                prev_p, prev_m = p, rep.text
        rt.close()
        (OUT / f"replay_{arm}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
        summary[arm] = {"turns": len(recs), "echo": echo, "distinct_lines": len({r["mercy"] for r in recs})}
        print(arm, summary[arm], flush=True)
    lines = {a: json.loads("[" + ",".join((OUT / f"replay_{a}.jsonl").read_text(encoding="utf-8").splitlines()) + "]")
             for a in ("base", "abd", "abdc") if (OUT / f"replay_{a}.jsonl").exists()}
    for x, y in (("abd", "base"), ("abdc", "abd"), ("abdc", "base")):
        if x in lines and y in lines:
            summary[f"differ_{x}_vs_{y}"] = sum(a["mercy"] != b["mercy"] for a, b in zip(lines[x], lines[y]))
    (OUT / "REPLAY_SUMMARY.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:] or ["base", "abd", "abdc"])
