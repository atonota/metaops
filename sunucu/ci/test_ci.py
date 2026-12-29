"""Sunucu testlerinde güven sınırlarını koru."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class Policy(unittest.TestCase):
    def test_guest_cpu_count_matches_limit(self):
        self.assertIn("-smp 3 ", (ROOT / "vm.sh").read_text())
        self.assertIn("CPUQuota=300%", (ROOT / "b3d-ci@.service").read_text())

    def test_compose_is_part_of_the_immutable_guest(self):
        prepare = (ROOT / "prepare.sh").read_text()
        self.assertIn("docker.io docker-compose-v2 wget acl", prepare)
        self.assertIn("systemctl disable --now docker.socket docker.service containerd.service", prepare)
        for script in ("build.sh", "slot.py"):
            self.assertIn("base-v3.qcow2", (ROOT / script).read_text())

    def accepted(
        self,
        repo="atonota/corecore",
        actor="karacaismail",
        event="pull_request",
        workflow="ci.yml",
        target="main",
        head=None,
    ):
        with tempfile.TemporaryDirectory() as d:
            payload = Path(d) / "event.json"
            payload.write_text(
                json.dumps(
                    {
                        "pull_request": {
                            "head": {"repo": {"full_name": head or repo}},
                            "base": {"ref": target},
                            "user": {"login": actor},
                        }
                    }
                )
            )
            env = {
                "GITHUB_REPOSITORY": repo,
                "GITHUB_EVENT_NAME": event,
                "GITHUB_ACTOR": actor,
                "GITHUB_EVENT_PATH": str(payload),
                "GITHUB_WORKFLOW_REF": f"{repo}/.github/workflows/{workflow}@refs/pull/1/merge",
            }
            return (
                subprocess.run(
                    ["/usr/bin/python3", "-I", str(ROOT / "allow.py")],
                    env=env,
                    capture_output=True,
                    check=False,
                ).returncode
                == 0
            )

    def test_owner_branches(self):
        self.assertTrue(self.accepted())
        self.assertTrue(self.accepted("atonota/corecore-web"))

    def test_unknown_origin(self):
        for key, value in (
            ("head", "external/corecore"),
            ("event", "pull_request_target"),
            ("repo", "external/x"),
            ("actor", "other"),
            ("target", "other"),
            ("workflow", "untrusted.yml"),
        ):
            with self.subTest(key=key):
                self.assertFalse(self.accepted(**{key: value}))


if __name__ == "__main__":
    unittest.main()
