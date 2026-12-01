"""Tests for kota_beklemesi_ac.py (design section 5, parked agents)."""
import contextlib
import io
import unittest

from yardim import DutyCase, load, low_load, no_sleep

AGENT = "aaaaaaaa-0000-0000-0000-000000000001"


class FakeDb:
    """Answers the script's named queries from prepared rows."""

    def __init__(self, mod, held, recent, waiting=(), run_status="succeeded"):
        self.mod = mod
        self.held = list(held)
        self.recent = list(recent)
        self.waiting = list(waiting)
        self.run_status = run_status
        self.calls = []

    def __call__(self, query, params=()):
        self.calls.append((query, tuple(params)))
        if query == self.mod.HELD_QUERY:
            rows, self.held = self.held, []  # the second call reports what is left
            return rows
        if query == self.mod.RECENT_QUERY:
            return self.recent
        if query == self.mod.WAITING_MANUAL_QUERY:
            return self.waiting
        if query == self.mod.RUN_STATE_QUERY:
            return [{"status": self.run_status, "ec": ""}]
        raise AssertionError("unknown query: " + query)


def held_rows(*issues):
    return [{"agent": AGENT, "name": "Team B QA", "identifier": i} for i in issues]


QUOTA_FAIL = {"status": "failed", "ec": "provider_quota_exceeded"}
SUCCESS = {"status": "succeeded", "ec": ""}


class ReleaseTests(DutyCase):
    def setUp(self):
        super().setUp()
        self.mod = load("kota_beklemesi_ac")
        self.api.responses["/api/agents/%s/heartbeat/invoke" % AGENT] = (202, {"id": "run-new-1"})

    def run_main(self, db):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = self.mod.main(sql=db, load=low_load, sleep=no_sleep, tries=1, wait_seconds=60)
        return code, out.getvalue()

    def invokes(self):
        return [p for p in self.api.paths() if p.endswith("/heartbeat/invoke")]

    def retries(self):
        return [p for p in self.api.paths() if p.endswith("/retry-now")]

    def test_manual_run_succeeds_then_every_issue_is_retried(self):
        db = FakeDb(self.mod, held_rows("AJA-1", "AJA-2"), [QUOTA_FAIL])
        code, _ = self.run_main(db)
        self.assertEqual(code, 0)
        self.assertEqual(self.invokes(), ["/api/agents/%s/heartbeat/invoke" % AGENT])
        self.assertEqual(sorted(self.retries()), ["/api/issues/AJA-1/scheduled-retry/retry-now",
                                                  "/api/issues/AJA-2/scheduled-retry/retry-now"])

    def test_failed_manual_run_sends_no_retry(self):
        db = FakeDb(self.mod, held_rows("AJA-1"), [QUOTA_FAIL], run_status="failed")
        self.run_main(db)
        self.assertEqual(len(self.invokes()), 1)
        self.assertEqual(self.retries(), [])

    def test_queued_manual_run_is_reused(self):
        db = FakeDb(self.mod, held_rows("AJA-1"), [QUOTA_FAIL], waiting=[{"id": "run-queued-1"}])
        self.run_main(db)
        self.assertEqual(self.invokes(), [])
        self.assertEqual(self.retries(), ["/api/issues/AJA-1/scheduled-retry/retry-now"])
        state_params = [p for q, p in db.calls if q == self.mod.RUN_STATE_QUERY]
        self.assertEqual(state_params[0], ("run-queued-1",))

    def test_success_newer_than_quota_failure_needs_no_manual_run(self):
        db = FakeDb(self.mod, held_rows("AJA-1"), [SUCCESS, QUOTA_FAIL])
        self.run_main(db)
        self.assertEqual(self.invokes(), [])
        self.assertEqual(self.retries(), ["/api/issues/AJA-1/scheduled-retry/retry-now"])

    def test_nothing_held_exits_zero(self):
        db = FakeDb(self.mod, [], [])
        code, out = self.run_main(db)
        self.assertEqual(code, 0)
        self.assertEqual(self.api.requests, [])
        self.assertIn("yok", out)

    def test_agent_id_is_a_parameter(self):
        db = FakeDb(self.mod, held_rows("AJA-1"), [QUOTA_FAIL])
        self.run_main(db)
        for query, params in db.calls:
            self.assertNotIn(AGENT, query)
            self.assertTrue(query.lstrip().lower().startswith("select"))
        self.assertIn((AGENT,), [p for q, p in db.calls if q == self.mod.RECENT_QUERY])


if __name__ == "__main__":
    unittest.main()
