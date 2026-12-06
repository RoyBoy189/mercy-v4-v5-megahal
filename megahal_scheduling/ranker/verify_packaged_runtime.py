"""Verify exported runtime predictions through the packaged public API."""

import json
from pathlib import Path
import sys


root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from span_ranker import load_parser, respond

def read(name):
    return json.loads((root / name).read_text(encoding="utf-8"))

weights = read("SPAN_RANKER_WEIGHTS_20261118.json")
fixtures = read("DIALOGUE_SPAN_FIXTURES_20261118.json")
results = {
    row["id"]: row for row in read("SPAN_RANKER_RESULTS_20261118.json")["dialogue_cases"]
}
parser = load_parser()
count = 0
for case in fixtures:
    for arm, model in weights.items():
        actual = respond(case["events"], case["question"], model, parser)
        frozen = results[case["id"]]["arms"][arm]
        assert actual["reply"] == frozen["response"], (case["id"], arm)
        assert actual["top_span"] == frozen["top"], (case["id"], arm)
        assert actual["candidates"] == results[case["id"]]["candidate_count"]
        count += 1
print(f"Verified {count} packaged dialogue predictions against the frozen traces.")
