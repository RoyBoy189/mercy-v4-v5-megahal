import datetime
import hashlib
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
PREREG = HERE / "PREREG_IDENTITY_PRIOR_STEP1_20261101.md"
OUT = HERE / "PREREG_HASH.json"

digest = hashlib.sha256(PREREG.read_bytes()).hexdigest()
record = {
    "file": PREREG.name,
    "sha256": digest,
    "frozen_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "by": "fable",
}
OUT.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record, indent=2))
