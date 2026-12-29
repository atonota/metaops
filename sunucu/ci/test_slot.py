"""Sanal makine oluşturma ve yeniden başlatma sınırları."""

import base64
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("slot", root / "slot.py")
slot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(slot)


def config(**overrides):
    inner = {
        "AgentId": "41",
        "AgentName": "test",
        "Ephemeral": "True",
        "GitHubUrl": "https://github.com/atonota/corecore",
    }
    inner.update(overrides)
    encoded = base64.b64encode(json.dumps(inner).encode()).decode()
    bundle = json.dumps({".runner": encoded})
    return {
        "runner": {"id": 41, "name": "test", "labels": [{"name": "b3d-ci-v1"}]},
        "encoded_jit_config": base64.b64encode(bundle.encode()).decode(),
    }


class Boundaries(unittest.TestCase):
    def test_boot_disk(self):
        request = config()
        data = slot.boot_data(request, "corecore")
        self.assertEqual(len(data) % 512, 0)
        self.assertEqual(data.rstrip(b"\0").decode(), request["encoded_jit_config"])

    def test_wrong_machine_or_auth(self):
        for field, value in (
            ("Ephemeral", "False"),
            ("AgentId", "999"),
            ("GitHubUrl", "https://github.com/other/project"),
            ("AgentName", "other"),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                slot.boot_data(config(**{field: value}), "corecore")
        request = config()
        request["runner"]["labels"].clear()
        with self.assertRaises(ValueError):
            slot.boot_data(request, "corecore")

    def test_id_is_restricted(self):
        for name in ["web-0", "../cc-1", "cc-7", "other-2", "web-2/../test"]:
            with self.assertRaises(ValueError):
                slot.repository(name)

    def test_policy_must_match(self):
        expected = b"meta skuid 999 jump guest"
        with patch.object(slot.Path, "read_bytes", return_value=expected):
            with patch.object(slot.subprocess, "check_output", return_value=expected):
                slot.check_policy()
            for changed in (b"chain guest", expected + b" accept"):
                with (
                    patch.object(slot.subprocess, "check_output", return_value=changed),
                    self.assertRaises(RuntimeError),
                ):
                    slot.check_policy()

    def _ready(self, status, busy):
        with tempfile.TemporaryDirectory() as folder:
            root_dir = Path(folder)
            (root_dir / "id").write_text("123")
            with (
                patch.object(slot.time, "monotonic", side_effect=[0, 190]),
                patch.object(
                    slot,
                    "api",
                    return_value=json.dumps({"status": status, "busy": busy}),
                ),
            ):
                slot.await_ready("web-1", root_dir)

    def test_offline_boot_expires(self):
        with self.assertRaises(RuntimeError):
            self._ready("offline", False)

    def test_live_job_is_not_stopped(self):
        self._ready("offline", True)
        self._ready("online", False)

    def test_unknown_state_preserves_machine_and_warns(self):
        with tempfile.TemporaryDirectory() as folder:
            root_dir = Path(folder)
            (root_dir / "id").write_text("123")
            with (
                patch.object(slot.time, "monotonic", side_effect=[0, 190]),
                patch.object(slot, "api", side_effect=RuntimeError("unavailable")),
                patch("sys.stderr") as stderr,
            ):
                slot.await_ready("cc-1", root_dir)
                self.assertIn("Makine korunuyor", str(stderr.write.call_args_list))
                self.assertTrue((root_dir / "id").is_file())
