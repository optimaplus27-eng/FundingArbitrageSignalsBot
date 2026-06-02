#!/usr/bin/env python3
"""Validate codebase against CODE_RULES.md."""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "CODE_RULES.md"
SRC = ROOT / "src"

BLOCKING_IN_ASYNC = frozenset({
    "requests.get",
    "requests.post",
    "urllib.request.urlopen",
    "time.sleep",
    "input",
})


def _load_rules_text() -> str:
    if not RULES.is_file():
        msg = f"Missing {RULES}"
        raise FileNotFoundError(msg)
    return RULES.read_text(encoding="utf-8")


def _check_pnl_signature(tree: ast.AST, path: Path) -> list[str]:
    errors: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef) or node.name != "calculate_pnl":
            continue
        args = [a.arg for a in node.args.args]
        expected = ["amount", "d1", "d2"]
        if args != expected:
            errors.append(
                f"{path}: calculate_pnl must be (amount, d1, d2), got {args}",
            )
    return errors


def _public_funcs_missing_returns(tree: ast.Module, path: Path) -> list[str]:
    errors: list[str] = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name.startswith("_"):
            continue
        if node.returns is None and node.name != "__init__":
            errors.append(f"{path}: public function '{node.name}' lacks return annotation")
    return errors


def _blocking_in_async(tree: ast.AST, path: Path) -> list[str]:
    errors: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.AsyncFunctionDef):
            continue
        for child in ast.walk(node):
            if not isinstance(child, ast.Call):
                continue
            func = child.func
            name = ""
            if isinstance(func, ast.Attribute):
                name = f"{ast.unparse(func.value)}.{func.attr}"
            elif isinstance(func, ast.Name):
                name = func.id
            if name in BLOCKING_IN_ASYNC or name == "sleep":
                errors.append(f"{path}: blocking call '{name}' in async function")
    return errors


def validate_src() -> list[str]:
    errors: list[str] = []
    if not SRC.is_dir():
        return [f"Missing src directory: {SRC}"]
    for py in SRC.rglob("*.py"):
        if py.name == "__init__.py":
            continue
        tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        errors.extend(_check_pnl_signature(tree, py))
        errors.extend(_public_funcs_missing_returns(tree, py))
        errors.extend(_blocking_in_async(tree, py))
    return errors


def validate_rules_file() -> list[str]:
    text = _load_rules_text()
    errors: list[str] = []
    required = ["netProfit", "trade_amount_per_leg", "spread_fund"]
    for token in required:
        if token not in text:
            errors.append(f"CODE_RULES.md missing required token: {token}")
    if not re.search(r"pnl_pct", text):
        errors.append("CODE_RULES.md missing pnl_pct definition")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ci-mode", action="store_true")
    args = parser.parse_args()
    all_errors: list[str] = []
    try:
        all_errors.extend(validate_rules_file())
        all_errors.extend(validate_src())
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 1
    if all_errors:
        for err in all_errors:
            print(f"ERROR: {err}", file=sys.stderr)
        if args.ci_mode:
            return 1
        return 0
    print("validate_rules: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())