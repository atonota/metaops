#!/usr/bin/env python3
"""Tests for orkestrator/pausing_kurtar.cjs, the stuck-pausing recovery script.

A fake `pg` module records the last query and returns canned rows. Neither the
real database nor the real server is touched.
Run: python3 -I -m unittest discover -s paperclip/tests
"""
import json
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SCRIPT = os.path.join(ROOT, "orkestrator", "pausing_kurtar.cjs")

# Stands in for the `pg` package. The last query (text and values) is written to
# FAKE_QUERY_LOG. Rows come from FAKE_ROWS. FAKE_PG_FAIL makes a query throw.
FAKE_PG = """
const fs = require('fs');
class Client {
  async connect() {}
  async query(text, values) {
    fs.writeFileSync(process.env.FAKE_QUERY_LOG,
      JSON.stringify({ text, values: values || [] }));
    if (process.env.FAKE_PG_FAIL) throw new Error('database is down');
    return { rows: JSON.parse(process.env.FAKE_ROWS || '[]') };
  }
  async end() {}
}
module.exports = { Client };
"""


class PausingKurtar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fake_pg = os.path.join(self.tmp.name, "fakepg")
        os.mkdir(self.fake_pg)
        with open(os.path.join(self.fake_pg, "index.js"), "w") as fh:
            fh.write(FAKE_PG)
        self.query_log = os.path.join(self.tmp.name, "query.json")

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, rows, apply=False, extra=None):
        env = {
            "PATH": os.environ["PATH"],
            "PAPERCLIP_PG_MODULE": self.fake_pg,
            "PAPERCLIP_DB_URL": "postgres://fake.invalid/db",
            "FAKE_ROWS": json.dumps(rows),
            "FAKE_QUERY_LOG": self.query_log,
        }
        if extra:
            env.update(extra)
        args = ["node", SCRIPT]
        if apply:
            args.append("--apply")
        return subprocess.run(args, env=env, capture_output=True, text=True)

    def logged_query(self):
        with open(self.query_log) as fh:
            return json.load(fh)

    def test_lists_without_apply_and_only_reads(self):
        rows = [{"name": "Team B PO", "attempts": 5000}]
        result = self.run_script(rows, apply=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ASILI Team B PO deneme 5000", result.stdout)
        query = self.logged_query()
        self.assertTrue(query["text"].strip().startswith("select"))
        self.assertNotIn("update", query["text"])
        self.assertIn("lifecycle_state = 'pausing'", query["text"])
        self.assertEqual(query["values"], [120])

    def test_resets_stuck_agent_with_apply(self):
        rows = [{"name": "Team B PO"}]
        result = self.run_script(rows, apply=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ASILI AJAN ACILDI Team B PO", result.stdout)
        query = self.logged_query()
        self.assertIn("update agents", query["text"])
        self.assertIn("lifecycle_version + 1", query["text"])
        self.assertIn("lifecycle_state = 'pausing'", query["text"])
        self.assertEqual(query["values"], [120])

    def test_threshold_override_reaches_query(self):
        self.run_script([], apply=False, extra={"PAUSING_EN_AZ_DENEME": "300"})
        self.assertEqual(self.logged_query()["values"], [300])

    def test_database_failure_sets_error_exit(self):
        result = self.run_script([], apply=True, extra={"FAKE_PG_FAIL": "1"})
        self.assertEqual(result.returncode, 1)
        self.assertIn("database is down", result.stderr)

    def test_no_stuck_agents_is_clean(self):
        result = self.run_script([], apply=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main()
