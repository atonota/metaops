#!/usr/bin/python3
"""Personal Git authorship policy; never changes source files or existing commits."""
import os
from pathlib import Path
import re
import subprocess
import sys

OWNER_NAME = "karacaismail"
OWNER_EMAIL = "35493655+karacaismail@users.noreply.github.com"
COAUTHOR = re.compile(r"^\s*co-authored-by\s*:\s*(.*)$", re.I)
IDENTITY = re.compile(r"^(.*?)\s*<([^>]+)>")
AI_NAME = re.compile(r"^(?:claude(?: code| (?:opus|sonnet|haiku|fable)(?: .*)?)?|codex|openai codex|github copilot|copilot|gemini|cursor|windsurf)(?:\[bot\])?$", re.I)
AI_EMAILS = {"noreply@anthropic.com", "claude@anthropic.com", "noreply@openai.com", "codex@openai.com", "copilot@github.com"}
AI_GITHUB_EMAIL = re.compile(r"^(?:\d+\+)?(?:claude|codex|copilot)(?:\[bot\])?@users\.noreply\.github\.com$", re.I)


def git(*args, data=None, check=True):
    return subprocess.run(["git", *args], input=data, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=check)


def text(raw):
    return raw.decode("utf-8", "surrogateescape")


def parse_identity(value):
    match = IDENTITY.match(value.strip())
    return (match.group(1).strip(), match.group(2).strip().lower()) if match else ("", "")


def owner(value):
    return parse_identity(value) == (OWNER_NAME, OWNER_EMAIL.lower())


def ai_identity(value):
    name, email = parse_identity(value)
    return bool(email in AI_EMAILS or AI_GITHUB_EMAIL.fullmatch(email) or AI_NAME.fullmatch(name))


def clean_message(raw):
    kept = []
    fence = None
    for line in text(raw).splitlines(keepends=True):
        # Keep fenced code examples and ordinary prose about AI products intact.
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            kept.append(line)
            continue
        if fence is None:
            trailer = COAUTHOR.match(line)
            if trailer and (ai_identity(trailer.group(1)) or owner(trailer.group(1))):
                continue
            if re.match(r"^\s*Claude-Session\s*:\s*https://(?:claude\.ai|claude\.com)/", line, re.I):
                continue
            if re.match(r"^\s*(?:🤖\s*)?Generated (?:with|by)\s+\[?(?:Claude(?: Code)?|Codex|GitHub Copilot)\]?(?:\s*\([^\n]*\))?\s*$", line, re.I):
                continue
        kept.append(line)
    return "".join(kept).encode("utf-8", "surrogateescape")


def require_owner(value, role):
    if not owner(value):
        raise ValueError(f"{role} must be {OWNER_NAME} <{OWNER_EMAIL}>. Fix the repository identity or author override; no commit was rewritten.")


def validate_message(raw):
    # A non-owner co-author is rejected rather than silently erasing human credit.
    fence = None
    for line in text(raw).splitlines():
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence:
            continue
        trailer = COAUTHOR.match(line)
        if trailer and not owner(trailer.group(1)):
            raise ValueError("Non-owner Co-Authored-By attribution is blocked by your personal Git policy.")
    if clean_message(raw) != raw:
        raise ValueError("AI attribution remains in this commit. Clean its message before pushing.")


def check_current_identity():
    for role in ("AUTHOR", "COMMITTER"):
        require_owner(text(git("var", "GIT_" + role + "_IDENT").stdout), role.lower())


def normalize_file(filename):
    path = Path(filename)
    original = path.read_bytes()
    cleaned = clean_message(original)
    validate_message(cleaned)
    if cleaned != original:
        path.write_bytes(cleaned)
        print("[author-guard] Removed automatic AI/duplicate-owner attribution.", file=sys.stderr)


def check_push(data):
    commits = set()
    for line in text(data).splitlines():
        local_ref, local_oid, remote_ref, remote_oid = line.split()
        if not local_oid.strip("0"):
            continue
        resolved = git("rev-parse", "--verify", local_oid + "^{commit}", check=False)
        if resolved.returncode:
            continue  # A tag referring to a blob has no commit authorship.
        args = ["rev-list", text(resolved.stdout).strip()]
        if remote_oid.strip("0") and git("cat-file", "-e", remote_oid + "^{commit}", check=False).returncode == 0:
            args.append("^" + remote_oid)
        # Do not relabel or reject other people's existing, fetched upstream history.
        args += ["--not", "--remotes"]
        commits.update(text(git(*args).stdout).split())
    for oid in sorted(commits):
        raw = git("cat-file", "commit", oid).stdout
        header, message = raw.split(b"\n\n", 1)
        try:
            for role in ("author", "committer"):
                value = next(line[len(role) + 1:] for line in text(header).splitlines() if line.startswith(role + " "))
                require_owner(value, role)
            validate_message(message)
        except ValueError as exc:
            raise ValueError(f"Push blocked at {oid[:12]}: {exc}")


def repository_hook(name):
    location = git("rev-parse", "--git-common-dir", check=False)
    if location.returncode:
        # reference-transaction can run during init before HEAD exists.
        return None
    common = Path(text(location.stdout).strip()).resolve()
    candidate = common / "hooks" / name
    if candidate.exists() and os.access(candidate, os.X_OK):
        if candidate.resolve() != Path(__file__).resolve():
            return candidate
    return None


def main():
    name = Path(sys.argv[0]).name
    args = sys.argv[1:]
    data = sys.stdin.buffer.read() if name == "pre-push" else None
    existing = repository_hook(name)
    if existing:
        result = subprocess.run([str(existing), *args], input=data) if data is not None else subprocess.run([str(existing), *args])
        if result.returncode:
            return result.returncode
    if name in ("pre-commit", "pre-merge-commit", "pre-applypatch"):
        check_current_identity()
    elif name in ("prepare-commit-msg", "commit-msg", "applypatch-msg"):
        check_current_identity()
        normalize_file(args[0])
    elif name == "pre-push":
        check_push(data)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f"[author-guard] {exc}", file=sys.stderr)
        sys.exit(1)
