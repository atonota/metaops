#!/usr/bin/env python3
"""Tests of plane/kur_plane.py. No Docker, no network: commands and answers are faked.

Run: python3 -I -B -m unittest discover -s sunucu/tests
"""
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plane"))
import kur_plane  # noqa: E402

COMPOSE = b"services:\n  web: {}\n  proxy: {}\n"
TEMPLATE = (b"APP_RELEASE=stable\nAPP_DOMAIN=localhost\nLISTEN_HTTP_PORT=80\nWEB_URL=http://${APP_DOMAIN}\n"
            b"POSTGRES_PASSWORD=plane\nRABBITMQ_PASSWORD=plane\nSECRET_KEY=known-default\n"
            b"LIVE_SERVER_SECRET_KEY=known-default\nAWS_ACCESS_KEY_ID=\nAWS_SECRET_ACCESS_KEY=\n"
            b"GUNICORN_WORKERS=1\n")
DIGEST = "sha256:" + "c" * 64


def pins(compose=COMPOSE, template=TEMPLATE):
    return {
        "release": "v9.9.9",
        "source": "https://example.invalid/{release}/{name}",
        "files": {
            "docker-compose.yml": hashlib.sha256(compose).hexdigest(),
            "variables.env": hashlib.sha256(template).hexdigest(),
        },
        "images": {"web": "example/web@" + DIGEST, "proxy": "example/proxy@" + DIGEST},
    }


def healthy():
    return 200, json.dumps({"instance": {"edition": "PLANE_COMMUNITY"}, "config": {}}).encode()


class Fake:
    """Records every command. Serves the two official files and the health answers."""

    def __init__(self, health=None, failing=(), compose=COMPOSE, template=TEMPLATE):
        self.commands = []
        self.health = list(health or [healthy()])
        self.failing = failing
        self.files = {"docker-compose.yml": compose, "variables.env": template}
        self.counter = 0

    def run(self, args, env=None):
        self.commands.append(list(args))
        return (1 if any(word in args for word in self.failing) else 0), ""

    def fetch(self, url):
        for name, data in self.files.items():
            if url.endswith("/" + name):
                return 200, data
        return self.health.pop(0) if len(self.health) > 1 else self.health[0]

    def secret(self, size):
        self.counter += 1
        return "secret%02d" % self.counter + "x" * size

    def words(self):
        return [word for command in self.commands for word in command]


