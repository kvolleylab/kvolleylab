#!/usr/bin/env python3
"""Run historical regressions in a disposable, credential-free checkout copy.

The publisher's real checkout and active season pointer are never changed. This
is test isolation, not a sandbox: only trusted repository test commands belong
here. Real source observations and candidate UI checks run separately against
the active season and must not use this helper as live-operation evidence.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


REPOSITORY_DIRS = frozenset({".github", "assets", "config", "data", "docs", "infra",
                           "scripts", "templates", "tests"})
EXCLUDED_DIRS = frozenset({".git", "node_modules", "__pycache__", ".venv", "venv"})
ENV_KEYS = frozenset({"PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "SYSTEMROOT",
                      "KVL_JSDOM_PATH", "KVL_MINIFLARE_MODULE"})
ACTIVE_POINTER = "config/automation/vleague-active.json"


def isolated_environment(source=None):
    """Allow execution/dependency paths; never inherit authentication or CI scope."""
    source = os.environ if source is None else source
    result = {key: value for key, value in source.items() if key in ENV_KEYS}
    result["PYTHONDONTWRITEBYTECODE"] = "1"
    return result


def copy_regression_tree(root, destination):
    root, destination = Path(root).resolve(), Path(destination).resolve()
    if destination == root or destination.is_relative_to(root):
        raise ValueError("REGRESSION_COPY_MUST_BE_OUTSIDE_REPOSITORY")
    destination.mkdir(parents=True, exist_ok=False)
    for current, directories, files in os.walk(root, followlinks=False):
        current = Path(current)
        relative = current.relative_to(root)
        directories[:] = [name for name in directories
                          if name not in EXCLUDED_DIRS and
                          (relative.parts or name in REPOSITORY_DIRS) and
                          (not name.startswith(".") or name == ".github")]
        for name in directories:
            if (current / name).is_symlink():
                raise ValueError("REGRESSION_SYMLINK_NOT_ALLOWED")
        for name in files:
            if name.startswith(".") or name.endswith((".pyc", ".pyo")):
                continue
            source = current / name
            if source.is_symlink():
                raise ValueError("REGRESSION_SYMLINK_NOT_ALLOWED")
            target = destination / relative / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    # No environment override can disable the production gate. Only this
    # temporary copy selects the legacy package to exercise historical fixtures.
    (destination / ACTIVE_POINTER).unlink(missing_ok=True)
    (destination / "config/automation/vleague-active-public.json").unlink(missing_ok=True)


def run_regression(command, *, root=None, environment=None, runner=subprocess.run):
    if not command or any(not isinstance(part, str) or not part for part in command):
        raise ValueError("REGRESSION_COMMAND_REQUIRED")
    root = Path(root or Path(__file__).resolve().parents[1]).resolve()
    with TemporaryDirectory(prefix="kvl-historical-regression-") as temporary:
        copy = Path(temporary) / "repo"
        copy_regression_tree(root, copy)
        result = runner(command, cwd=copy, env=isolated_environment(environment), check=False)
        return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    try:
        return run_regression(command)
    except (OSError, ValueError):
        print("HISTORICAL_REGRESSION_SETUP_FAILED", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
