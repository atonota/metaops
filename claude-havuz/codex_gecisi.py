#!/usr/bin/env python3
"""Route a new run using the Codex 02 subscription check."""

import argparse
import os
import re
import runpy
import subprocess
import sys
import tempfile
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
    parser.add_argument("--opus-runner", required=True, type=Path)
    parser.add_argument("--gemini-runner", type=Path)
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

    def opus():
        if options.gemini_runner is None:
            os.execv(options.opus_runner, [str(options.opus_runner), *args])

        # A runner must emit no protocol events before requesting a retry.
        with tempfile.TemporaryFile() as prompt:
            if args[-1:] == ["-"]:
                while chunk := sys.stdin.buffer.read(65536):
                    prompt.write(chunk)
            prompt.seek(0)
            result = subprocess.run(
                [str(options.opus_runner), *args], stdin=prompt, capture_output=True,
            )
            exhausted = result.returncode == 75 and any(
                re.fullmatch(rb"CLAUDE_HAVUZ_HEPSI_DOLU en_erken=[0-9]+", line)
                for line in result.stderr.splitlines()
            )
            if exhausted and not result.stdout:
                prompt.seek(0)
                os.dup2(prompt.fileno(), sys.stdin.fileno())
                os.execv(options.gemini_runner, [str(options.gemini_runner), *args])
            sys.stdout.buffer.write(result.stdout)
            sys.stderr.buffer.write(result.stderr)
            return result.returncode

    return run(probe, codex, opus)


if __name__ == "__main__":
    sys.exit(main())
