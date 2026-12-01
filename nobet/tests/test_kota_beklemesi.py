"""Tests for kota_beklemesi_ac.py (design section 5, parked agents)."""
import contextlib
import io
import unittest
from datetime import datetime, timedelta, timezone

from yardim import COMPANY, DutyCase, load, low_load, no_sleep

AGENT = "aaaaaaaa-0000-0000-0000-000000000001"


class ReleaseTests(DutyCase):
    def setUp(self):
        super().setUp()
        self.mod = load("kota_beklemesi_ac")
        self.api.responses["/api/agents/%s/heartbeat/invoke" % AGENT] = (202, {"id": "run-new-1"})

    def run_main(self, runs=(), load_average=low_load):
        out = io.StringIO()
        self.api.get_responses[f"/api/companies/{COMPANY}/agents"] = (200, [
            {"id": AGENT, "name": "Team B QA", "companyId": COMPANY},
        ])
        self.api.get_responses[self.list_path] = (200, list(runs))
        with contextlib.redirect_stdout(out):
            code = self.mod.main(load=load_average, sleep=no_sleep, tries=1, wait_seconds=60)
        return code, out.getvalue()

    list_path = f"/api/companies/{COMPANY}/heartbeat-runs?agentId={AGENT}&limit=1000"

    def heartbeat(self, run_id, status, **fields):
        return {
            "id": run_id, "agentId": AGENT, "companyId": COMPANY, "status": status,
            "errorCode": None, **fields,
        }

    def held(self, number):
        issue = f"issue-{number}"
        self.api.get_responses[f"/api/issues/{issue}"] = (200, {
            "id": issue, "identifier": f"AJA-{number}", "companyId": COMPANY,
        })
        return self.heartbeat(
            f"held-{number}", "scheduled_retry", scheduledRetryReason="ai_connection_pool_wait",
            contextSnapshot={"issueId": issue},
        )

    def quota_failure(self):
        return self.heartbeat("quota", "failed", errorCode="provider_quota_exceeded")

    def set_state(self, run_id, status):
        self.api.get_responses[f"/api/heartbeat-runs/{run_id}"] = (
            200, self.heartbeat(run_id, status),
        )

    def invokes(self):
        return [p for p in self.api.paths() if p.endswith("/heartbeat/invoke")]

    def retries(self):
        return [p for p in self.api.paths() if p.endswith("/retry-now")]

    def test_manual_run_succeeds_then_every_issue_is_retried(self):
        self.set_state("run-new-1", "succeeded")
        code, _ = self.run_main([self.held(1), self.held(2), self.quota_failure()])
        self.assertEqual(code, 0)
        self.assertEqual(self.invokes(), [f"/api/agents/{AGENT}/heartbeat/invoke"])
        self.assertEqual(sorted(self.retries()), [
            "/api/issues/AJA-1/scheduled-retry/retry-now",
            "/api/issues/AJA-2/scheduled-retry/retry-now",
        ])

    def test_failed_manual_run_sends_no_retry(self):
        self.set_state("run-new-1", "failed")
        self.run_main([self.held(1), self.quota_failure()])
        self.assertEqual(len(self.invokes()), 1)
        self.assertEqual(self.retries(), [])

    def test_queued_manual_run_is_reused(self):
        self.set_state("run-queued-1", "succeeded")
        waiting = self.heartbeat("run-queued-1", "queued", invocationSource="on_demand")
        self.run_main([self.held(1), self.quota_failure(), waiting])
        self.assertEqual(self.invokes(), [])
        self.assertEqual(self.retries(), ["/api/issues/AJA-1/scheduled-retry/retry-now"])
        self.assertIn("/api/heartbeat-runs/run-queued-1", self.api.paths())

    def test_manual_run_created_during_load_check_is_reused(self):
        waiting = self.heartbeat("run-queued-1", "queued", invocationSource="on_demand")
        self.set_state("run-queued-1", "succeeded")
        before = [self.held(1), self.quota_failure()]

        def load_average():
            self.api.get_responses[self.list_path] = (200, before + [waiting])
            return low_load()

        self.run_main(before, load_average)
        self.assertEqual(self.invokes(), [])
        self.assertEqual(self.retries(), ["/api/issues/AJA-1/scheduled-retry/retry-now"])

    def test_active_run_without_invocation_source_blocks_new_invocation(self):
        active = self.heartbeat("unverified", "running")
        _, out = self.run_main([self.held(1), self.quota_failure(), active])
        self.assertIn("DİKKAT", out)
        self.assertEqual(self.invokes(), [])
        self.assertEqual(self.retries(), [])

    def test_success_newer_than_quota_failure_needs_no_manual_run(self):
        recent = self.heartbeat("success", "succeeded", finishedAt="2026-12-01T00:00:00Z")
        self.run_main([self.held(1), self.quota_failure(), recent])
        self.assertEqual(self.invokes(), [])
        self.assertEqual(self.retries(), ["/api/issues/AJA-1/scheduled-retry/retry-now"])

    def test_nothing_held_exits_zero(self):
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn(self.list_path, self.api.paths())
        self.assertIn("bekletilen iş bulunmadı", out)

    def capped_runs(self, hours, *first):
        now = datetime.now(timezone.utc)
        rows = list(first) + [
            self.heartbeat(f"run-{i}", "cancelled") for i in range(1000 - len(first))
        ]
        for index, row in enumerate(rows):
            row["createdAt"] = (now - timedelta(hours=hours * index / 999)).isoformat()
        return rows

    def test_one_thousand_runs_covering_more_than_one_day_do_not_warn(self):
        _, out = self.run_main(self.capped_runs(25))
        self.assertNotIn("DİKKAT", out)

    def test_one_thousand_recent_runs_warn_with_agent_name(self):
        _, out = self.run_main(self.capped_runs(1))
        self.assertIn("DİKKAT", out)
        self.assertIn("Team B QA", out)

    def test_capped_list_can_release_a_visible_held_run(self):
        self.set_state("run-new-1", "succeeded")
        _, out = self.run_main(self.capped_runs(1, self.held(1), self.quota_failure()))
        self.assertIn("DİKKAT", out)
        self.assertEqual(len(self.invokes()), 1)
        self.assertEqual(len(self.retries()), 1)

    def test_unverified_run_cannot_trigger_mutations(self):
        held = self.held(1)
        held["companyId"] = "another-company"
        self.run_main([held, self.quota_failure()])
        self.assertEqual(self.invokes(), [])
        self.assertEqual(self.retries(), [])

    def test_hidden_error_code_cannot_trigger_mutations(self):
        failed = self.quota_failure()
        del failed["errorCode"]
        self.run_main([self.held(1), failed])
        self.assertEqual(self.invokes(), [])
        self.assertEqual(self.retries(), [])


if __name__ == "__main__":
    unittest.main()
