#!/usr/bin/env python3
"""git-diff-tokens: Zero-dependency CLI & GitHub Action to estimate LLM token counts of git diffs and PRs."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from typing import List, Optional, Sequence

__version__ = "1.0.0"

_WORD_OR_PUNCT_RE = re.compile(r"[A-Za-z0-9_]+|[^\sA-Za-z0-9_]")

# Context window sizes (in tokens) for quick % utilization reporting
CONTEXT_WINDOWS = {
    "128k": 128_000,
    "200k": 200_000,
    "1M": 1_000_000,
}


def estimate_tokens(text: str) -> int:
    """Fast, zero-dependency BPE-calibrated token estimator."""
    if not text:
        return 0
    char_est = len(text) / 4.0
    pieces = _WORD_OR_PUNCT_RE.findall(text)
    piece_est = sum(max(1.0, len(p) / 4.5) for p in pieces)
    return max(1, math.ceil((char_est + piece_est) / 2.0))


@dataclass(frozen=True)
class FileDiffTokens:
    path: str
    added_lines: int
    removed_lines: int
    tokens: int


@dataclass(frozen=True)
class DiffReport:
    files: List[FileDiffTokens]
    total_added: int
    total_removed: int
    total_tokens: int
    max_tokens: Optional[int]
    passed: bool


def parse_unified_diff(diff_text: str) -> List[FileDiffTokens]:
    """Parse a unified git diff into per-file line and token counts."""
    if not diff_text.strip():
        return []

    chunks = re.split(r"(?=^diff --git )", diff_text, flags=re.MULTILINE)
    results: List[FileDiffTokens] = []

    for chunk in chunks:
        if not chunk.strip():
            continue
        m = re.match(r"^diff --git a/(.+?) b/(.+?)$", chunk, flags=re.MULTILINE)
        path = m.group(2) if m else "<unknown>"
        added = 0
        removed = 0
        for line in chunk.splitlines():
            if line.startswith("+++") or line.startswith("---"):
                continue
            if line.startswith("+"):
                added += 1
            elif line.startswith("-"):
                removed += 1
        results.append(
            FileDiffTokens(
                path=path,
                added_lines=added,
                removed_lines=removed,
                tokens=estimate_tokens(chunk),
            )
        )

    results.sort(key=lambda x: x.tokens, reverse=True)
    return results


def evaluate_diff(diff_text: str, max_tokens: Optional[int] = None) -> DiffReport:
    files = parse_unified_diff(diff_text)
    total_added = sum(f.added_lines for f in files)
    total_removed = sum(f.removed_lines for f in files)
    total_tokens = sum(f.tokens for f in files)
    passed = True if max_tokens is None else (total_tokens <= max_tokens)
    return DiffReport(
        files=files,
        total_added=total_added,
        total_removed=total_removed,
        total_tokens=total_tokens,
        max_tokens=max_tokens,
        passed=passed,
    )


def format_table(report: DiffReport, top_n: int = 20) -> str:
    if not report.files:
        return "git-diff-tokens: empty diff (0 tokens).\n"
    shown = report.files[:top_n]
    width = max(len(f.path) for f in shown)
    width = max(width, 4)
    header = f"{'FILE':<{width}}  {'+ADD':>6}  {'-DEL':>6}  {'TOKENS':>8}"
    sep = "-" * len(header)
    rows = [header, sep]
    for f in shown:
        rows.append(f"{f.path:<{width}}  +{f.added_lines:>5}  -{f.removed_lines:>5}  {f.tokens:>8,}")
    if len(report.files) > top_n:
        rows.append(f"... and {len(report.files) - top_n} more file(s)")
    rows.append(sep)
    win_summary = " | ".join(
        f"{name}: {report.total_tokens / size * 100:.2f}%"
        for name, size in CONTEXT_WINDOWS.items()
    )
    rows.append(
        f"TOTAL: {report.total_tokens:,} tokens (+{report.total_added} / -{report.total_removed} across {len(report.files)} files)"
    )
    rows.append(f"CONTEXT WINDOW: {win_summary}")
    if report.max_tokens is not None:
        verdict = "PASS" if report.passed else "FAIL"
        rows.append(f"BUDGET: {report.total_tokens:,} / {report.max_tokens:,} tokens -> {verdict}")
    return "\n".join(rows) + "\n"


def format_markdown(report: DiffReport, top_n: int = 25) -> str:
    verdict = "PASS" if report.passed else "FAIL"
    heading = f"## Diff Token Report ({verdict})" if report.max_tokens is not None else "## Diff Token Report"
    lines = [
        heading,
        "",
        f"**Total:** `{report.total_tokens:,}` est. tokens (`+{report.total_added}` / `-{report.removed_lines if hasattr(report, 'removed_lines') else report.total_removed}`) across `{len(report.files)}` file(s).",
    ]
    if report.max_tokens is not None:
        lines.append(f"**Budget:** `{report.total_tokens:,}` / `{report.max_tokens:,}` tokens.")
    win_parts = " · ".join(
        f"**{name}:** {report.total_tokens / size * 100:.2f}%"
        for name, size in CONTEXT_WINDOWS.items()
    )
    lines.append(f"**Context usage:** {win_parts}")
    lines.append("")
    if not report.files:
        lines.append("_Empty diff._")
        return "\n".join(lines) + "\n"

    lines.extend([
        "| File | +Added | -Removed | Est. Tokens |",
        "| :--- | ---: | ---: | ---: |",
    ])
    for f in report.files[:top_n]:
        lines.append(f"| `{f.path}` | +{f.added_lines:,} | -{f.removed_lines:,} | {f.tokens:,} |")
    if len(report.files) > top_n:
        lines.append(f"| _...{len(report.files) - top_n} more file(s)_ | | | |")
    return "\n".join(lines) + "\n"


def read_git_diff(staged: bool = False, base: Optional[str] = None, head: str = "HEAD") -> str:
    cmd = ["git", "diff"]
    if staged:
        cmd.append("--cached")
    elif base:
        cmd.append(f"{base}...{head}")
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or "git diff failed")
    return p.stdout


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="git-diff-tokens",
        description="Estimate LLM token counts for git diffs, staged changes, or pull requests.",
    )
    parser.add_argument("--staged", action="store_true", help="Inspect staged changes (git diff --cached)")
    parser.add_argument("--base", default=None, help="Base git ref for range diff (e.g. origin/main)")
    parser.add_argument("--head", default="HEAD", help="Head git ref for range diff (default: HEAD)")
    parser.add_argument("--stdin", action="store_true", help="Read unified diff directly from stdin")
    parser.add_argument("--max-tokens", type=int, default=None, help="Fail with exit code 1 if diff exceeds this token budget")
    parser.add_argument("--top", type=int, default=20, help="Maximum number of files to display (default: 20)")
    parser.add_argument("--format", choices=("table", "markdown", "json"), default="table", help="Output format")
    parser.add_argument("--github-summary", action="store_true", help="Append Markdown report to $GITHUB_STEP_SUMMARY if set")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    args = parser.parse_args(argv)
    if args.stdin or (not args.staged and not args.base and not sys.stdin.isatty()):
        diff_text = sys.stdin.read()
    else:
        diff_text = read_git_diff(staged=args.staged, base=args.base, head=args.head)

    report = evaluate_diff(diff_text, max_tokens=args.max_tokens)

    if args.format == "json":
        print(json.dumps(asdict(report), indent=2))
    elif args.format == "markdown":
        print(format_markdown(report, top_n=args.top), end="")
    else:
        print(format_table(report, top_n=args.top), end="")

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if args.github_summary and summary_path:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write(format_markdown(report, top_n=args.top))

    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
