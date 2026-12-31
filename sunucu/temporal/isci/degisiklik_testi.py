"""Read-only checks on submitted commits. No checkout or execution of PR code."""

import json
import logging
import os
import re
import subprocess
import tomllib
from pathlib import Path

from temporalio import activity

import urun


def kontrol(repo: Path, sha: str) -> dict:
    if (
        not re.fullmatch("[0-9a-f]{40}", sha)
        or repo.is_symlink()
        or not (repo / ".git").is_dir()
    ):
        return {"durum": "not_run", "neden": "checkout"}

    def git(*args):
        return subprocess.run(
            ["git", "--no-replace-objects", *args],
            cwd=repo,
            check=True,
            capture_output=True,
            timeout=10,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        ).stdout

    base = git("merge-base", "refs/remotes/origin/main", sha).decode().strip()
    files = git(
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--name-only",
        "--diff-filter=AMT",
        "-z",
        base,
        sha,
    ).split(b"\0")
    paths = [name.decode() for name in files if name]
    if not paths or len(paths) > 250:
        return {"durum": "not_run", "neden": "scope"}
    failed, skipped, checked = set(), 0, 0
    for path in paths:
        if Path(path).name in {".env", "id_rsa", "id_ed25519"}:
            failed.add("private-file")
        obj = sha + ":" + path
        if (
            git("cat-file", "-t", obj).strip() != b"blob"
            or int(git("cat-file", "-s", obj)) > 1_000_000
        ):
            skipped += 1
            continue
        blob = git("cat-file", "blob", obj)
        if b"\0" in blob:
            skipped += 1
            continue
        if re.search(rb"(?m)^(?:<<<<<<< |>>>>>>> )", blob):
            failed.add("conflict")
        try:
            if path.endswith(".py"):
                compile(blob, path, "exec", dont_inherit=True)
            elif path.endswith(".json"):
                json.loads(blob)
            elif path.endswith(".toml"):
                tomllib.loads(blob.decode())
        except (SyntaxError, ValueError, RecursionError):
            failed.add("syntax")
        checked += 1
    return {
        "durum": "fail" if failed else "partial" if skipped else "pass",
        "taban": base,
        "surum": sha,
        "dosya": checked,
        "atlanan": skipped,
        "hata": sorted(failed),
    }


@activity.defn
def degisiklik_sina(kimlik: str, sha: str) -> dict:
    if (
        os.environ.get("TQ_PLANE_PROJE") != "corecore"
        or urun.depo(kimlik) != "atonota/corecore"
    ):
        raise ValueError("Proje uyuşmuyor.")
    root = Path(os.environ["TQ_CALISMA_KOK"]).resolve()
    repo = root / kimlik.lower() / "corecore"
    if not repo.resolve().is_relative_to(root):
        raise ValueError("Geçersiz çalışma klasörü.")
    try:
        result = kontrol(repo, sha)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        result = {"durum": "not_run", "neden": "git"}
    logging.getLogger(__name__).info("Test %s %s", kimlik, result["durum"])
    return result
