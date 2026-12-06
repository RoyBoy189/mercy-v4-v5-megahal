"""Test code for PREREG C10 (isolation) and P8.6: written for the checks, not part of the
instrument (P0.5). parta/checks.py calls it for c10; scripts/run_checks.py and
scripts/child_determinism.py call `module_records` and `interpreter` to report.

    module_records(names)      the (name, file, path entries, origin) of modules in sys.modules
    interpreter()              the values of P3.6 that P8.6 compares
    interpreter_differs(v)     the names of those values that differ from P3.6 (P8.6)
    startup_from_site(first)   C10.3: the start-up modules that come from site-packages
    later_judged(later, root)  C10.4: each later module with the class that lets it pass
    scan_package(root)         C10.5 parts 1 to 3 (ast over every .py file under parta/,
                               and over every .py file under scripts/ for part 3)
    scan_independence(root)    C10.6 (tests/brute.py and tests/rawindex.py)
    scan_scripts(root)         C10.7 (every file under scripts/ but copy_oracles_0a.py)

Imports: the standard library only. It imports nothing from parta.
"""

import ast
import os
import sys

# PREREG P3.6 and C10.4: the pinned interpreter and its prefix, written out.
PREFIX = "C:\\Users\\roypo\\miniconda3\\envs\\mercy311new"
EXECUTABLE = "C:/Users/roypo/miniconda3/envs/mercy311new/python.exe"
SITE = PREFIX + "\\Lib\\site-packages"
P3_6 = {
    "sys.version": "3.11.13 | packaged by conda-forge | (main, Jun  4 2025, 14:39:58) "
                   "[MSC v.1943 64 bit (AMD64)]",
    "sys.platform": "win32",
    "sys.getwindowsversion()[:3]": [10, 0, 19045],
    "unicodedata.unidata_version": "14.0.0",
    "flags": {"isolated": 1, "dont_write_bytecode": 1, "utf8_mode": 1, "safe_path": True,
              "ignore_environment": 1, "no_user_site": 1, "hash_randomization": 1},
}
FLAGS = tuple(P3_6["flags"])
# P8.6 compares these four (sys.platform and the Windows version are recorded, P4.9.2)
P8_6_KEYS = ("sys.executable", "sys.version", "unicodedata.unidata_version", "flags")

# PREREG P3.7: the frozen list of start-up modules from site-packages
STARTUP_FROM_SITE = ("_distutils_hack", "pywin32_bootstrap", "pywin32_system32")
# PREREG C10.4: two entries that typing puts into sys.modules; classes, not modules
TYPING_ENTRIES = ("typing.io", "typing.re")

# PREREG C10.5 part 1
PACKAGE_STDLIB = ("__future__", "abc", "bisect", "collections", "contextlib", "copy",
                  "dataclasses", "enum", "fractions", "functools", "hashlib", "heapq",
                  "importlib", "io", "itertools", "json", "math", "numbers", "operator", "os",
                  "pathlib", "re", "string", "struct", "sys", "types", "typing", "unicodedata")
CHECKS_ALSO = ("ast", "codecs", "shutil", "subprocess", "tests")      # parta/checks.py only
CHECKS_FILE = "parta/checks.py"
ALPHABET_FILE = "parta/vendor/identity_prior/letter_prior.py"         # `from alphabet import`
# PREREG C10.5 part 2: never imported under parta/ (S1.3, S11.9); with the network modules
# of the standard library
NEVER = ("random", "time", "datetime", "socket", "platform")
NETWORK = ("asyncio", "ftplib", "http", "imaplib", "nntplib", "poplib", "select", "selectors",
           "smtplib", "socketserver", "ssl", "telnetlib", "urllib", "xmlrpc", "webbrowser")
# PREREG C10.6
INDEPENDENT = ("tests/brute.py", "tests/rawindex.py")
INDEPENDENT_MAY = ("parta.symbols", "parta.vendor.load")
# PREREG C10.7
SCRIPT_EXCEPTION = "scripts/copy_oracles_0a.py"


def _norm(path):
    return os.path.normcase(os.path.abspath(os.fspath(path)))


def _under(path, root):
    if not path:
        return False
    p, r = _norm(path), _norm(root)
    return p == r or p.startswith(r.rstrip("\\/") + os.sep)


