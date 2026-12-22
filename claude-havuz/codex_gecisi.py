#!/usr/bin/env python3
"""Open Codex 02 when its subscription check says it is available.

When Codex 02 is full, the same run continues on the Claude pool, and the pool
continues on Gemini when every Claude account is full (AJA-7317). The bridge in
codex_kopru.py translates the output for Paperclip's codex_local adapter.
Codex 01 is never probed and never opened.
"""

import argparse
import json
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import codex_kopru  # noqa: E402

# Paperclip's codex_local adapter marks a non-zero exit with this wording as
# provider_quota. It is written only when Claude and Gemini are full too.
QUOTA_MESSAGE = "You've hit your usage limit for Codex 02."


def save_probe(path, result):
    """Write the probe result atomically, like probe.py --output does."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".codex-02-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w") as handle:
            json.dump(result, handle, indent=2)
            handle.write("\n")
        os.replace(temporary, str(path))
    except BaseException:
        try:
            os.remove(temporary)
        except OSError:
            pass
        raise


def doluluk_yenile(output, pool, result, runner=subprocess.run):
    """Refresh durum/doluluk.json through the pool (AJA-6240).

    The probe result is saved to the file the pool reads, then the pool
    rewrites doluluk.json. Any failure is ignored: the Codex run goes on and
    nothing reaches stdout.
    """
    if output is None:
        return
    try:
        save_probe(output, result)
        env = dict(os.environ, CLAUDE_HAVUZ_CODEX_02=str(output))
        runner([str(pool), "--doluluk-yaz"], env=env, stdin=subprocess.DEVNULL,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    except Exception:
        pass


def run(probe, codex, fallback):
    state = probe("02").get("state")
    if state == "available":
        return codex()
    if state in {"subscription_wait", "handoff_margin"}:
        return fallback()
    print("Codex 02 kota durumu okunamadı.", file=sys.stderr)
    return 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", required=True, type=Path)
    parser.add_argument("--pool", type=Path, default=Path(__file__).resolve().with_name("claude"),
                        help="Claude pool script (default: the one next to this file)")
    parser.add_argument("--output", type=Path,
                        help="Codex 02 probe file; when set, every start saves the probe "
                             "result there and refreshes the pool's doluluk.json")
    parser.add_argument("args", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    args = options.args[1:] if options.args[:1] == ["--"] else options.args

    probe_config = runpy.run_path(str(options.probe))
    codex_bin = str(probe_config["CODEX"])
    account_root = str(probe_config["ACCOUNT_ROOTS"]["02"])

    def probe(account):
        result = probe_config["probe"](account)
        if not (isinstance(result, dict) and result.get("account") == account):
            result = {"state": "unknown"}
        doluluk_yenile(options.output, options.pool, result)
        return result

    def codex():
        env = os.environ.copy()
        for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN"):
            env.pop(name, None)
        env["CODEX_HOME"] = account_root
        os.execve(codex_bin, [codex_bin, *args], env)

    def quota_exit():
        print(QUOTA_MESSAGE, file=sys.stderr)
        return 1

    def fallback():
        try:
            code, all_full = codex_kopru.run(str(options.pool), args)
        except codex_kopru.UnsupportedCodexOptions as error:
            print("Codex 02 dolu. Claude havuzu açılamadı: %s" % error, file=sys.stderr)
            return quota_exit()
        return quota_exit() if all_full else code

    return run(probe, codex, fallback)


if __name__ == "__main__":
    sys.exit(main())
