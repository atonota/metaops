#!/usr/bin/env python3
"""Installs one commit of the server stack and returns to the last good one on failure.

The DevOps owner (or a Jenkins job) runs this on the server, inside a checkout
of the wanted commit. Agents do not run it against a server (rule CD-5).

Steps:
  1. Build the images of the checked out commit. The running stack is untouched.
  2. Start the stack and wait for the container health checks.
  3. Ask the health address. It must answer with this commit.
  4. On success, record the commit as the last good version.
  5. On failure, start the last good version again from its own compose file.

Exit code 0: the new version runs.
Exit code 1: the new version failed and the last good version runs.
Exit code 2: the new version failed and no good version runs. A person must look.

Usage: python3 -I sunucu/kur.py [--env-file sunucu/sunucu.secret.env]
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
COMPOSE = "sunucu/compose.yaml"
PROJECT = "mo-sunucu"


def compose(compose_file):
    return ["docker", "compose", "-p", PROJECT, "-f", compose_file, "--project-directory", HERE]


def answers_with(fetch, url, version):
    status, body = fetch(url)
    if status != 200:
        return False
    try:
        answer = json.loads(body)
    except ValueError:
        return False
    return answer.get("durum") == "ok" and answer.get("surum") == version


def start(version, compose_file, run, env):
    code, _ = run(compose(compose_file) + ["up", "-d", "--wait", "--no-build"], dict(env, SURUM=version))
    return code == 0


def roll_back(previous, run, env, say):
    code, text = run(["git", "show", "%s:%s" % (previous, COMPOSE)])
    if code != 0:
        say("Önceki sürümün compose dosyası okunamadı: %s" % previous)
        return False
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", encoding="utf-8", delete=False) as handle:
        handle.write(text)
    try:
        return start(previous, handle.name, run, env)
    finally:
        os.unlink(handle.name)


def deploy(target, *, run, fetch, sleep, state_path, env=None, attempts=30,
           health_url="http://127.0.0.1:8790/health", say=print):
    env = dict(env or {})
    previous = None
    if os.path.exists(state_path):
        with open(state_path, encoding="utf-8") as handle:
            previous = handle.read().strip() or None
    compose_file = os.path.join(HERE, "compose.yaml")

    code, _ = run(compose(compose_file) + ["build"], dict(env, SURUM=target))
    if code != 0:
        say("İmaj kurulamadı. Çalışan sürüme dokunulmadı.")
        return 1 if previous else 2

    healthy = start(target, compose_file, run, env)
    for _ in range(attempts if healthy else 0):
        if answers_with(fetch, health_url, target):
            with open(state_path, "w", encoding="utf-8") as handle:
                handle.write(target + "\n")
            say("Yeni sürüm çalışıyor: %s" % target)
            return 0
        sleep(2)

    say("Yeni sürüm sağlıklı açılmadı: %s" % target)
    if previous and roll_back(previous, run, env, say):
        say("Önceki sürüme dönüldü: %s" % previous)
        return 1
    say("Çalışan iyi bir sürüm yok. Bir kişinin bakması gerekir.")
    return 2


def run_command(args, env=None):
    done = subprocess.run(args, env=dict(os.environ, **(env or {})), text=True,
                          stdout=subprocess.PIPE if args[0] == "git" else None, check=False)
    return done.returncode, done.stdout or ""


def fetch_url(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as answer:
            return answer.status, answer.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, ""
    except (OSError, ValueError):
        return 0, ""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env-file", default=os.path.join(HERE, "sunucu.secret.env"))
    parser.add_argument("--state", default=os.path.join(HERE, ".kurulu-surum"))
    parser.add_argument("--health-url", default="http://127.0.0.1:8790/health")
    parser.add_argument("--version", help="Version name to install. Default: the checked out commit.")
    options = parser.parse_args(argv)
    code, text = run_command(["git", "-C", HERE, "rev-parse", "HEAD"])
    if code != 0:
        print("Bu klasör bir git kopyası değil.")
        return 2
    return deploy(options.version or text.strip(), run=run_command, fetch=fetch_url, sleep=time.sleep,
                  state_path=options.state, health_url=options.health_url,
                  env={"ENV_DOSYASI": os.path.abspath(options.env_file)})


if __name__ == "__main__":
    sys.exit(main())
