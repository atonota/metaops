#!/usr/bin/env python3
"""Installs the pinned Plane release on its own server.

Plane is not copied into this repository. The tool downloads the two official
install files of the pinned release and checks them against the checksums in
surum.json. Every image is pinned by digest in the same file.

The DevOps owner runs this on the Plane server. Agents do not run it against a
server (rule CD-5).

Steps:
  1. Refuse an address that is open to the internet.
  2. Download the two official files. Stop if a checksum differs.
  3. Write the settings file. Secrets are random and are kept on later runs.
  4. Pull the images. The running stack is untouched until this succeeds.
  5. Start the stack and wait until Plane answers.
  6. Record the release as installed.

The tool never stops or removes the stack and never deletes data.

Exit code 0: the pinned release runs and answers.
Exit code 2: the install did not finish. A person must look.

Usage: python3 -I sunucu/plane/kur_plane.py --bind <private address> [--port 8791] [--workdir /opt/plane]
"""
import argparse
import hashlib
import ipaddress
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OFFICIAL_FILES = ("docker-compose.yml", "variables.env")
SECRET_KEYS = ("POSTGRES_PASSWORD", "RABBITMQ_PASSWORD", "SECRET_KEY", "LIVE_SERVER_SECRET_KEY",
               "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")
SETTING = re.compile(r"^([A-Z_0-9]+)=(.*)$")
# Plane's own scheduler. Agentix runs no scheduled jobs, so this service never starts.
# A profile keeps it out of "docker compose up" unless someone names that profile.
OFF_SERVICES = ("beat-worker",)
# Celery starts one process per CPU. Two processes are enough for the Agentix load.
WORKER_COMMAND = ('["sh", "-c", "python manage.py wait_for_db && python manage.py wait_for_migrations'
                  ' && exec celery -A plane worker -l info --concurrency=2"]')


def is_private(bind):
    try:
        address = ipaddress.ip_address(bind)
    except ValueError:
        return False
    return not (address.is_unspecified or address.is_global or address.is_multicast)


def read_settings(text):
    found = {}
    for line in text.splitlines():
        match = SETTING.match(line)
        if match:
            found[match.group(1)] = match.group(2)
    return found


def fill_env(template, existing, fixed, make_secret):
    """Returns the settings text. Fixed values win, then earlier values, then the template."""
    lines = []
    for line in template.splitlines():
        match = SETTING.match(line)
        if match:
            key = match.group(1)
            if key in fixed:
                value = fixed[key]
            elif existing.get(key):
                value = existing[key]
            elif key in SECRET_KEYS:
                value = make_secret(24)
            else:
                value = match.group(2)
            line = "%s=%s" % (key, value)
        lines.append(line)
    return "\n".join(lines) + "\n"


def override(images, bind, port):
    """Returns our own compose file: image digests and the single listening address."""
    lines = ["# Written by kur_plane.py from surum.json. Do not edit by hand.", "services:"]
    for service in sorted(set(images) | {"proxy"}):
        lines.append("  %s:" % service)
        if service in images:
            lines.append('    image: "%s"' % images[service])
        if service == "worker":
            lines.append("    command: " + WORKER_COMMAND)
        if service in OFF_SERVICES:
            lines.append('    profiles: ["zamanlayici"]')
        if service == "proxy":
            lines.append("    ports: !override")
            lines.append('      - "%s:%d:80"' % (bind, port))
    return "\n".join(lines) + "\n"


def write_private(path, text):
    handle = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        stream.write(text)
    os.chmod(path + ".tmp", 0o600)
    os.replace(path + ".tmp", path)


def answers(fetch, url):
    status, body = fetch(url)
    if status != 200:
        return False
    try:
        answer = json.loads(body)
    except ValueError:
        return False
    return isinstance(answer, dict) and isinstance(answer.get("instance"), dict)


def install(pins, *, run, fetch, sleep, workdir, bind="127.0.0.1", port=8791, project="mo-plane",
            make_secret=secrets.token_hex, attempts=60, say=print):
    release = pins["release"]
    if not is_private(bind):
        say("Bu adres internete açık ya da geçersiz: %s. Özel ağ adresi verin." % bind)
        return 2

    official = {}
    for name in OFFICIAL_FILES:
        status, data = fetch(pins["source"].format(release=release, name=name))
        if status != 200 or hashlib.sha256(data).hexdigest() != pins["files"][name]:
            say("Resmî dosya beklenen özetle gelmedi: %s. Hiçbir şey kurulmadı." % name)
            return 2
        official[name] = data

    os.makedirs(workdir, mode=0o700, exist_ok=True)
    for name, data in official.items():
        with open(os.path.join(workdir, name), "wb") as handle:
            handle.write(data)
    env_path = os.path.join(workdir, "plane.secret.env")
    existing = {}
    if os.path.exists(env_path):
        with open(env_path, encoding="utf-8") as handle:
            existing = read_settings(handle.read())
    fixed = {"APP_RELEASE": release, "LISTEN_HTTP_PORT": str(port), "APP_DOMAIN": "%s:%d" % (bind, port)}
    write_private(env_path, fill_env(official["variables.env"].decode("utf-8"), existing, fixed, make_secret))
    with open(os.path.join(workdir, "ek.yaml"), "w", encoding="utf-8") as handle:
        handle.write(override(pins["images"], bind, port))

    compose = ["docker", "compose", "-p", project, "--project-directory", workdir, "--env-file", env_path,
               "-f", os.path.join(workdir, "docker-compose.yml"), "-f", os.path.join(workdir, "ek.yaml")]
    code, _ = run(compose + ["pull", "--quiet"])
    if code != 0:
        say("İmajlar indirilemedi. Çalışan yığına dokunulmadı.")
        return 2
    code, _ = run(compose + ["up", "-d"])
    for _ in range(attempts if code == 0 else 0):
        if answers(fetch, "http://%s:%d/api/instances/" % (bind, port)):
            with open(os.path.join(workdir, ".kurulu-surum"), "w", encoding="utf-8") as handle:
                handle.write(release + "\n")
            say("Plane çalışıyor: %s" % release)
            return 0
        sleep(5)
    say("Plane yanıt vermedi: %s. Yığın ve veri silinmedi. Bir kişinin bakması gerekir." % release)
    return 2


def run_command(args, env=None):
    done = subprocess.run(args, env=dict(os.environ, **(env or {})), check=False)
    return done.returncode, ""


def fetch_url(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as answer:
            return answer.status, answer.read()
    except urllib.error.HTTPError as error:
        return error.code, b""
    except (OSError, ValueError):
        return 0, b""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bind", required=True, help="Private address Plane listens on, e.g. the private network address.")
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--workdir", default="/opt/plane")
    parser.add_argument("--project", default="mo-plane", help="Compose project name.")
    options = parser.parse_args(argv)
    with open(os.path.join(HERE, "surum.json"), encoding="utf-8") as handle:
        pins = json.load(handle)
    return install(pins, run=run_command, fetch=fetch_url, sleep=time.sleep, workdir=options.workdir,
                   bind=options.bind, port=options.port, project=options.project)


if __name__ == "__main__":
    sys.exit(main())
