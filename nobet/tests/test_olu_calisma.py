"""Tests for the dead-run step (design AJA-4267 sections 5 and 6, work AJA-4278).

orkestrator/olu_calisma_kapat.cjs is tested with a fake "pg" module and the
fake Paperclip API. No test reaches a real database, Paperclip or account.
"""
import contextlib
import io
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
import unittest

from yardim import COMPANY, NOBET, DutyCase, load

ORKESTRATOR = os.path.join(os.path.dirname(NOBET), "orkestrator")
SCRIPT = os.path.join(ORKESTRATOR, "olu_calisma_kapat.cjs")

# Stands in for the `pg` package. Rows come from FAKE_RUNS (a JSON list).
# Every query and the connection settings are written to FAKE_PG_RECORD.
FAKE_PG = r"""
const fs = require('fs');
class Client {
  constructor(config) { this.config = config; this.log = []; }
  async connect() {}
  async query(text) {
    this.log.push(text);
    if (/^\s*select/i.test(text)) return { rows: JSON.parse(process.env.FAKE_RUNS || '[]') };
    return { rows: [] };
  }
  async end() {
    fs.writeFileSync(process.env.FAKE_PG_RECORD, JSON.stringify({ config: this.config, log: this.log }));
  }
}
module.exports = { Client };
"""


def dead_pid():
    proc = subprocess.Popen(["true"])
    proc.wait()
    return proc.pid


class DeadRunBase(DutyCase):
    def setUp(self):
        super().setUp()
        self.fake_pg = os.path.join(self.root, "fakepg.js")
        with open(self.fake_pg, "w") as handle:
            handle.write(FAKE_PG)
        self.record = os.path.join(self.root, "pg-record.json")

    def run_script(self, runs, args=("--apply",), **extra):
        env = {
            "PATH": os.environ["PATH"],
            "HOME": self.root,
            "PAPERCLIP_API": self.api.url,
            "PAPERCLIP_PG_MODULE": self.fake_pg,
            "PAPERCLIP_DB_URL": "postgres://fake.invalid/db",
            "FAKE_RUNS": json.dumps(runs),
            "FAKE_PG_RECORD": self.record,
        }
        env.update(extra)
        env = {k: v for k, v in env.items() if v is not None}
        return subprocess.run(["node", SCRIPT, *args], env=env, capture_output=True, text=True, timeout=60)

    def cancels(self):
        return [p for p in self.api.paths() if p.endswith("/cancel")]


def run(run_id, name, pid, age=600):
    return {"id": run_id, "name": name, "pid": pid, "age": age, "started": 1}


class DeadRunScriptTests(DeadRunBase):
    def test_1_dead_old_run_is_cancelled(self):
        result = self.run_script([run("r-dead", "Team B QA", dead_pid())], OLU_CALISMA_MIN_SANIYE="180")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.cancels(), ["/api/heartbeat-runs/r-dead/cancel"])
        self.assertIn("OLU KAYIT KAPANDI Team B QA", result.stdout)
        self.assertIn("r-dead", result.stdout)

    def test_2_live_process_is_not_cancelled(self):
        # The test process itself is alive, like the RTE's own run.
        result = self.run_script([run("r-live", "Team SAFe RTE", os.getpid())])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.cancels(), [])
        self.assertNotIn("KAPANDI", result.stdout)

    def test_3_without_apply_it_only_lists(self):
        result = self.run_script([run("r-dead", "Team B QA", dead_pid())], args=())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.cancels(), [])
        self.assertIn("OLU Team B QA", result.stdout)

    def test_young_dead_run_is_left_alone(self):
        result = self.run_script([run("r-new", "Team B QA", dead_pid(), age=30)], OLU_CALISMA_MIN_SANIYE="180")
        self.assertEqual(self.cancels(), [])
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_mixed_rows_cancel_only_the_dead_one(self):
        rows = [run("r-live", "Team SAFe RTE", os.getpid()), run("r-dead", "Team A QA", dead_pid())]
        self.run_script(rows)
        self.assertEqual(self.cancels(), ["/api/heartbeat-runs/r-dead/cancel"])

    def test_missing_pg_module_variable_stops_with_a_clear_error(self):
        result = self.run_script([], PAPERCLIP_PG_MODULE=None)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PAPERCLIP_PG_MODULE", result.stderr)

    def test_missing_db_url_stops_with_a_clear_error(self):
        result = self.run_script([], PAPERCLIP_DB_URL=None)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PAPERCLIP_DB_URL", result.stderr)

    def test_connection_comes_from_the_url_and_query_is_read_only(self):
        self.run_script([run("r-dead", "Team B QA", dead_pid())])
        with open(self.record) as handle:
            seen = json.load(handle)
        self.assertEqual(seen["config"]["connectionString"], "postgres://fake.invalid/db")
        self.assertNotIn("password", seen["config"])
        self.assertTrue(seen["log"][0].upper().startswith("BEGIN READ ONLY"))
        for text in seen["log"]:
            self.assertNotRegex(text, r"(?i)^\s*(insert|update|delete)")

    def test_cancel_failure_sets_exit_code(self):
        self.api.responses["/api/heartbeat-runs/r-dead/cancel"] = (500, {})
        result = self.run_script([run("r-dead", "Team B QA", dead_pid())])
        self.assertEqual(result.returncode, 1)
        self.assertIn("KAPANMADI", result.stderr)


