# nba-dfs-devkit

The master copy of the files that `nba-dfs-optimizer`, `bigdataball-data` and `nba-dfs-stats-lab` share: Claude Code settings, hooks and skills, the working agreement, CI and the Claude reviewer workflow, the PR template, and git config files. (Spec R-1, §3.1–3.2, §5.1.)

Nothing reads from this repo at runtime. Each repo carries complete copies, so a cloud session bound to one repo has everything it needs. Each repo's `.shared-manifest.json` records the devkit commit and a sha256 per file, and its CI runs `.claude/check_shared.py`, which fails with "shared file changed: edit it in nba-dfs-devkit and run sync.py" if a copy was edited in place.

## What's shared

| Path (in each repo) | What it is |
|---|---|
| `.claude/settings.json` | Permissions (cloud allowlist, merge commands ask first), worktree base, both hooks, built-in `/ship` and `/steward` hidden from Claude |
| `.claude/hooks/session-start.sh` | Cloud sessions only: modern uv from PyPI, Python pin with 3.13 fallback, `uv sync` |
| `.claude/hooks/pr-review-posture.sh` | Cloud sessions only: `@claude` review mentions are for the reviewer Action |
| `.claude/check_shared.py` | Verifies the shared files against the manifest (run by CI) |
| `.claude/WORKFLOW.md` | The working agreement; imported by every `CLAUDE.md` |
| `.claude/skills/{improve,acquire-codebase-knowledge,codebase-doc-refresh,gh,jship}/` | Skills; `/jship <spec>` runs the workflow |
| `.github/workflows/ci.yml` | `uv sync --locked`, shared-file check, ruff, pytest on 3.13 and 3.14 |
| `.github/workflows/claude-auto-pr-once.yml` | Claude reviewer: on PR open, `@claude full review`, other `@claude` comments |
| `.github/pull_request_template.md` | Summary · Spec · Test evidence · Deviations · Data check |
| `.gitattributes` | LF everywhere, CSVs byte-exact, Windows scripts CRLF |
| `.worktreeinclude` | Untracked files copied into Claude Code worktrees |
| `.gitignore` (block between `# >>> shared` and `# <<< shared`) | from `shared/gitignore.shared`; the rest of each `.gitignore` is the repo's |

## Changing a shared file

1. Edit it here under `shared/`, and commit the devkit (sync refuses to run on uncommitted changes).
2. `python sync.py` (all three repos) or `python sync.py ../nba-dfs-optimizer` (one).
3. In each repo: review `git status`, run `uv run pytest -q`, and commit (or open a PR).

Locally, open a session in `C:\Users\jrank\Dev` so all four repos are visible. In the cloud, attach the devkit and the affected repos to one session.

`python sync.py --check` changes nothing and reports any repo whose copies or manifest differ from the devkit.

Notes:
- Shared files carry a `Managed by nba-dfs-devkit` header (`#` or `<!-- -->`; after the front matter in `SKILL.md`). JSON can't hold comments, and vendored skill assets are left as published; the manifest covers both.
- Hooks are staged with git mode 100755.
- ruff is pinned at 0.15.18 in every repo's dev group; upgrade it here deliberately, for all three at once.
