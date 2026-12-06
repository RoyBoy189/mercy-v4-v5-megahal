"""Hash-checked loading of the vendored files (BUILD_SPEC S20.3, S19.8; PREREG P3.1, P8.5).

The five vendored files are byte copies. Before one is run, its raw bytes are hashed and
the sha256 is compared with its row in parta/vendor/VENDOR_MANIFEST.json. A mismatch raises
InputHashError and nothing is run. The bytes that were hashed are the bytes that are
compiled and executed: the file is not read a second time.

    load("segment")       -> megahal_port/segment.py        (segment, WORD, NONWORD, join)
    load("contracts")     -> mercy_v5_min/contracts.py      (Actor, JsonValue, ...)
    load("events")        -> mercy_v5_min/events.py         (Event, EventLog)
    load("alphabet")      -> identity_prior/alphabet.py     (normalize, SYMBOLS, SIZE)
    load("letter_prior")  -> identity_prior/letter_prior.py (LetterPrior)

Two files import a neighbour:
  - events.py does `from .contracts import ...`. contracts.py is loaded and checked first
    and stands in sys.modules under its package name, so the relative import finds it.
  - letter_prior.py does `from alphabet import ...` (a top-level name). The checked
    alphabet module is placed in sys.modules["alphabet"] only while letter_prior.py runs;
    after that the name is as it was before.
"""

import importlib
import importlib.util
import json
import sys

from parta import errors
from parta import paths

ROOT = paths.HERE  # tests point this at a copy to show that a changed file is refused
MANIFEST = "parta/vendor/VENDOR_MANIFEST.json"
FORMAT = "parta-vendor-manifest-v1"

_NEEDS_FIRST = {"events": "contracts"}        # loaded and checked before the file runs
_TOP_LEVEL_ALIAS = {"letter_prior": "alphabet"}  # in sys.modules only while the file runs
_LOADED = {}   # (root, relative path) -> module; holds only modules this loader checked
_MISSING = object()


def manifest_rows():
    """The rows of `files` in VENDOR_MANIFEST.json, as {relative path: row}, in file order."""
    path = ROOT / MANIFEST
    manifest = json.loads(path.read_bytes().decode("utf-8"))
    if manifest.get("format") != FORMAT:
        raise errors.InputHashError("%s: format is not %s" % (MANIFEST, FORMAT))
    return {row["file"]: row for row in manifest["files"]}


def read_verified(rel):
    """The raw bytes of the vendored file `rel` (a path relative to the folder), after its
    sha256 has been checked against the manifest. Raises InputHashError on a mismatch."""
    row = manifest_rows().get(rel)
    if row is None:
        raise errors.InputHashError("%s is not named in %s" % (rel, MANIFEST))
    data = (ROOT / rel).read_bytes()
    errors.require_sha256(rel, data, row["sha256"])
    return data


def verify_all():
    """Check every vendored file. Returns [{"file", "sha256", "bytes"}] in manifest order."""
    out = []
    for rel in manifest_rows():
        data = read_verified(rel)
        out.append({"file": rel, "sha256": errors.sha256_hex(data), "bytes": len(data)})
    return out


def _rel_of(name):
    for rel in manifest_rows():
        if rel.endswith("/" + name + ".py"):
            return rel
    raise ValueError("not a vendored module: %r" % (name,))


def _restore(key, saved):
    if saved is _MISSING:
        sys.modules.pop(key, None)
    else:
        sys.modules[key] = saved


def load(name):
    """The vendored module `name` ("segment", "contracts", "events", "alphabet" or
    "letter_prior"), checked against the manifest before its first run."""
    rel = _rel_of(name)
    key = (str(ROOT), rel)
    if key in _LOADED:
        return _LOADED[key]
    data = read_verified(rel)
    if name in _NEEDS_FIRST:
        load(_NEEDS_FIRST[name])
    alias = _TOP_LEVEL_ALIAS.get(name)
    alias_module = load(alias) if alias else None

    modname = rel[:-len(".py")].replace("/", ".")
    parent = importlib.import_module(modname.rpartition(".")[0])
    spec = importlib.util.spec_from_file_location(modname, str(ROOT / rel))
    module = importlib.util.module_from_spec(spec)
    code = compile(data, str(ROOT / rel), "exec", dont_inherit=True)

    saved_module = sys.modules.get(modname, _MISSING)
    saved_alias = sys.modules.get(alias, _MISSING) if alias else _MISSING
    sys.modules[modname] = module
    if alias:
        sys.modules[alias] = alias_module
    try:
        exec(code, module.__dict__)
    except BaseException:
        _restore(modname, saved_module)
        raise
    finally:
        if alias:
            _restore(alias, saved_alias)
    setattr(parent, name, module)
    _LOADED[key] = module
    return module