class DeadRunStepTests(DutyCase):
    def setUp(self):
        super().setUp()
        self.mod = load("nobet")
        self.api.get_responses[f"/api/companies/{COMPANY}/agents"] = (200, [
            {"id": "agent-b", "name": "Team B QA", "companyId": COMPANY},
        ])
        self.list_path = f"/api/companies/{COMPANY}/heartbeat-runs?agentId=agent-b&limit=1000"

    def heartbeat(self, run_id, pid, age=600, **fields):
        started = (datetime.now(timezone.utc) - timedelta(seconds=age)).isoformat()
        return {"id": run_id, "companyId": COMPANY, "agentId": "agent-b",
                "status": "running", "processPid": pid, "processStartedAt": started, **fields}

    def step(self, rows):
        self.api.get_responses[self.list_path] = (200, rows)
        for row in rows:
            self.api.get_responses[f"/api/heartbeat-runs/{row['id']}"] = (200, row)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.mod.dead_run_step({})
        return out.getvalue()

    def cancels(self):
        return [p for p in self.api.paths() if p.endswith("/cancel")]

    def test_only_old_dead_process_is_cancelled_without_database(self):
        self.assertNotIn("PAPERCLIP_DB_URL", os.environ)
        rows = [self.heartbeat("dead", dead_pid()), self.heartbeat("live", os.getpid()),
                self.heartbeat("young", dead_pid(), age=1), self.heartbeat("missing", None)]
        out = self.step(rows)
        self.assertEqual(self.cancels(), ["/api/heartbeat-runs/dead/cancel"])
        self.assertIn("dead", out)
        self.assertIn("Team B QA", self.log_text())
        self.assertNotIn("DİKKAT", out)

    def test_wrong_company_does_not_allow_cancellation(self):
        row = self.heartbeat("foreign", dead_pid())
        row["companyId"] = "foreign-company"
        self.assertIn("DİKKAT", self.step([row]))
        self.assertEqual(self.cancels(), [])

    def test_api_error_is_reported(self):
        self.api.get_responses[f"/api/companies/{COMPANY}/agents"] = (500, {})
        self.assertIn("DİKKAT", self.step([]))
        self.assertEqual(self.cancels(), [])

    def test_step_is_registered_and_a_failing_step_does_not_stop_the_others(self):
        self.assertIn(self.mod.dead_run_step, self.mod.STEPS)
        called = []

        def after(state):
            called.append("after")

        def broken(state):
            raise RuntimeError("boom")

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.mod.main(["--zorla"], steps=[broken, after])
        self.assertEqual(called, ["after"])


class SingleCopyTests(unittest.TestCase):
    def test_script_has_exactly_one_copy(self):
        self.assertTrue(os.path.isfile(SCRIPT))
        self.assertFalse(os.path.exists(os.path.join(NOBET, "olu_calisma_kapat.cjs")))

    def test_script_has_no_secret_and_no_npx_path(self):
        with open(SCRIPT, encoding="utf-8") as handle:
            text = handle.read()
        self.assertNotIn("_npx", text)
        self.assertNotRegex(text, r"password\s*:\s*['\"]")
        self.assertNotIn("PAPERCLIP_DB_PORT", text)


if __name__ == "__main__":
    unittest.main()
