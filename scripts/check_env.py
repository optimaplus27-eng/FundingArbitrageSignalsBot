#!/usr/bin/env python3
"""Check development environment prerequisites."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from dataclasses import dataclass


@dataclass
class CheckResult:
    name: str
    ok: bool
    install_hint: str


def _version_ok() -> CheckResult:
    ok = sys.version_info >= (3, 11)
    hint = "https://www.python.org/downloads/ — install Python 3.11+"
    if not ok:
        hint = f"Current: {sys.version.split()[0]}. " + hint
    return CheckResult("Python >= 3.11", ok, hint)


def _which_ok(name: str, install: str) -> CheckResult:
    path = shutil.which(name)
    return CheckResult(name, path is not None, install)


def run_checks() -> list[CheckResult]:
    return [
        _version_ok(),
        _which_ok("pip", "python -m ensurepip --upgrade"),
        _which_ok("poetry", "pip install poetry"),
        _which_ok("git", "https://git-scm.com/downloads"),
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify dev environment")
    parser.add_argument(
        "--ci-mode",
        action="store_true",
        help="Exit with code 1 if any check fails",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        default=True,
        help="Print install hints (default)",
    )
    args = parser.parse_args()
    results = run_checks()
    failed = [r for r in results if not r.ok]
    for r in results:
        status = "OK" if r.ok else "FAIL"
        print(f"[{status}] {r.name}")
        if not r.ok and (args.interactive or args.ci_mode):
            print(f"       Install: {r.install_hint}")
    if failed:
        if args.ci_mode:
            return 1
        print(f"\n{len(failed)} check(s) failed.")
        return 0
    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())