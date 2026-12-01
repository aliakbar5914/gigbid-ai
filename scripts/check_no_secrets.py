"""CI repo rule: fail if the repository contains something that looks like a real secret.

Checks (all simple regex heuristics, no network):
  * a `.env` file is part of the repo (tracked by git, or present and not git-ignored)
  * AWS access key ids (AKIA...), OpenAI/Anthropic style `sk-...` keys
  * GitHub tokens (`ghp_...`, `github_pat_...`)
  * PEM private key headers
  * a long base64-ish value assigned to a name ending in KEY / SECRET / TOKEN / PASSWORD
    (placeholders such as `replace_me` or `dev-token` are allowed)

Which files: `git ls-files` when the folder is a git repo (= tracked files). Otherwise every file
under the repo root except the usual ignored folders (.venv, node_modules, dist, data/processed).

    python scripts/check_no_secrets.py
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THIS_FILE = Path(__file__).resolve()

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
             ".ruff_cache", "dist", "playwright-report", "test-results"}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".npy", ".sqlite", ".db",
                 ".pyc", ".woff", ".woff2", ".ttf", ".zip", ".gz", ".onnx", ".bin"}
MAX_BYTES = 2_000_000

PATTERNS = {
    "AWS access key id": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "sk- style API key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "GitHub token": re.compile(
        r"\b(?:ghp|gho|ghs|ghu)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{20,}"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}
# NAME_KEY = "value" / NAME_SECRET: value / "api_token": "value"
ASSIGNMENT = re.compile(
    r"""(?i)\b([A-Z0-9_]*(?:KEY|SECRET|TOKEN|PASSWORD))["']?\s*[:=]\s*["']?([A-Za-z0-9+/=_\-.]{20,})"""
)
PLACEHOLDER_WORDS = ("replace", "change", "example", "placeholder", "your", "dummy", "fake",
                     "dev-token", "test", "xxx", "redacted", "sample")


def repo_files() -> tuple[list[Path], bool]:
    """Return (files, from_git)."""
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
                             check=True).stdout
        if out.strip():
            return [ROOT / line for line in out.splitlines()], True
    except (OSError, subprocess.CalledProcessError):
        pass
    files = []
    for p in ROOT.rglob("*"):
        rel = p.relative_to(ROOT)
        if not p.is_file() or SKIP_DIRS & set(rel.parts) or rel.parts[0].endswith(".egg-info"):
            continue
        if rel.as_posix().startswith("data/processed/") and p.suffix != ".json":
            continue  # git-ignored generated data (only the committed .json inputs are tracked)
        files.append(p)
    return files, False


def env_file_problem(files: list[Path], from_git: bool) -> str | None:
    if any(f.name == ".env" for f in files):
        gitignore = ROOT / ".gitignore"
        ignored = gitignore.exists() and ".env" in (
            line.strip() for line in gitignore.read_text().splitlines())
        if from_git or not ignored:  # tracked by git, or would be committed by `git add .`
            return ".env is in the repository (it must stay local and be listed in .gitignore)"
    return None


def looks_like_secret(value: str) -> bool:
    low = value.lower()
    if any(word in low for word in PLACEHOLDER_WORDS):
        return False
    # base64-ish: needs letters AND digits, not just a word or a path-like name
    return bool(re.search(r"[A-Za-z]", value) and re.search(r"\d", value))


def scan(path: Path) -> list[str]:
    if path.suffix.lower() in SKIP_SUFFIXES or path.resolve() == THIS_FILE:
        return []
    try:
        if path.stat().st_size > MAX_BYTES:
            return []
        data = path.read_bytes()
    except OSError:
        return []
    if b"\0" in data:
        return []  # binary file
    text = data.decode("utf-8", errors="ignore")
    rel = path.relative_to(ROOT).as_posix()
    hits = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for label, pattern in PATTERNS.items():
            if pattern.search(line):
                hits.append(f"{rel}:{lineno}: {label}")
        for match in ASSIGNMENT.finditer(line):
            if looks_like_secret(match.group(2)):
                hits.append(f"{rel}:{lineno}: long value assigned to {match.group(1)}")
    return hits


def main() -> int:
    files, from_git = repo_files()
    problems = []
    env_problem = env_file_problem(files, from_git)
    if env_problem:
        problems.append(env_problem)
    for f in files:
        if f.name == ".env":
            continue  # already reported above; never print its content
        problems.extend(scan(f))
    if problems:
        print("Possible secrets found:")
        for p in problems:
            print("  " + p)
        return 1
    print(f"no secrets found ({len(files)} files scanned)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
