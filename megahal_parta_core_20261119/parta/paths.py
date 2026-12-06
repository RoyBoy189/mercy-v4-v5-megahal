"""Folder root, local data folder and run folders (BUILD_SPEC S20.1 row `paths`; S3.14, S2).

HERE         the folder: the parent of this package.
LOCAL_ROOT   the local data folder (S2), outside OneDrive. Logs, ledgers and every other
             run output are written only under it (S3.14).
new_run_dir  makes a run folder and refuses one that exists: a run folder is never reused
             (S3.14; PREREG C8.16 "creating a run folder that exists").

Nothing here reads a clock. The caller chooses the name of a run folder.
"""

import os
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
LOCAL_ROOT = Path("C:/Users/roypo/Desktop/IdenityExperiments_local/megahal_parta_core_20261119")


def _norm(path):
    return os.path.normcase(os.path.abspath(os.fspath(path)))


def is_under(path, root):
    """True when `path` is `root` or lies below it (absolute, case-normalised paths)."""
    p, r = _norm(path), _norm(root)
    return p == r or p.startswith(r.rstrip("\\/") + os.sep)


def new_run_dir(name, root=None):
    """Create the run folder `root/name` and return its path.

    `root` defaults to LOCAL_ROOT; it must be LOCAL_ROOT or a folder below it, and it must
    exist. `name` is one path component. A folder that already exists is refused with
    FileExistsError: nothing is created and nothing in it is touched.
    """
    base = LOCAL_ROOT if root is None else Path(root)
    if not is_under(base, LOCAL_ROOT):
        raise ValueError("a run folder must be under the local data folder: %s" % base)
    if (not isinstance(name, str) or name in ("", ".", "..")
            or any(ch in name for ch in '/\\:*?"<>|')):
        raise ValueError("a run folder name must be one path component: %r" % (name,))
    target = base / name
    os.mkdir(target)  # raises FileExistsError when the folder (or a file of that name) exists
    return target
