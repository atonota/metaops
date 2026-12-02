#!/usr/bin/env python3
"""Tests for the commit identity and message audit (K-07 and K-08). No network is used.

The audit runs the same rule code as the decision. The fixtures are GitHub REST
commit lists, the same shape the workflow downloads.
Run: python3 -I -m unittest discover -s birlestirme/tests
"""
import contextlib
import io
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import pr_karar  # noqa: E402

GOOD = os.path.join(HERE, "ornekler", "iyi-commitler.json")
BAD = os.path.join(HERE, "ornekler", "kotu-commitler.json")
WORKFLOW = os.path.join(os.path.dirname(ROOT), ".github", "workflows", "kimlik-denetimi.yml")
CI = os.path.join(os.path.dirname(ROOT), ".github", "workflows", "ci.yml")


def load(path):
    with open(path, encoding="utf-8") as fh:
        return [pr_karar.commit_from_api(c) for c in json.load(fh)]


def run_cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = pr_karar.main(list(args))
    return code, out.getvalue()


class Audit(unittest.TestCase):
    def setUp(self):
        self.settings = pr_karar.load_settings()

    def test_01_good_samples_have_no_violation(self):
        self.assertEqual(pr_karar.commit_violations(load(GOOD), self.settings), [])

    def test_02_merged_pull_request_commit_is_the_only_github_exception(self):
        merge = [c for c in load(GOOD) if c["message"].startswith("Merge pull request")]
        self.assertEqual(merge[0]["committer_name"], "GitHub")
        self.assertEqual(pr_karar.commit_violations(merge, self.settings), [])

    def test_03_every_bad_sample_is_found(self):
        found = {v["commit"]: v["rule"] for v in pr_karar.commit_violations(load(BAD), self.settings)}
        self.assertEqual(found, {"b1b1b1b1": "K-08", "b2b2b2b2": "K-08", "b3b3b3b3": "K-07", "b4b4b4b4": "K-08"})

    def test_04_model_line_is_reported_with_its_text(self):
        model = [v for v in pr_karar.commit_violations(load(BAD), self.settings) if v["rule"] == "K-07"]
        self.assertEqual(model[0]["line"], "Model: Claude Opus 5.5")

    def test_05_decision_uses_the_same_rule_code(self):
        pr = {"repo": "x/y", "number": 1, "commits": load(BAD), "checks": [{"name": "a", "conclusion": "SUCCESS", "status": "COMPLETED"}],
              "merge_state": "CLEAN", "mergeable": "MERGEABLE"}
        first = pr_karar.commit_violations(load(BAD), self.settings)[0]
        self.assertEqual(pr_karar.decide(pr, self.settings)["rule"], first["rule"])

    def test_06_rule_file_starts_in_report_mode(self):
        self.assertEqual(self.settings["commit_audit_mode"], "rapor")

    def test_07_report_mode_lists_violations_but_does_not_stop(self):
        code, out = run_cli("denetim", "--commits", BAD, "--mode", "rapor")
        self.assertEqual(code, 0)
        self.assertIn("K-07", out)
        self.assertIn("K-08", out)
        self.assertIn("b3b3b3b3", out)

    def test_08_stop_mode_fails_on_violation(self):
        code, out = run_cli("denetim", "--commits", BAD, "--mode", "durdur")
        self.assertEqual(code, 1)
        self.assertIn("::error", out)

    def test_09_stop_mode_passes_good_samples(self):
        code, out = run_cli("denetim", "--commits", GOOD, "--mode", "durdur")
        self.assertEqual(code, 0)
        self.assertIn("İhlal yok", out)

    def test_10_mode_defaults_to_the_rule_file(self):
        code, out = run_cli("denetim", "--commits", BAD)
        self.assertEqual(code, 0)
        self.assertIn("rapor", out)

    def test_11_unknown_mode_is_refused(self):
        with self.assertRaises(SystemExit):
            run_cli("denetim", "--commits", GOOD, "--mode", "belki")

    def test_12_workflow_is_callable_and_holds_no_rule_copy(self):
        with open(WORKFLOW, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("workflow_call", text)
        self.assertIn("pr_karar.py denetim", text)
        lowered = text.lower()
        for pattern in self.settings["forbidden_commit_line_patterns"] + [self.settings["allowed_author_email"].lower(), "merge pull request"]:
            self.assertNotIn(pattern.replace("\\s*", "").replace("^", ""), lowered)

    def test_13_metaops_ci_calls_the_audit_on_pull_requests(self):
        with open(CI, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("./.github/workflows/kimlik-denetimi.yml", text)

    def test_14_paginated_download_is_joined(self):
        import tempfile
        with open(BAD, encoding="utf-8") as fh:
            pages = json.load(fh)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
            tmp.write(json.dumps(pages[:2]) + "\n" + json.dumps(pages[2:]))
        try:
            self.assertEqual(len(pr_karar.read_commit_pages(tmp.name)), len(pages))
        finally:
            os.unlink(tmp.name)


if __name__ == "__main__":
    unittest.main()
