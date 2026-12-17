#!/usr/bin/env python3
"""Tests of kur.py. No Docker, no network: commands and health answers are faked.

Run: python3 -I -B -m unittest discover -s sunucu/tests
"""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import kur  # noqa: E402

NEW = "b" * 40
OLD = "a" * 40


class Fake:
    """Records every command. Health answers come from a list."""

    def __init__(self, health, failing=()):
        self.commands = []
        self.health = list(health)
        self.failing = failing

    def run(self, args, env=None):
        self.commands.append((list(args), dict(env or {})))
        if args[:2] == ["git", "show"]:
            return 0, "services: {}\n"
        code = 1 if any(word in args for word in self.failing) else 0
        return code, ""

    def fetch(self, url):
        answer = self.health.pop(0) if len(self.health) > 1 else self.health[0]
        return answer

    def ups(self):
        return [(a, e) for a, e in self.commands if "up" in a]


def healthy(version):
    return 200, json.dumps({"durum": "ok", "surum": version})


class DeployTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = os.path.join(folder.name, "kurulu-surum")

    def deploy(self, fake):
        return kur.deploy(
            NEW, run=fake.run, fetch=fake.fetch, sleep=lambda seconds: None,
            state_path=self.state, attempts=3, say=lambda text: None)

    def write_state(self, version):
        with open(self.state, "w", encoding="utf-8") as handle:
            handle.write(version + "\n")

    def read_state(self):
        with open(self.state, encoding="utf-8") as handle:
            return handle.read().strip()

    def test_healthy_deploy_records_the_new_version(self):
        fake = Fake([healthy(NEW)])
        self.assertEqual(self.deploy(fake), 0)
        self.assertEqual(self.read_state(), NEW)
        self.assertEqual(fake.ups()[0][1]["SURUM"], NEW)

    def test_health_is_retried_until_it_answers(self):
        fake = Fake([(0, ""), (503, ""), healthy(NEW)])
        self.assertEqual(self.deploy(fake), 0)

    def test_unhealthy_deploy_returns_to_the_previous_version(self):
        self.write_state(OLD)
        fake = Fake([(503, "")])
        self.assertEqual(self.deploy(fake), 1)
        self.assertEqual(self.read_state(), OLD)
        self.assertEqual([env["SURUM"] for _, env in fake.ups()], [NEW, OLD])
        self.assertNotIn("--build", fake.ups()[1][0])

    def test_another_version_answering_counts_as_unhealthy(self):
        self.write_state(OLD)
        fake = Fake([healthy(OLD)])
        self.assertEqual(self.deploy(fake), 1)
        self.assertEqual(self.read_state(), OLD)

    def test_first_deploy_without_previous_version_reports_no_rollback(self):
        fake = Fake([(503, "")])
        self.assertEqual(self.deploy(fake), 2)
        self.assertEqual(len(fake.ups()), 1)
        self.assertFalse(os.path.exists(self.state))

    def test_failed_build_leaves_the_running_version_alone(self):
        self.write_state(OLD)
        fake = Fake([healthy(NEW)], failing=("build",))
        self.assertEqual(self.deploy(fake), 1)
        self.assertEqual(fake.ups(), [])
        self.assertEqual(self.read_state(), OLD)

    def test_failed_rollback_is_reported_apart(self):
        self.write_state(OLD)
        fake = Fake([(503, "")], failing=("up",))
        self.assertEqual(self.deploy(fake), 2)


if __name__ == "__main__":
    unittest.main()
