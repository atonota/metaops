"""Fixture tests for the stuck-blocked guard.

The guard finds issues that sit in `blocked` with no open blocker issue and
returns the safe ones to `todo`. These tests pin the decision logic and the
dry-run and write paths with fixtures only. No live Paperclip is contacted.
"""
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit


SPEC = spec_from_file_location(
    "engelsiz_blocked", Path(__file__).resolve().parents[1] / "engelsiz_blocked.py"
)
guard = module_from_spec(SPEC)
SPEC.loader.exec_module(guard)


def issue(identifier, status="blocked", blocked_by=None, review="none",
          unresolved=None):
    """Build an index-shaped issue row."""
    row = {
        "id": identifier,
        "identifier": identifier,
        "title": f"{identifier} başlık",
        "status": status,
        "blockedBy": list(blocked_by or []),
        "reviewAttention": {"state": review},
    }
    if unresolved is not None:
        row["blockerAttention"] = {"unresolvedBlockerCount": unresolved}
    return row


def blocker(identifier, status="todo"):
    return {"id": identifier, "identifier": identifier, "status": status}


class OpenBlockerTests(unittest.TestCase):
    def test_done_and_cancelled_blockers_do_not_count(self):
        row = issue("A", blocked_by=[blocker("B", "done"), blocker("C", "cancelled")])
        self.assertEqual(guard.open_blockers(row), [])

    def test_a_single_open_blocker_counts(self):
        row = issue("A", blocked_by=[blocker("B", "done"), blocker("C", "in_progress")])
        self.assertEqual([b["id"] for b in guard.open_blockers(row)], ["C"])

    def test_missing_blocked_by_is_treated_as_empty(self):
        self.assertEqual(guard.open_blockers({"status": "blocked"}), [])


class StuckCandidateTests(unittest.TestCase):
    def test_only_blocked_with_no_open_blocker_is_a_candidate(self):
        issues = [
            issue("A", blocked_by=[blocker("B", "done")]),          # kapı açıldı
            issue("C", blocked_by=[blocker("D", "in_progress")]),   # gerçek engel
            issue("E", status="todo"),                              # blocked değil
            issue("F", blocked_by=[]),                              # bağ yok
            issue("G", status="blocked", blocked_by=[blocker("H", "cancelled")]),
        ]
        self.assertEqual(
            [row["identifier"] for row in guard.stuck_candidates(issues)],
            ["A", "F", "G"],
        )

    def test_count_matches_candidate_list(self):
        issues = [issue("A", blocked_by=[]), issue("B", blocked_by=[blocker("X", "todo")])]
        self.assertEqual(len(guard.stuck_candidates(issues)), 1)


class ResetDecisionTests(unittest.TestCase):
    def test_no_open_blocker_and_no_review_is_resettable(self):
        detail = issue("A", blocked_by=[blocker("B", "done")], unresolved=0)
        action, _ = guard.reset_decision(detail)
        self.assertEqual(action, "ac")

    def test_open_blocker_is_held_not_reset(self):
        detail = issue("A", blocked_by=[blocker("B", "in_progress")], unresolved=1)
        action, reason = guard.reset_decision(detail)
        self.assertEqual(action, "beklet")
        self.assertIn("engel", reason)

    def test_pending_review_is_held_not_reset(self):
        detail = issue("A", blocked_by=[], review="needs_review", unresolved=0)
        action, reason = guard.reset_decision(detail)
        self.assertEqual(action, "beklet")
        self.assertIn("inceleme", reason)

    def test_non_blocked_detail_is_skipped(self):
        detail = issue("A", status="todo", blocked_by=[])
        action, _ = guard.reset_decision(detail)
        self.assertEqual(action, "atla")

    def test_server_unresolved_count_overrides_stale_blocked_by(self):
        # Sunucu açık engel sayısını 2 diyorsa, blockedBy listesi boş olsa da beklet.
        detail = issue("A", blocked_by=[], unresolved=2)
        action, _ = guard.reset_decision(detail)
        self.assertEqual(action, "beklet")

    def test_missing_attention_falls_back_to_blocked_by(self):
        detail = issue("A", blocked_by=[blocker("B", "done")])  # unresolved alanı yok
        detail.pop("blockerAttention", None)
        action, _ = guard.reset_decision(detail)
        self.assertEqual(action, "ac")