# ---------------------------------------------------------------------------- module records
def record(name, module):
    """[name, file, path entries, origin] of one entry of sys.modules."""
    file = getattr(module, "__file__", None)
    try:
        path = [str(p) for p in (getattr(module, "__path__", None) or [])]
    except TypeError:
        path = []
    spec = getattr(module, "__spec__", None)
    origin = getattr(spec, "origin", None) if spec is not None else None
    return [name, None if file is None else str(file), path,
            None if origin is None else str(origin)]


def module_records(skip=()):
    """The record of every entry of sys.modules whose name is not in `skip`, sorted."""
    skip = set(skip)
    return sorted(record(name, module) for name, module in list(sys.modules.items())
                  if name not in skip)


def startup_from_site(first):
    """C10.3: the names of the first-statement records (name, file, path entries) whose
    file, or any of whose path entries, lies under site-packages."""
    out = []
    for row in first:
        name, file, path = row[0], row[1], row[2]
        if _under(file, SITE) or any(_under(p, SITE) for p in path):
            out.append(name)
    return sorted(out)


def later_judged(later, root):
    """C10.4: each later record (name, file, path, origin) with the class that lets it pass,
    or "outside" when none does. Returns {name: class}."""
    lib, dlls = PREFIX + "\\Lib", PREFIX + "\\DLLs"
    out = {}
    for name, file, path, origin in later:
        if name in TYPING_ENTRIES and file is None and not path and origin is None:
            kind = "typing entry"
        elif name in sys.builtin_module_names or origin in ("built-in", "frozen"):
            kind = "built-in or frozen"
        elif file and (_under(file, lib) or _under(file, dlls)) and not _under(file, SITE):
            kind = "standard library"
        elif _under(file, root) or any(_under(p, root) for p in path):
            kind = "the folder"
        else:
            kind = "outside"
        out[name] = kind
    return out


# ---------------------------------------------------------------------------- the interpreter
def interpreter():
    """The values of P3.6 in this process (P4.9.2, P8.6)."""
    import unicodedata  # standard library, loaded here only when asked for
    return {
        "sys.executable": sys.executable,
        "sys.version": sys.version,
        "sys.platform": sys.platform,
        "sys.getwindowsversion()[:3]": list(sys.getwindowsversion()[:3]),
        "unicodedata.unidata_version": unicodedata.unidata_version,
        "flags": {name: getattr(sys.flags, name) for name in FLAGS},
    }


def interpreter_differs(values):
    """P8.6: the names of the values of P8_6_KEYS that differ from P3.6. A missing or
    malformed report differs in every value."""
    if not isinstance(values, dict):
        return list(P8_6_KEYS)
    out = []
    exe = values.get("sys.executable")
    if not isinstance(exe, str) or _norm(exe) != _norm(EXECUTABLE):
        out.append("sys.executable")
    for key in P8_6_KEYS[1:]:
        if values.get(key) != P3_6[key]:
            out.append(key)
    return out


# ---------------------------------------------------------------------------- source scans
def _py_files(root, tree):
    base = os.path.join(root, tree)
    out = []
    for folder, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for name in sorted(files):
            if name.endswith(".py"):
                out.append(os.path.relpath(os.path.join(folder, name), root).replace("\\", "/"))
    return sorted(out)


def _tree(root, rel):
    with open(os.path.join(root, rel), "rb") as handle:
        return ast.parse(handle.read().decode("utf-8"), filename=rel)


def _imports(tree):
    """[(line, kind, module, names, level)] of every import statement, anywhere in the file."""
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                out.append((node.lineno, "import", alias.name, [], 0))
        elif isinstance(node, ast.ImportFrom):
            out.append((node.lineno, "from", node.module or "", [a.name for a in node.names],
                        node.level))
    return sorted(out)


def _reads_input(tree):
    """C10.5 part 3: the lines that call `input` or read `sys.stdin` (or import stdin)."""
    out = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "input"):
            out.append(node.lineno)
        elif (isinstance(node, ast.Attribute) and node.attr in ("stdin", "__stdin__")
              and isinstance(node.value, ast.Name) and node.value.id == "sys"):
            out.append(node.lineno)
        elif (isinstance(node, ast.ImportFrom) and node.module == "sys"
              and any(a.name in ("stdin", "__stdin__") for a in node.names)):
            out.append(node.lineno)
    return sorted(out)


