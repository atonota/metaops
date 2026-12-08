#!/usr/bin/env python3
"""The onay-kapisi CI check (AJA-7239).

PR 80 and PR 88 merged without the SecOps approval. The check fails a pull
request that changes a K-09 path when its newest commit has no valid
`secops/approval` status. No network is used: pr_karar.gh is replaced.

Run: python3 -I -m unittest discover -s birlestirme/tests -p test_onay_kapisi.py
"""
import contextlib
import io
import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import onay_kapisi  # noqa: E402
import pr_karar  # noqa: E402

REPO = "karacaismail/metaops"
HEAD = "a" * 40
NUMBER = 80
FILES_PATH = "repos/%s/pulls/%d/files?per_page=100" % (REPO, NUMBER)
STATUS_PATH = "repos/%s/commits/%s/status?per_page=100" % (REPO, HEAD)


def approval(state="success", number=NUMBER, base="main"):
    return {"context": "secops/approval", "state": state,
            "description": pr_karar.secops_description(number, base)}


def fake_gh(files, statuses, head=HEAD):
    """Answer the three reads of the check like GitHub does."""
    calls = []

    def gh(*args):
        calls.append(args)
        if args[:2] == ("api", FILES_PATH):
            return [[{"filename": name, "status": "modified"} for name in files]]
        if args[:2] == ("pr", "view"):
            return {"headRefOid": head}
        if args[:2] == ("api", STATUS_PATH):
            return {"sha": HEAD, "total_count": len(statuses), "statuses": statuses}
        raise AssertionError("beklenmeyen gh çağrısı: %r" % (args,))
    return gh, calls


def run(files, statuses, head=HEAD):
    gh, calls = fake_gh(files, statuses, head)
    out = io.StringIO()
    with patch.object(pr_karar, "gh", gh), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = onay_kapisi.main([REPO, "--pr", str(NUMBER), "--head", HEAD, "--base", "main"])
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    return code, out.getvalue(), calls


class OnayKapisi(unittest.TestCase):
    def test_approved_head_passes(self):
        code, out, _ = run([".github/workflows/ci.yml"], [approval()])
        self.assertEqual(code, 0, out)
        self.assertIn("onaylı", out)

    def test_unapproved_head_fails(self):
        code, out, _ = run([".github/workflows/ci.yml", "README.md"], [])
        self.assertEqual(code, 1, out)
        self.assertIn(".github/workflows/ci.yml", out)

    def test_failed_approval_fails(self):
        code, out, _ = run([".github/workflows/ci.yml"], [approval("failure")])
        self.assertEqual(code, 1, out)

    def test_approval_of_another_pr_fails(self):
        code, out, _ = run(["birlestirme/pr_karar.py"], [approval(number=81)])
        self.assertEqual(code, 1, out)

    def test_cut_status_list_fails(self):
        gh, _ = fake_gh([".github/workflows/ci.yml"], [approval()])

        def cut(*args):
            answer = gh(*args)
            if args[:2] == ("api", STATUS_PATH):
                answer["total_count"] = 150
            return answer
        out = io.StringIO()
        with patch.object(pr_karar, "gh", cut), contextlib.redirect_stdout(out):
            code = onay_kapisi.main([REPO, "--pr", str(NUMBER), "--head", HEAD, "--base", "main"])
        self.assertEqual(code, 1, out.getvalue())

    def test_pr_outside_k09_passes_without_reading_status(self):
        code, out, calls = run(["README.md", "nobet/engel.py"], [])
        self.assertEqual(code, 0, out)
        self.assertNotIn(("api", STATUS_PATH), [call[:2] for call in calls])

    def test_head_moved_while_reading_fails(self):
        code, out, _ = run([".github/workflows/ci.yml"], [approval()], head="b" * 40)
        self.assertNotEqual(code, 0, out)

    def test_uses_k09_list_of_decision_script(self):
        # The path list is not copied. kurallar.json decides what is risky.
        code, _, _ = run(["birlestirme/kurallar.json"], [])
        self.assertEqual(code, 1)
        with patch.object(pr_karar, "risky_changed_paths", return_value=set()):
            code, _, _ = run(["birlestirme/kurallar.json"], [])
        self.assertEqual(code, 0)


class Workflow(unittest.TestCase):
    """The workflow runs the check and removes the label on a new commit."""

    @classmethod
    def setUpClass(cls):
        root = os.path.dirname(os.path.dirname(HERE))
        with open(os.path.join(root, ".github", "workflows", "onay-kapisi.yml"), encoding="utf-8") as fh:
            cls.text = fh.read()

    def test_job_name_and_triggers(self):
        self.assertIn("name: onay-kapisi\n", self.text)
        for event in ("synchronize", "labeled", "unlabeled", "opened", "reopened"):
            self.assertIn(event, self.text)
        self.assertIn("branches: [main]", self.text)
        self.assertNotIn("pull_request_target", self.text)

    def test_new_commit_removes_label(self):
        self.assertIn("github.event.action == 'synchronize'", self.text)
        self.assertIn("labels/secops-onay", self.text)
        self.assertIn("-X DELETE", self.text)

    def test_runs_the_check_script(self):
        self.assertIn("birlestirme/onay_kapisi.py", self.text)
        self.assertIn("github.event.pull_request.head.sha", self.text)

    def test_no_cancel_in_progress(self):
        # A cancelled run counts as a failed check in pr_karar.py.
        # A concurrency group cancels a waiting run, so the workflow has none.
        self.assertNotIn("concurrency:", self.text)


if __name__ == "__main__":
    unittest.main()
