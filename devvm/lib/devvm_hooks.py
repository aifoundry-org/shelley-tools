"""Shared helpers for the devvm Shelley hooks (new-conversation, status-bar)."""
import json
import os
import subprocess
import sys
from pathlib import Path

DEV = Path.home() / "dev"
TOOL = Path(__file__).resolve().parents[1]
HELPER = TOOL / "bin" / "dev-worktree"


def repos():
    """Map lower-cased name -> name for every git clone in ~/dev/repos."""
    return {p.parent.name.lower(): p.parent.name for p in (DEV / "repos").glob("*/.git")}


def find_repo(cwd):
    """The ~/dev project containing cwd, if any."""
    for name in sorted(repos().values()):
        if any(cwd.is_relative_to(DEV / parent / name) for parent in ("repos", "worktrees")):
            return name


def chained(hook):
    """A pre-existing hook that install.sh --compose moved aside to <hook>.chained.

    Returned resolved, so scripts that locate siblings via dirname "$0" (like
    shelley-tools/hooks) still work.
    """
    path = Path(sys.argv[0]).absolute().parent / f"{hook}.chained"
    if path.exists() and os.access(path, os.X_OK):
        return Path(os.path.realpath(path))


def run_chained(hook, raw, timeout):
    """Run the chained hook; returns (returncode, stdout, stderr) or None if there is none."""
    path = chained(hook)
    if not path:
        return None
    proc = subprocess.run([path], input=raw, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False))
