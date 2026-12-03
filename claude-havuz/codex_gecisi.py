#!/usr/bin/env python3
"""Open Codex 02 only when its subscription check says it is available."""

import argparse
import os
import runpy
import sys
from pathlib import Path

# Paperclip's codex_local adapter marks a non-zero exit with this wording as
# provider_quota, so the provider pool can pick the next account.
QUOTA_MESSAGE = "You've hit your usage limit for Codex 02."


def run(probe, codex, quota_exit):
    state = probe("02").get("state")
    if state == "available":
        return codex()
    if state in {"subscription_wait", "handoff_margin"}:
        return quota_exit()
    print("Codex 02 kota durumu okunamadı.", file=sys.stderr)
    return 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", required=True, type=Path)
    parser.add_argument("args", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    args = options.args[1:] if options.args[:1] == ["--"] else options.args

    probe_config = runpy.run_path(str(options.probe))
    codex_bin = str(probe_config["CODEX"])
    account_root = str(probe_config["ACCOUNT_ROOTS"]["02"])

    def probe(account):
        result = probe_config["probe"](account)
        if isinstance(result, dict) and result.get("account") == account:
            return result
        return {"state": "unknown"}

    def codex():
        env = os.environ.copy()
        for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN"):
            env.pop(name, None)
        env["CODEX_HOME"] = account_root
        os.execve(codex_bin, [codex_bin, *args], env)

    def quota_exit():
        print(QUOTA_MESSAGE, file=sys.stderr)
        return 1

    return run(probe, codex, quota_exit)


if __name__ == "__main__":
    sys.exit(main())
