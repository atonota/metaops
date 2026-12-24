# SPDX-License-Identifier: MIT
"""The persistent idpass poller may wait after a failed read, never after a claim."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "isci"))
import plane_etkinlik as worker


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.receipt = Path(root) / "claim-7234-w-a"
        self.enterContext(patch.dict(os.environ, TQ_CALISMA_KOK=root, TQ_IDPASS_KAPASITE="50",
                                     TQ_TEMPORAL="100.83.49.20:7234", TQ_PLANE_PROJE="idpass"))
        info = self.enterContext(patch.object(worker.activity, "info")).return_value
        info.workflow_run_id, info.activity_id = "w", "a"
        self.enterContext(patch.dict(os.environ, TQ_PLANE_ANAHTAR="test", TQ_PLANE_URL="http://plane.test"))
        self.enterContext(patch.object(worker.plane, "anahtar_oku", return_value="test"))
        self.project = self.enterContext(patch.object(worker.plane, "ortamdan"))
        self.enterContext(patch.object(worker.activity, "logger"))

    def claim(self):
        return worker.plane_gorev_al("idpass", "04", {"active": [], "done": []})

    def test_temporary_read_failure_then_retry(self):
        for error in (URLError(ConnectionRefusedError()), TimeoutError(),
                      HTTPError("plane", 503, "retry", {}, None),
                      HTTPError("plane", 429, "retry", {}, None)):
            self.project.side_effect = error
            self.assertIsNone(self.claim())
        self.project.side_effect = None
        p = self.project.return_value
        p.durumlar.return_value = {"Todo": "t"}
        p.isler.return_value = [{"id": "u", "state": "t"}]
        row = {"key": "ID-P312", "id": "u", "port": 7234, "mode": "code"}
        with patch("idpass_yayin.config", return_value=([row], 7234)), \
                patch("idpass_yayin.open_files", return_value=set()), \
                patch("idpass_yayin.claim", return_value="claimed"):
            self.assertEqual(self.claim(), "claimed")

    def test_existing_reservation_must_retry_same_activity(self):
        self.receipt.write_text("u")
        self.project.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.claim()

    def test_permissions_and_validation_still_fail(self):
        for error in (HTTPError("plane", 403, "denied", {}, None), ValueError("plan"),
                      URLError("invalid scheme")):
            self.project.side_effect = error
            with self.assertRaises(type(error)):
                self.claim()


    def test_limited_read_retries_same_page_without_losing_its_cursor(self):
        with patch.object(worker.time, "sleep") as wait, patch.object(worker.plane, "http_istek") as http:
            call = http.return_value
            call.side_effect = [HTTPError("plane", 429, "slow", {"Retry-After": "12"}, None), {"results": [1]}]
            request = worker._sureli_istek()
            self.assertEqual(request("GET", "/issues?cursor=2"), {"results": [1]})
            wait.assert_called_once_with(12)
            self.assertEqual(call.call_count, 2)
            self.assertEqual(call.call_args_list[0], call.call_args_list[1])

    def test_no_retry_on_write_denial_or_excessive_delay(self):
        with patch.object(worker.time, "sleep") as wait, patch.object(worker.plane, "http_istek") as http:
            for verb, code, delay in [("PATCH", 429, "2"), ("GET", 403, "3"), ("GET", 429, "300")]:
                http.return_value.side_effect = HTTPError("plane", code, "error", {"Retry-After": delay}, None)
                with self.assertRaises(HTTPError):
                    worker._sureli_istek()(verb, "/issues/u")
            wait.assert_not_called()

    def test_transient_read_retry_is_bounded(self):
        with patch.object(worker.time, "sleep") as wait, patch.object(worker.plane, "http_istek") as http:
            http.return_value.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                worker._sureli_istek()("GET", "/issues")
            self.assertEqual(http.return_value.call_count, 2)
            wait.assert_called_once()


    def test_budget_is_shared_by_all_pages(self):
        with patch.object(worker.time, "monotonic", side_effect=[0, 0, 2, 142, 149, 151]), \
                patch.object(worker.plane, "http_istek") as http:
            request = worker._sureli_istek()
            request("GET", "/projects")
            request("GET", "/issues")
            with self.assertRaises(TimeoutError):
                request("GET", "/next")
            self.assertEqual([c.kwargs for c in http.call_args_list],
                             [dict(zaman_asimi=30, deneme=1), dict(zaman_asimi=8, deneme=1)])

    def test_read_expired_before_reservation(self):
        with patch.object(worker.time, "monotonic", side_effect=[0, 149, 150]), \
                patch.object(worker.plane, "http_istek"):
            request = worker._sureli_istek()
            with self.assertRaises(TimeoutError):
                request("GET", "/issues/u")

    def test_patch_and_confirmation_have_time_after_final_read(self):
        with patch.object(worker.time, "monotonic", side_effect=[0, 145, 149, 150, 174]), \
                patch.object(worker.plane, "http_istek") as http:
            request = worker._sureli_istek()
            request("GET", "/issues/u")
            request("PATCH", "/issues/u", {"state": "working"})
            request("GET", "/issues/u")
            self.assertEqual([c.kwargs["zaman_asimi"] for c in http.call_args_list], [5, 30, 30])

    def test_one_shot_must_not_close_after_error(self):
        del os.environ["TQ_IDPASS_KAPASITE"]
        self.project.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.claim()
