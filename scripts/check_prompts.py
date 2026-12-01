"""CI repo rule: prompts live in agent/prompts/*.md, never inline in Python code.

Scans every .py file under agent/ and rag/ with the `ast` module and fails on a string literal
that looks like an inline prompt (docstrings, bare string statements and regex patterns are
ignored):

  1. it contains a typical prompt opener ("You are", "Your task", "Respond only", "Return JSON",
     "As an AI") and is at least 40 characters long, or
  2. it is passed straight to SystemMessage(...) / HumanMessage(...), or used as the "content" of
     a {"role": "system"|"user", ...} dict, and is at least 40 characters long, or
  3. it is very long free text (>= 400 characters with at least 60 spaces), which is almost
     always an instruction block.

It is a heuristic on purpose: simple to read, no false alarms on the current repo. If a real
need for a long literal appears, move it into a data file instead of weakening this check.

    python scripts/check_prompts.py
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN_DIRS = ["agent", "rag"]
MIN_PROMPT_LEN = 40
LONG_TEXT_LEN = 400
OPENERS = re.compile(r"\b(you are|your task|respond only|return json|as an ai)\b", re.I)
MESSAGE_CLASSES = {"SystemMessage", "HumanMessage"}
# Regex patterns (e.g. injection detectors in agent/guards.py) may contain "you are": not prompts.
REGEX_HINT = re.compile(r"\\[bswd]|\(\?")


def docstring_ids(tree: ast.AST) -> set[int]:
    """ids of string constants that are docstrings or bare string statements (= comments)."""
    ids = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(body, list):
            continue
        for stmt in body:
            if (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                    and isinstance(stmt.value.value, str)):
                ids.add(id(stmt.value))
    return ids


def message_literal_ids(tree: ast.AST) -> set[int]:
    """ids of string literals passed as message content (rule 2)."""
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if name in MESSAGE_CLASSES:
                args = list(node.args) + [k.value for k in node.keywords if k.arg == "content"]
                ids.update(id(a) for a in args if isinstance(a, ast.Constant))
        if isinstance(node, ast.Dict):
            keys = [k.value for k in node.keys if isinstance(k, ast.Constant)]
            if "role" in keys:
                for k, v in zip(node.keys, node.values, strict=True):
                    if isinstance(k, ast.Constant) and k.value == "content" \
                            and isinstance(v, ast.Constant):
                        ids.add(id(v))
    return ids


def check_file(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    skip = docstring_ids(tree)
    messages = message_literal_ids(tree)
    rel = path.relative_to(ROOT).as_posix()
    problems = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)) or id(node) in skip:
            continue
        text = node.value
        if REGEX_HINT.search(text):
            continue
        reason = None
        if len(text) >= MIN_PROMPT_LEN and OPENERS.search(text):
            reason = "prompt-like text"
        elif len(text) >= MIN_PROMPT_LEN and id(node) in messages:
            reason = "literal message content"
        elif len(text) >= LONG_TEXT_LEN and text.count(" ") >= 60:
            reason = "long inline text"
        if reason:
            problems.append(f"{rel}:{node.lineno}: {reason}: {text[:60]!r}...")
    return problems


def main() -> int:
    problems = []
    files = [p for d in SCAN_DIRS for p in sorted((ROOT / d).rglob("*.py"))
             if "__pycache__" not in p.parts]
    for f in files:
        problems.extend(check_file(f))
    if problems:
        print("Inline prompts found (move them to agent/prompts/*.md):")
        for p in problems:
            print("  " + p)
        return 1
    print(f"no inline prompts ({len(files)} files scanned)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
