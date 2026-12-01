"""Tests for the dead-run step (design AJA-4267 sections 5 and 6, work AJA-4278).

orkestrator/olu_calisma_kapat.cjs is tested with a fake "pg" module and the
fake Paperclip API. No test reaches a real database, Paperclip or account.
"""
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest

from yardim import NOBET, DutyCase, load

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


class DeadRunStepTests(DeadRunBase):
    """nobet.py runs the script as a step and logs each closed record."""

    def setUp(self):
        super().setUp()
        self.mod = load("nobet")
        os.environ.update({"PAPERCLIP_PG_MODULE": self.fake_pg, "PAPERCLIP_DB_URL": "postgres://fake.invalid/db",
                           "FAKE_PG_RECORD": self.record})

    def tearDown(self):
        for key in ("FAKE_RUNS", "FAKE_PG_RECORD", "OLU_CALISMA_MIN_SANIYE"):
            os.environ.pop(key, None)
        super().tearDown()

    def step(self, runs, **env):
        os.environ["FAKE_RUNS"] = json.dumps(runs)
        os.environ.update(env)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.mod.dead_run_step({})
        return out.getvalue()

    def test_6_step_selects_the_dead_record_and_spares_the_live_one(self):
        rows = [run("r-live", "Team SAFe RTE", os.getpid()), run("r-dead", "Team B QA", dead_pid())]
        self.step(rows)
        self.assertEqual(self.cancels(), ["/api/heartbeat-runs/r-dead/cancel"])

    def test_closed_record_appears_in_the_duty_log(self):
        out = self.step([run("r-dead", "Team B QA", dead_pid())])
        self.assertIn("r-dead", out)
        self.assertIn("r-dead", self.log_text())
        self.assertIn("Team B QA", self.log_text())

    def test_step_uses_the_minimum_age_variable(self):
        self.step([run("r-dead", "Team B QA", dead_pid(), age=300)], OLU_CALISMA_MIN_SANIYE="900")
        self.assertEqual(self.cancels(), [])

    def test_step_failure_is_reported_and_does_not_raise(self):
        del os.environ["PAPERCLIP_PG_MODULE"]
        out = self.step([])
        self.assertIn("DİKKAT", out)
        self.assertIn("PAPERCLIP_PG_MODULE", self.log_text())

    def test_step_has_a_time_limit(self):
        seen = {}
        real = subprocess.run

        def spy(cmd, **kwargs):
            seen["timeout"] = kwargs.get("timeout")
            seen["cmd"] = cmd
            return real(cmd, **kwargs)

        self.mod.subprocess.run = spy
        try:
            self.step([])
        finally:
            self.mod.subprocess.run = real
        self.assertTrue(seen["timeout"] and seen["timeout"] > 0)
        self.assertIn("--apply", seen["cmd"])
        self.assertTrue(seen["cmd"][1].endswith(os.path.join("orkestrator", "olu_calisma_kapat.cjs")))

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
