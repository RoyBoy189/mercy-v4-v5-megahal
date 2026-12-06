"""Offline MiniLM response ranking using Mercy Search's frozen score B."""

from collections import Counter
from functools import lru_cache
from hashlib import sha256
import math
from pathlib import Path


REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL_FILES = {
    "model.safetensors": "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db",
    "config.json": "953f9c0d463486b10a6871cc2fd59f223b2c70184f49815e7efbcab5d8908b41",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "tokenizer_config.json": "acb92769e8195aabd29b7b2137a9e6d6e25c476a4f15aa4355c233426c61576b",
    "special_tokens_map.json": "303df45a03609e4ead04bc3dc1536d0ab19b5358db685b6f3da123d05ec200e3",
    "vocab.txt": "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3",
}
MAX_LENGTH = 384
NEG = float("-inf")


def default_snapshot():
    return Path.home() / ".cache/huggingface/hub/models--sentence-transformers--all-MiniLM-L6-v2/snapshots" / REVISION


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


# Original formula from mercy_searcher/prose_readings_screen_20261118/screen.py.
def score_B(q_tokens, cand_tokens):
    """q_tokens: [(token_id, unit_vec)]; cand_tokens: per candidate [(token_id, unit_vec)].  Weighted MaxSim."""
    n = len(cand_tokens)
    ids = [{t for t, _ in ct} for ct in cand_tokens]
    out = []
    for ct in cand_tokens:
        if not ct or not q_tokens:
            out.append(NEG)
            continue
        num = den = 0.0
        for t, qv in q_tokens:
            df = sum(t in s for s in ids)
            w = math.log((n + 1) / (df + 1)) + 1.0
            num += w * max(_dot(qv, cv) for _, cv in ct)
            den += w
        out.append(num / den)
    return out


class Encoder:
    def __init__(self, snapshot):
        for name, expected in MODEL_FILES.items():
            if sha256((snapshot / name).read_bytes()).hexdigest() != expected:
                raise ValueError(f"MiniLM snapshot file has the wrong checksum: {name}")
        import torch
        from transformers import AutoModel, AutoTokenizer

        self.torch = torch
        torch.set_num_threads(1)
        options = {"local_files_only": True, "trust_remote_code": False}
        self.tokenizer = AutoTokenizer.from_pretrained(str(snapshot), use_fast=True, **options)
        self.model = AutoModel.from_pretrained(str(snapshot), **options).eval()
        self.special = set(self.tokenizer.all_special_ids)
        self.truncated = Counter()

    @lru_cache(maxsize=512)
    def encode(self, text):
        limit_hit = len(self.tokenizer(text, truncation=False)["input_ids"]) > MAX_LENGTH
        enc = self.tokenizer([text], truncation=True, max_length=MAX_LENGTH, return_tensors="pt")
        with self.torch.inference_mode():
            hidden = self.model(**enc).last_hidden_state[0]
            normalize = self.torch.nn.functional.normalize
            pooled = normalize(hidden.mean(dim=0), p=2, dim=0).tolist()
            unit = normalize(hidden, p=2, dim=1).tolist()
        tokens = []
        for token_id, vector in zip(enc["input_ids"][0].tolist(), unit):
            piece = self.tokenizer.convert_ids_to_tokens(token_id).replace("##", "")
            if token_id not in self.special and any(char.isalnum() for char in piece):
                tokens.append((token_id, vector))
        return pooled, tokens, limit_hit

    def scores(self, question, texts, method):
        query, tokens, limit_hit = self.encode(question)
        self.truncated["question"] += limit_hit
        candidates = [self.encode(text) for text in texts]
        self.truncated["candidate"] += sum(item[2] for item in candidates)
        if method == "pooled":
            return [_dot(query, pooled) for pooled, _, _ in candidates]
        return score_B(tokens, [ct for _, ct, _ in candidates])

    def strongest_matches(self, question, texts, index):
        _, query, _ = self.encode(question)
        menus = [self.encode(text)[1] for text in texts]
        selected = menus[index]
        if not selected:
            return []
        ids = [{token for token, _ in candidate} for candidate in menus]
        pieces = self.tokenizer.convert_ids_to_tokens
        matches = []
        for token, vector in query:
            df = sum(token in candidate for candidate in ids)
            weight = math.log((len(ids) + 1) / (df + 1)) + 1.0
            score, best = max((_dot(vector, value), match) for match, value in selected)
            matches.append({"token": pieces(token), "matched": pieces(best), "weight": weight, "cosine": score})
        return sorted(matches, key=lambda match: match["weight"] * match["cosine"], reverse=True)[:6]


def rank(question, menu, method, encoder=None):
    if method == "fixed":
        return {"selected": menu[0]["id"], "status": "fixed", "scores": None}
    values = encoder.scores(question, [item["text"] for item in menu], method)
    winner = max(range(len(values)), key=values.__getitem__)
    scores = {item["id"]: value if math.isfinite(value) else None for item, value in zip(menu, values)}
    return {"selected": menu[winner]["id"], "status": method, "scores": scores}


class GroundedSelector:
    def __init__(self, method, snapshot=None, encoder=None):
        self.method = method
        self.snapshot = snapshot or default_snapshot()
        self.encoder = encoder
        self.unavailable = None

    def __call__(self, question, menu, source_ids):
        preferred = menu[0]
        valid = [item for item in menu if item["kind"] == preferred["kind"] and item["source_ids"] == source_ids]
        if len(valid) < 2 or self.method == "fixed":
            return rank(question, [preferred], "fixed")
        if self.encoder is None and self.unavailable is None:
            try:
                self.encoder = Encoder(self.snapshot)
            except (ImportError, OSError, RuntimeError, ValueError) as error:
                self.unavailable = type(error).__name__
        if self.encoder is None:
            return {**rank(question, [preferred], "fixed"), "status": "encoder_unavailable", "reason": self.unavailable}
        return rank(question, valid, self.method, self.encoder)