class _FakeResponse(io.BytesIO):
    def __init__(self, payload, headers=None, status=200):
        super().__init__(json.dumps(payload).encode("utf-8"))
        self.headers = headers or {}
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class MainTests(unittest.TestCase):
    def _index_response(self, rows):
        return _FakeResponse(rows, {"X-Paperclip-Has-More": "false"})

    def test_dry_run_reports_count_and_changes_nothing(self):
        rows = [
            issue("A", blocked_by=[blocker("B", "done")]),
            issue("C", blocked_by=[blocker("D", "in_progress")]),
        ]

        def fake_urlopen(request, timeout=0):
            self.assertEqual(request.get_method(), "GET")
            return self._index_response(rows)

        out = io.StringIO()
        with patch.object(guard, "urlopen", fake_urlopen), \
                patch("sys.stdout", out):
            code = guard.main(["--sirket", "CO"])
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn("1", text)
        self.assertIn("A", text)
        self.assertIn("DENEME", text)

    def test_write_mode_patches_only_resettable_candidates(self):
        index_rows = [
            issue("A", blocked_by=[blocker("B", "done")]),   # açık engeli yok -> aday
            issue("E", blocked_by=[blocker("F", "todo")]),   # gerçek engel -> aday değil
        ]
        details = {
            "A": issue("A", blocked_by=[blocker("B", "done")], unresolved=0, review="none"),
        }
        calls = []

        def fake_urlopen(request, timeout=0):
            url = urlsplit(request.full_url)
            method = request.get_method()
            if method == "GET" and url.path.endswith("/issues"):
                return self._index_response(index_rows)
            if method == "GET":  # detail
                ident = url.path.rsplit("/", 1)[-1]
                return _FakeResponse(details[ident])
            if method == "PATCH":
                body = json.loads(request.data.decode("utf-8"))
                calls.append((url.path, body))
                return _FakeResponse({"ok": True})
            raise AssertionError(f"beklenmeyen istek {method} {url.path}")

        out = io.StringIO()
        with patch.object(guard, "urlopen", fake_urlopen), \
                patch("sys.stdout", out):
            code = guard.main(["--sirket", "CO", "--yaz"])
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        path, body = calls[0]
        self.assertTrue(path.endswith("/issues/A"))
        self.assertEqual(body["status"], "todo")
        self.assertIn("comment", body)
        self.assertIn("AJA-6979", body["comment"])

    def test_write_mode_holds_issue_with_pending_review(self):
        index_rows = [issue("A", blocked_by=[])]
        details = {"A": issue("A", blocked_by=[], unresolved=0, review="needs_review")}
        patched = []

        def fake_urlopen(request, timeout=0):
            url = urlsplit(request.full_url)
            method = request.get_method()
            if method == "GET" and url.path.endswith("/issues"):
                return self._index_response(index_rows)
            if method == "GET":
                return _FakeResponse(details[url.path.rsplit("/", 1)[-1]])
            if method == "PATCH":
                patched.append(url.path)
                return _FakeResponse({"ok": True})
            raise AssertionError("beklenmeyen istek")

        out = io.StringIO()
        with patch.object(guard, "urlopen", fake_urlopen), \
                patch("sys.stdout", out):
            code = guard.main(["--sirket", "CO", "--yaz"])
        self.assertEqual(code, 0)
        self.assertEqual(patched, [])
        self.assertIn("beklet", out.getvalue().lower())

    def test_remote_url_must_be_https(self):
        err = io.StringIO()
        with patch("sys.stderr", err), self.assertRaises(SystemExit):
            guard.main(["--sirket", "CO", "--url", "http://ornek.com"])
        self.assertIn("HTTPS", err.getvalue())


if __name__ == "__main__":
    unittest.main()
