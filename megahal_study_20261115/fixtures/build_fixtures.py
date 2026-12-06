"""Build frozen fixtures from Hutchens' Ruby rewrite.

Reads only files under fixtures/raw/ (hash-recorded in the prereg) and writes
fixtures/keywords.json and fixtures/personality_default.txt. Parsing is textual
and conservative: if a block is not found the build fails rather than guessing.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(lines: list[str], header: str) -> list[str]:
    start = next(i for i, ln in enumerate(lines) if ln.strip().startswith(header))
    out: list[str] = []
    for ln in lines[start + 1:]:
        if ln.strip() == "EOS":
            return out
        out.append(ln.strip())
    raise ValueError(f"unterminated block {header!r}")


def parse_antonyms(text: str) -> list[list[str]]:
    m = re.search(r"ANTONYMS = \[(.*?)\n  \]", text, re.S)
    if not m:
        raise ValueError("ANTONYMS block not found")
    pairs = re.findall(r'\["([^"]*)",\s*"([^"]*)"\]', m.group(1))
    if not pairs:
        raise ValueError("no antonym pairs parsed")
    return [[a, b] for a, b in pairs]


def main() -> None:
    kw_text = (RAW / "keyword.rb").read_text(encoding="utf-8")
    lines = kw_text.splitlines()

    pairs = parse_antonyms(kw_text)
    swap: dict[str, str] = {}
    for a, b in pairs:
        swap[a] = b
        swap[b] = a

    aux = [w for w in block(lines, "AUXILIARY =") if w]
    banned = [w for w in block(lines, "BANNED =") if w]

    if len(set(aux)) != len(aux):
        raise ValueError("duplicate auxiliary entry")
    if len(set(banned)) != len(banned):
        raise ValueError("duplicate banned entry")

    keywords = {
        "source": "kranzky/megahal lib/megahal/keyword.rb",
        "source_sha256": sha256(RAW / "keyword.rb"),
        "antonym_pairs": pairs,
        "swap": dict(sorted(swap.items())),
        "auxiliary": aux,
        "banned": banned,
        "counts": {
            "antonym_pairs": len(pairs),
            "swap_entries": len(swap),
            "auxiliary": len(aux),
            "banned": len(banned),
        },
    }
    (HERE / "keywords.json").write_text(
        json.dumps(keywords, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    # Personality: everything between the add_personality line and the heredoc end.
    p_lines = (RAW / "default_personality.rb").read_text(encoding="utf-8").splitlines()
    start = next(i for i, ln in enumerate(p_lines) if ln.startswith("MegaHAL::add_personality"))
    end = next(i for i in range(start + 1, len(p_lines)) if p_lines[i].strip() == "EOP")
    body = p_lines[start + 1:end]
    body = [ln for ln in body if ln.strip()]
    (HERE / "personality_default.txt").write_text("\n".join(body) + "\n", encoding="utf-8")

    manifest = {
        "keywords": {
            "file": "keywords.json",
            "sha256": sha256(HERE / "keywords.json"),
            **keywords["counts"],
        },
        "personality": {
            "file": "personality_default.txt",
            "sha256": sha256(HERE / "personality_default.txt"),
            "lines": len(body),
            "chars": sum(len(x) for x in body),
        },
    }
    (HERE / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
