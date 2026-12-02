#!/usr/bin/env python3
"""Route a new run using the Codex 02 subscription check."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def run(probe, codex, opus):
    state = probe("02").get("state")
    if state == "available":
        return codex()
    if state in {"subscription_wait", "handoff_margin"}:
        return opus()
    print("Codex 02 kota durumu okunamadı.", file=sys.stderr)
    return 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", required=True, type=Path)
    parser.add_argument("--codex", required=True, type=Path)
    parser.add_argument("--account-02-dir", required=True, type=Path)
    parser.add_argument("--opus-runner", required=True, type=Path)
    parser.add_argument("args", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    args = options.args[1:] if options.args[:1] == ["--"] else options.args

    def probe(account):
        try:
            checked = subprocess.run(
                [sys.executable, "-B", str(options.probe), "--account", account],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                check=True,
                timeout=35,
            )
            result = json.loads(checked.stdout)
            if isinstance(result, dict) and result.get("account") == account:
                return result
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
        return {"state": "unknown"}

    def codex():
        env = os.environ.copy()
        for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN"):
            env.pop(name, None)
        env["CODEX_HOME"] = str(options.account_02_dir)
        os.execve(options.codex, [str(options.codex), *args], env)

    def opus():
        os.execv(options.opus_runner, [str(options.opus_runner), *args])

    return run(probe, codex, opus)


if __name__ == "__main__":
    sys.exit(main())
