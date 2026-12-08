#!/usr/bin/env python3
"""Only the newest run of a check with the same name counts (AJA-7340).

GitHub keeps every run of a check in `statusCheckRollup`. An old red run must
not hide a newer green run. A newer red run still counts. No network is used.

Run: python3 -I -m unittest discover -s birlestirme/tests
"""
import copy
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import pr_karar  # noqa: E402

ME = "35493655+karacaismail@users.noreply.github.com"
HEAD = "7" * 40
GREEN = {"__typename": "CheckRun", "name": "build-and-test", "workflowName": "CI",
         "conclusion": "SUCCESS", "status": "COMPLETED",
         "startedAt": "2026-12-07T14:29:43Z", "completedAt": "2026-12-07T14:31:12Z"}


def run(conclusion, started=None, completed=None, name="onay-kapisi", workflow="Onay kapısı", status="COMPLETED"):
    item = {"__typename": "CheckRun", "name": name, "workflowName": workflow,
            "conclusion": conclusion, "status": status}
    if started:
        item["startedAt"] = started
    if completed:
        item["completedAt"] = completed
    return item


def settings():
    with open(os.path.join(os.path.dirname(HERE), "kurallar.json"), encoding="utf-8") as fh:
        return copy.deepcopy(json.load(fh)["settings"])


def pull(checks, **override):
    pr = {
        "repo": "metafrappe/backend", "number": 116, "title": "K-09 yolu", "head": HEAD, "base": "main",
        "is_draft": False, "mergeable": "MERGEABLE", "merge_state": "CLEAN",
        "labels": ["auto-merge", "secops-onay"], "checks": checks, "paths": [".github/workflows/ci.yml"],
        "commits": [{"oid": HEAD, "message": "Bir iş", "author_emails": [ME],
                     "committed_at": "2026-12-07T14:00:00Z"}],
        "approval_labelled_at": "2026-12-07T15:42:00Z", "propr_verdict": "ready", "secops_at_head": True,
    }
    pr.update(override)
    return pr


OLD_RED = run("FAILURE", "2026-12-07T14:29:43Z", "2026-12-07T14:29:49Z")
NEW_GREEN = run("SUCCESS", "2026-12-07T15:42:26Z", "2026-12-07T15:42:38Z")


class LatestChecks(unittest.TestCase):
    def test_old_red_run_is_dropped_when_a_newer_run_is_green(self):
        latest = pr_karar.latest_checks([OLD_RED, GREEN, NEW_GREEN])
        self.assertEqual(latest, [GREEN, NEW_GREEN])

    def test_newer_red_run_still_counts(self):
        new_red = run("FAILURE", "2026-12-07T15:42:26Z", "2026-12-07T15:42:38Z")
        old_green = run("SUCCESS", "2026-12-07T14:29:43Z", "2026-12-07T14:29:49Z")
        self.assertEqual(pr_karar.latest_checks([new_red, old_green]), [new_red])

    def test_completed_at_is_used_when_started_at_is_missing(self):
        old = run("FAILURE", completed="2026-12-07T14:29:49Z")
        new = run("SUCCESS", completed="2026-12-07T15:42:38Z")
        self.assertEqual(pr_karar.latest_checks([new, old]), [new])

    def test_group_with_an_untimed_run_keeps_every_run(self):
        untimed = run("FAILURE")
        self.assertEqual(pr_karar.latest_checks([untimed, NEW_GREEN]), [untimed, NEW_GREEN])

    def test_same_name_in_another_workflow_is_a_different_check(self):
        other = run("FAILURE", "2026-12-07T14:00:00Z", "2026-12-07T14:01:00Z", workflow="Başka")
        self.assertEqual(pr_karar.latest_checks([other, NEW_GREEN]), [other, NEW_GREEN])

    def test_unnamed_runs_are_kept(self):
        a = {"conclusion": "FAILURE", "status": "COMPLETED", "startedAt": "2026-12-07T14:00:00Z"}
        b = {"conclusion": "SUCCESS", "status": "COMPLETED", "startedAt": "2026-12-07T15:00:00Z"}
        self.assertEqual(pr_karar.latest_checks([a, b]), [a, b])

    def test_status_contexts_are_grouped_by_context(self):
        old = {"__typename": "StatusContext", "context": "secops/approval", "state": "FAILURE",
               "startedAt": "2026-12-07T14:00:00Z"}
        new = {"__typename": "StatusContext", "context": "secops/approval", "state": "SUCCESS",
               "startedAt": "2026-12-07T15:42:19Z"}
        self.assertEqual(pr_karar.latest_checks([old, new]), [new])


class DecideUsesLatestRun(unittest.TestCase):
    """PR 116: onay-kapisi was red, then green after the SecOps approval."""

    def test_pr_116_does_not_wait_with_k04_after_the_approval(self):
        result = pr_karar.decide(pull([OLD_RED, GREEN, NEW_GREEN]), settings())
        self.assertNotEqual(result["rule"], "K-04")
        self.assertNotEqual(result["rule"], "K-03")

    def test_pr_116_order_does_not_matter(self):
        result = pr_karar.decide(pull([NEW_GREEN, GREEN, OLD_RED]), settings())
        self.assertNotIn(result["rule"], ("K-03", "K-04"))

    def test_newer_red_build_goes_to_the_author(self):
        old_green = run("SUCCESS", "2026-12-07T14:00:00Z", "2026-12-07T14:05:00Z", name="build-and-test", workflow="CI")
        new_red = run("FAILURE", "2026-12-07T15:00:00Z", "2026-12-07T15:05:00Z", name="build-and-test", workflow="CI")
        result = pr_karar.decide(pull([old_green, new_red, NEW_GREEN]), settings())
        self.assertEqual(result["rule"], "K-03")
        self.assertEqual(result["checks"], ["build-and-test"])

    def test_newer_running_check_waits(self):
        running = run("", "2026-12-07T16:00:00Z", status="IN_PROGRESS", name="build-and-test", workflow="CI")
        result = pr_karar.decide(pull([GREEN, running, NEW_GREEN]), settings())
        self.assertEqual(result["rule"], "K-04")

    def test_queued_run_with_zero_time_waits(self):
        """gh writes 0001-01-01T00:00:00Z for a queued run. That is no time (AJA-7342)."""
        zero = "0001-01-01T00:00:00Z"
        queued = run("", zero, zero, status="QUEUED", name="build-and-test", workflow="CI")
        result = pr_karar.decide(pull([GREEN, queued, NEW_GREEN]), settings())
        self.assertEqual(result["rule"], "K-04")

    def test_zero_time_counts_as_no_time(self):
        zero = "0001-01-01T00:00:00Z"
        queued = run("", zero, zero, status="QUEUED")
        self.assertEqual(pr_karar.latest_checks([OLD_RED, queued, NEW_GREEN]), [OLD_RED, queued, NEW_GREEN])


if __name__ == "__main__":
    unittest.main()
