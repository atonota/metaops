#!/usr/bin/env python3
"""Tests for qa_kabul.py. A fake gh command replaces the real one. No network is used.

Run: python3 -I -m unittest discover -s birlestirme/tests
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "qa_kabul.py")
HEAD = "b" * 40
OLD = "a" * 40
URL = "https://github.com/o/r/pull/5#issuecomment-1"

FAKE_GH = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, sys
    args = sys.argv[1:]
    with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps(args) + "\\n")
    with open(os.environ["FAKE_GH_DATA"], encoding="utf-8") as fh:
        data = json.load(fh)
    path = next(a for a in args[1:] if not a.startswith("-") and a.startswith("repos/"))
    if path.endswith("/statuses/" + data["head"]) or "/statuses/" in path:
        print(json.dumps({"state": "ok"}))
    elif "/pulls/" in path:
        print(json.dumps({"head": {"sha": data["head"]}, "state": "open"}))
    elif path.endswith("/status"):
        print(json.dumps({"sha": data["head"], "statuses": data.get("statuses", [])}))
    else:
        sys.exit(9)
''')


class QaKabul(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.gh = os.path.join(self.tmp.name, "gh")
        with open(self.gh, "w", encoding="utf-8") as fh:
            fh.write(FAKE_GH)
        os.chmod(self.gh, os.stat(self.gh).st_mode | stat.S_IEXEC)
        self.log = os.path.join(self.tmp.name, "log.jsonl")
        self.data = os.path.join(self.tmp.name, "data.json")
        self.set_data(head=HEAD)

    def set_data(self, **data):
        with open(self.data, "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    def run_tool(self, *args):
        env = dict(os.environ, QA_KABUL_GH=self.gh, FAKE_GH_LOG=self.log, FAKE_GH_DATA=self.data)
        return subprocess.run([sys.executable, "-I", SCRIPT, *args], env=env,
                              capture_output=True, text=True, timeout=30)

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh]

    def status_writes(self):
        return [c for c in self.calls() if any("/statuses/" in a for a in c)]

    def field(self, call, name):
        for i, arg in enumerate(call):
            if arg in ("-f", "--raw-field") and call[i + 1].startswith(name + "="):
                return call[i + 1].split("=", 1)[1]
        return None

    def test_accept_writes_success_with_evidence_url(self):
        result = self.run_tool("o/r", "--pr", "5", "--commit", HEAD, "--sonuc", "kabul", "--kanit", URL)
        self.assertEqual(result.returncode, 0, result.stderr)
        writes = self.status_writes()
        self.assertEqual(len(writes), 1)
        call = writes[0]
        self.assertIn("repos/o/r/statuses/" + HEAD, call)
        self.assertIn("POST", call)
        self.assertEqual(self.field(call, "state"), "success")
        self.assertEqual(self.field(call, "context"), "qa/acceptance")
        self.assertEqual(self.field(call, "target_url"), URL)

    def test_reject_writes_failure(self):
        result = self.run_tool("o/r", "--pr", "5", "--commit", HEAD, "--sonuc", "ret", "--kanit", URL)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.field(self.status_writes()[0], "state"), "failure")

    def test_short_commit_matching_head_writes_on_full_sha(self):
        result = self.run_tool("o/r", "--pr", "5", "--commit", HEAD[:7], "--sonuc", "kabul", "--kanit", URL)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("repos/o/r/statuses/" + HEAD, self.status_writes()[0])

    def test_missing_evidence_url_writes_nothing(self):
        result = self.run_tool("o/r", "--pr", "5", "--commit", HEAD, "--sonuc", "kabul")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Kanıt bağlantısı", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_empty_or_non_https_evidence_url_writes_nothing(self):
        for bad in ("", "   ", "http://example.com/x", "dosya.md"):
            result = self.run_tool("o/r", "--pr", "5", "--commit", HEAD, "--sonuc", "kabul", "--kanit", bad)
            self.assertNotEqual(result.returncode, 0, bad)
        self.assertEqual(self.status_writes(), [])

    def test_old_commit_writes_nothing(self):
        result = self.run_tool("o/r", "--pr", "5", "--commit", OLD, "--sonuc", "kabul", "--kanit", URL)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PR'a yeni commit geldi", result.stderr)
        self.assertEqual(self.status_writes(), [])

    def test_too_short_commit_is_refused(self):
        result = self.run_tool("o/r", "--pr", "5", "--commit", "bbb", "--sonuc", "kabul", "--kanit", URL)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.status_writes(), [])

    def test_bad_result_is_refused(self):
        result = self.run_tool("o/r", "--pr", "5", "--commit", HEAD, "--sonuc", "belki", "--kanit", URL)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.status_writes(), [])

    def test_bad_repo_is_refused(self):
        result = self.run_tool("o/r/x", "--pr", "5", "--commit", HEAD, "--sonuc", "kabul", "--kanit", URL)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls(), [])

    def test_check_shows_success_on_head(self):
        self.set_data(head=HEAD, statuses=[
            {"context": "qa/acceptance", "state": "success", "target_url": URL},
            {"context": "other", "state": "failure"}])
        result = self.run_tool("o/r", "--pr", "5", "--denetle")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(HEAD, result.stdout)
        self.assertIn("qa/acceptance: success", result.stdout)
        self.assertIn(URL, result.stdout)
        self.assertEqual(self.status_writes(), [])

    def test_check_reports_missing_status_on_new_head(self):
        self.set_data(head=HEAD, statuses=[{"context": "build-and-test", "state": "success"}])
        result = self.run_tool("o/r", "--pr", "5", "--denetle")
        self.assertEqual(result.returncode, 1)
        self.assertIn("qa/acceptance: yok", result.stdout)

    def test_check_failure_status_exits_non_zero(self):
        self.set_data(head=HEAD, statuses=[{"context": "qa/acceptance", "state": "failure", "target_url": URL}])
        result = self.run_tool("o/r", "--pr", "5", "--denetle")
        self.assertEqual(result.returncode, 1)
        self.assertIn("qa/acceptance: failure", result.stdout)

    def test_check_json_output(self):
        self.set_data(head=HEAD, statuses=[{"context": "qa/acceptance", "state": "success", "target_url": URL}])
        result = self.run_tool("o/r", "--pr", "5", "--denetle", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual(out["commit"], HEAD)
        self.assertEqual(out["state"], "success")
        self.assertEqual(out["target_url"], URL)

    def test_check_with_commit_reads_that_commit(self):
        self.set_data(head=HEAD, statuses=[])
        result = self.run_tool("o/r", "--commit", OLD, "--denetle")
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any("repos/o/r/commits/" + OLD + "/status" in a for c in self.calls() for a in c))


if __name__ == "__main__":
    unittest.main()