def scan_package(root):
    """C10.5. Returns {"files", "part 1", "part 2", "part 3", "bad imports", "never",
    "input or stdin"}; each part is a bool."""
    bad, never, reads = [], [], []
    files = _py_files(root, "parta")
    for rel in files:
        for line, kind, module, names, level in _imports(_tree(root, rel)):
            top = module.split(".")[0]
            if level > 0 or top == "parta":
                continue                     # a module under parta (C10.5 part 1)
            if top in NEVER or top in NETWORK:
                never.append([rel, line, module])
            if top in PACKAGE_STDLIB:
                continue
            if rel == CHECKS_FILE and top in CHECKS_ALSO:
                continue
            if rel == ALPHABET_FILE and kind == "from" and module == "alphabet":
                continue
            bad.append([rel, line, module])
    scripts = _py_files(root, "scripts")
    for rel in files + scripts:
        lines = _reads_input(_tree(root, rel))
        if lines:
            reads.append([rel, lines])
    return {"files": len(files), "scripts scanned for part 3": len(scripts),
            "part 1": not bad, "part 2": not never, "part 3": not reads,
            "bad imports": bad, "never": never, "input or stdin": reads}


def scan_independence(root):
    """C10.6: what tests/brute.py and tests/rawindex.py import from parta, and whether it
    is only parta.symbols and parta.vendor.load. Direct imports are read."""
    found, bad = {}, []
    for rel in INDEPENDENT:
        names = []
        for line, kind, module, imported, level in _imports(_tree(root, rel)):
            if level > 0:
                continue
            if kind == "import":
                if module.split(".")[0] == "parta":
                    names.append(module)
            elif module.split(".")[0] == "parta":
                for name in imported:
                    full = module + "." + name
                    # `from parta.vendor.load import x` imports parta.vendor.load
                    names.append(module if module in INDEPENDENT_MAY else full)
        found[rel] = sorted(set(names))
        bad += [[rel, name] for name in found[rel] if name not in INDEPENDENT_MAY]
    return {"ok": not bad, "imports from parta": found, "not allowed": bad}


def _folder_modules(root):
    """The top-level names that would import from the folder once it is on sys.path."""
    out = set()
    for name in os.listdir(root):
        full = os.path.join(root, name)
        if os.path.isfile(full) and name.endswith(".py"):
            out.add(name[:-3])
        elif os.path.isdir(full) and os.path.isfile(os.path.join(full, "__init__.py")):
            out.add(name)
    return out


def _is_path_insert(node):
    """True for a call sys.path.insert(0, ...)."""
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "insert" and isinstance(node.func.value, ast.Attribute)
            and node.func.value.attr == "path" and isinstance(node.func.value.value, ast.Name)
            and node.func.value.value.id == "sys" and len(node.args) == 2
            and isinstance(node.args[0], ast.Constant) and node.args[0].value == 0)


def scan_scripts(root):
    """C10.7: for every file under scripts/ except copy_oracles_0a.py, the line of its first
    sys.path insert at position 0, the lines of its imports from the folder (anywhere in the
    file) and of its module-level standard-library imports. A file passes when it has an
    insert, every import from the folder comes after the first insert, and every
    module-level standard-library import comes before it."""
    folder = _folder_modules(root)
    rows, bad = {}, []
    for rel in _py_files(root, "scripts"):
        if rel == SCRIPT_EXCEPTION:
            continue
        tree = _tree(root, rel)
        inserts = sorted(node.lineno for node in ast.walk(tree) if _is_path_insert(node))
        first = inserts[0] if inserts else None
        from_folder, top_stdlib = [], []
        for line, kind, module, _names, level in _imports(tree):
            if level == 0 and module.split(".")[0] in folder:
                from_folder.append(line)
        for node in tree.body:
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                mods = [node.module or ""]
            else:
                continue
            if any(m.split(".")[0] not in folder for m in mods):
                top_stdlib.append(node.lineno)
        ok = (first is not None and all(line > first for line in from_folder)
              and all(line < first for line in top_stdlib))
        rows[rel] = {"insert": first, "imports from the folder": from_folder,
                     "module-level standard-library imports": top_stdlib, "ok": ok}
        if not ok:
            bad.append(rel)
    return {"ok": not bad and bool(rows), "files": rows, "failing": bad}