def read_env(path):
    with open(path, encoding="utf-8") as handle:
        return dict(line.rstrip("\n").split("=", 1) for line in handle if re.match(r"^[A-Z_0-9]+=", line))


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.work = os.path.join(self.folder.name, "plane")

    def install(self, fake, pinned=None, **options):
        self.said = []
        return kur_plane.install(pinned or pins(), run=fake.run, fetch=fake.fetch, sleep=lambda _: None,
                                 workdir=self.work, make_secret=fake.secret, say=self.said.append,
                                 attempts=3, **options)

    def test_healthy_install_records_the_release(self):
        fake = Fake()
        self.assertEqual(self.install(fake), 0)
        with open(os.path.join(self.work, ".kurulu-surum"), encoding="utf-8") as handle:
            self.assertEqual(handle.read().strip(), "v9.9.9")
        self.assertIn("pull", fake.words())
        self.assertIn("up", fake.words())

    def test_changed_official_file_stops_before_anything_is_written_or_run(self):
        fake = Fake(compose=COMPOSE + b"  extra: {}\n")
        self.assertEqual(self.install(fake, pinned=pins()), 2)
        self.assertEqual(fake.commands, [])
        self.assertFalse(os.path.exists(os.path.join(self.work, "docker-compose.yml")))
        self.assertFalse(os.path.exists(os.path.join(self.work, "plane.secret.env")))

    def test_secrets_are_generated_and_never_the_known_defaults(self):
        self.install(Fake())
        env = read_env(os.path.join(self.work, "plane.secret.env"))
        for key in kur_plane.SECRET_KEYS:
            self.assertTrue(env[key].startswith("secret"), key)
        self.assertEqual(len({env[key] for key in kur_plane.SECRET_KEYS}), len(kur_plane.SECRET_KEYS))

    def test_secret_file_is_readable_only_by_its_owner(self):
        self.install(Fake())
        mode = stat.S_IMODE(os.stat(os.path.join(self.work, "plane.secret.env")).st_mode)
        self.assertEqual(mode, 0o600)

    def test_second_install_keeps_the_first_secrets(self):
        self.install(Fake())
        first = read_env(os.path.join(self.work, "plane.secret.env"))
        self.install(Fake())
        second = read_env(os.path.join(self.work, "plane.secret.env"))
        for key in kur_plane.SECRET_KEYS:
            self.assertEqual(first[key], second[key], key)

    def test_env_carries_release_address_and_untouched_settings(self):
        self.install(Fake(), bind="100.64.0.7", port=8791)
        env = read_env(os.path.join(self.work, "plane.secret.env"))
        self.assertEqual(env["APP_RELEASE"], "v9.9.9")
        self.assertEqual(env["LISTEN_HTTP_PORT"], "8791")
        self.assertEqual(env["APP_DOMAIN"], "100.64.0.7:8791")
        self.assertEqual(env["GUNICORN_WORKERS"], "1")

    def test_override_binds_one_address_and_pins_every_image(self):
        self.install(Fake(), bind="100.64.0.7", port=8791)
        with open(os.path.join(self.work, "ek.yaml"), encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn('"100.64.0.7:8791:80"', text)
        self.assertNotIn("0.0.0.0", text)
        self.assertEqual(text.count("@" + DIGEST), 2)

    def test_scheduler_service_stays_off(self):
        # Agentix runs no scheduled jobs. Plane's beat-worker is Plane's own scheduler.
        pinned = pins()
        pinned["images"]["beat-worker"] = "example/backend@" + DIGEST
        self.install(Fake(), pinned=pinned, bind="100.64.0.7", port=8791)
        with open(os.path.join(self.work, "ek.yaml"), encoding="utf-8") as handle:
            text = handle.read()
        block = text.split("  beat-worker:\n", 1)[1].split("\n  ", 1)[0]
        self.assertIn("profiles:", text.split("  beat-worker:\n", 1)[1].split("\n  proxy:", 1)[0])
        self.assertIn("image:", block)

    def test_background_worker_has_few_processes(self):
        # Celery starts one process per CPU. b3d has 48 CPUs, so the worker took 3 GB.
        pinned = pins()
        pinned["images"]["worker"] = "example/backend@" + DIGEST
        self.install(Fake(), pinned=pinned, bind="100.64.0.7", port=8791)
        with open(os.path.join(self.work, "ek.yaml"), encoding="utf-8") as handle:
            text = handle.read()
        block = text.split("  worker:\n", 1)[1]
        self.assertIn("--concurrency=2", block)
        self.assertIn("wait_for_migrations", block)

    def test_default_address_is_the_machine_itself(self):
        self.install(Fake())
        with open(os.path.join(self.work, "ek.yaml"), encoding="utf-8") as handle:
            self.assertIn('"127.0.0.1:8791:80"', handle.read())

    def test_public_address_is_refused(self):
        fake = Fake()
        self.assertEqual(self.install(fake, bind="0.0.0.0"), 2)
        self.assertEqual(fake.commands, [])

    def test_failed_pull_does_not_touch_the_running_stack(self):
        fake = Fake(failing=("pull",))
        self.assertEqual(self.install(fake), 2)
        self.assertNotIn("up", fake.words())
        self.assertFalse(os.path.exists(os.path.join(self.work, ".kurulu-surum")))

    def test_unhealthy_stack_is_not_recorded(self):
        fake = Fake(health=[(502, b"")])
        self.assertEqual(self.install(fake), 2)
        self.assertFalse(os.path.exists(os.path.join(self.work, ".kurulu-surum")))

    def test_an_answer_that_is_not_from_plane_is_not_healthy(self):
        for body in (b"<html>ok</html>", b"[]", b'{"durum": "ok"}'):
            fake = Fake(health=[(200, body)])
            self.assertEqual(self.install(fake), 2, body)

    def test_stack_is_never_removed(self):
        for fake in (Fake(), Fake(health=[(502, b"")]), Fake(failing=("up",))):
            self.install(fake)
            self.assertNotIn("down", fake.words())
            self.assertNotIn("--volumes", fake.words())


class PinsFileTest(unittest.TestCase):
    """The real pin file names every service and nothing by a moving tag."""

    def setUp(self):
        with open(os.path.join(ROOT, "plane", "surum.json"), encoding="utf-8") as handle:
            self.pins = json.load(handle)

    def test_release_is_a_fixed_version(self):
        self.assertRegex(self.pins["release"], r"^v\d+\.\d+\.\d+$")

    def test_both_official_files_have_a_full_checksum(self):
        self.assertEqual(sorted(self.pins["files"]), ["docker-compose.yml", "variables.env"])
        for checksum in self.pins["files"].values():
            self.assertRegex(checksum, r"^[0-9a-f]{64}$")

    def test_every_service_image_is_pinned_by_digest(self):
        self.assertEqual(len(self.pins["images"]), 13)
        for service, image in self.pins["images"].items():
            self.assertRegex(image, r"^[a-z0-9./-]+@sha256:[0-9a-f]{64}$", service)


if __name__ == "__main__":
    unittest.main()
