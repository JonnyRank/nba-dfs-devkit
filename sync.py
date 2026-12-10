"""Copy the shared files from nba-dfs-devkit into each NBA DFS repo.

    python sync.py [--check] [repo ...]

With no repos, syncs the three siblings of this folder:
../nba-dfs-optimizer, ../bigdataball-data and ../nba-dfs-stats-lab.

sync (default):
  - copies every file under shared/ into the repo at the same path (LF line
    endings), except gitignore.shared;
  - replaces the block between "# >>> shared" / "# <<< shared" in the repo's
    .gitignore with gitignore.shared (appends it if the markers are missing);
  - stages the hooks with the executable bit (git mode 100755);
  - deletes files a previous sync wrote that are no longer shared;
  - writes .shared-manifest.json: {"devkit_commit": sha, "files": {path: sha256}}.
  The devkit must be committed first, so the manifest names a real commit.
  Then review and commit in each repo.

--check: change nothing; report every repo whose copies or manifest differ
from the devkit. Exit 1 if any do.

Hashing lives in shared/.claude/check_shared.py (the script each repo's CI
runs), so the devkit and the repos always agree on what "unchanged" means.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import stat
import subprocess
import sys
from pathlib import Path

DEVKIT = Path(__file__).resolve().parent
SHARED = DEVKIT / "shared"
DEFAULT_REPOS = ["nba-dfs-optimizer", "bigdataball-data", "nba-dfs-stats-lab"]
GITIGNORE_SOURCE = "gitignore.shared"
EXECUTABLE_DIR = ".claude/hooks/"


def _load_checker():
    sys.dont_write_bytecode = True  # no __pycache__ inside shared/
    spec = importlib.util.spec_from_file_location("check_shared", SHARED / ".claude" / "check_shared.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cs = _load_checker()


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def lf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def gitignore_block() -> str:
    body = lf((SHARED / GITIGNORE_SOURCE).read_bytes()).decode("utf-8")
    if not body.endswith("\n"):
        body += "\n"
    return f"{cs.BLOCK_START}\n{body}{cs.BLOCK_END}\n"


def shared_files() -> dict[str, bytes]:
    """Repo-relative path -> LF content for every file synced as a whole."""
    files = {}
    for path in sorted(SHARED.rglob("*")):
        rel = path.relative_to(SHARED).as_posix()
        if path.is_file() and rel != GITIGNORE_SOURCE and "__pycache__" not in path.parts:
            files[rel] = lf(path.read_bytes())
    return files


def expected_manifest_files() -> dict[str, str]:
    expected = {rel: cs.digest(data) for rel, data in shared_files().items()}
    expected[cs.GITIGNORE] = cs.digest(gitignore_block().encode("utf-8"))
    return dict(sorted(expected.items()))


def merge_gitignore(text: str) -> str:
    text = text.replace("\r\n", "\n")
    block = gitignore_block()
    lines = text.split("\n")
    if cs.BLOCK_START in lines and cs.BLOCK_END in lines[lines.index(cs.BLOCK_START) :]:
        start = lines.index(cs.BLOCK_START)
        end = lines.index(cs.BLOCK_END, start)
        before = "\n".join(lines[:start])
        after = "\n".join(lines[end + 1 :])
        return (before + "\n" if before else "") + block + after
    if text and not text.endswith("\n"):
        text += "\n"
    return text + ("\n" if text else "") + block


def read_manifest(repo: Path) -> dict | None:
    path = repo / cs.MANIFEST
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def devkit_commit() -> str:
    if git(DEVKIT, "status", "--porcelain"):
        sys.exit("devkit has uncommitted changes: commit them first, so the manifest names a real commit")
    return git(DEVKIT, "rev-parse", "HEAD")


def sync(repo: Path, commit: str) -> None:
    files = shared_files()
    old = read_manifest(repo)
    changed = []

    if old:
        for rel in sorted(set(old["files"]) - set(files) - {cs.GITIGNORE}):
            target = repo / rel
            if target.is_file():
                target.unlink()
                changed.append(f"removed {rel}")

    for rel, data in files.items():
        target = repo / rel
        if not target.is_file() or lf(target.read_bytes()) != data:
            changed.append(f"wrote {rel}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if rel.startswith(EXECUTABLE_DIR) and rel.endswith(".sh"):
            target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            git(repo, "add", "--chmod=+x", rel)

    gi = repo / cs.GITIGNORE
    old_gi = gi.read_text(encoding="utf-8") if gi.is_file() else ""
    new_gi = merge_gitignore(old_gi)
    if new_gi != old_gi.replace("\r\n", "\n"):
        changed.append(f"updated {cs.GITIGNORE} shared block")
    gi.write_bytes(new_gi.encode("utf-8"))

    manifest = {"devkit_commit": commit, "files": expected_manifest_files()}
    (repo / cs.MANIFEST).write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))

    print(f"{repo.name}: synced from devkit {commit[:7]}; {len(changed)} change(s)")
    for line in changed:
        print(f"  {line}")
    print(f"  next: review `git -C {repo} status`, run the tests, and commit")


def check(repo: Path) -> list[str]:
    expected = expected_manifest_files()
    problems = []
    for rel, want in expected.items():
        have = cs.file_digest(repo, rel)
        if have is None:
            problems.append(f"missing {rel}")
        elif have != want:
            problems.append(f"differs from devkit: {rel}")
    manifest = read_manifest(repo)
    if manifest is None:
        problems.append(f"{cs.MANIFEST} missing")
    else:
        for rel in sorted(set(manifest["files"]) - set(expected)):
            problems.append(f"no longer shared, still in manifest: {rel}")
        if manifest["files"] != expected and not problems:
            problems.append(f"{cs.MANIFEST} out of date")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sync nba-dfs-devkit shared files into the NBA DFS repos.")
    parser.add_argument("--check", action="store_true", help="report drift without changing anything")
    parser.add_argument("repos", nargs="*", type=Path, help="repo folders (default: the three sibling repos)")
    args = parser.parse_args(argv)

    repos = args.repos or [DEVKIT.parent / name for name in DEFAULT_REPOS]
    for repo in repos:
        if not (repo / ".git").exists():
            sys.exit(f"not a git repo: {repo}")

    if args.check:
        drift = False
        for repo in repos:
            problems = check(repo.resolve())
            print(f"{repo.resolve().name}: {'drift' if problems else 'no drift'}")
            for line in problems:
                print(f"  {line}")
            drift = drift or bool(problems)
        return 1 if drift else 0

    commit = devkit_commit()
    for repo in repos:
        sync(repo.resolve(), commit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
