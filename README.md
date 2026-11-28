# git-diff-tokens

**Know if your `git diff` or Pull Request will blow up an LLM's context window before you paste it into Claude Code, Cursor, or an AI code-review bot.**

[![GitHub Action](https://img.shields.io/badge/GitHub%20Action-v1-2563EB.svg)](#github-action-usage)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-0-047857.svg)](#quick-start)

`git-diff-tokens` is a **zero-dependency** Python CLI and GitHub Action that breaks down any unified diff by file, estimates token usage, shows utilization across **128k / 200k / 1M** context windows, and optionally enforces a PR token budget in CI.

## Quick Start

```bash
# Pipe any git diff directly
git diff | python3 git_diff_tokens.py --stdin

# Check staged changes before committing
python3 git_diff_tokens.py --staged

# Or install as a CLI
pip install git+https://github.com/tapiwamakandigona/git-diff-tokens.git
git-diff-tokens --base origin/main --max-tokens 25000
```

Example output:

```text
FILE                +ADD    -DEL    TOKENS
------------------------------------------
src/engine.py       +142     -38     1,840
tests/test_api.py    +64      -9       612
README.md            +18      -4       205
------------------------------------------
TOTAL: 2,657 tokens (+224 / -51 across 3 files)
CONTEXT WINDOW: 128k: 2.08% | 200k: 1.33% | 1M: 0.27%
```

## GitHub Action Usage

```yaml
name: PR Diff Token Budget
on: [pull_request]

jobs:
  diff-tokens:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: tapiwamakandigona/git-diff-tokens@v1
        with:
          max-tokens: 40000
```

## Companion AI Agent DevTools

* [**`context-budget`**](https://github.com/tapiwamakandigona/context-budget) — Lint `CLAUDE.md`, `AGENTS.md`, `.cursorrules`, and `SKILL.md` for token bloat in CI.
* [**`subagent-toolkit`**](https://github.com/tapiwamakandigona/subagent-toolkit) — Minimal single-agent harness powered by one ~1.6k-token protocol file.

## License

MIT — see [LICENSE](LICENSE).
