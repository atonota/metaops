#!/usr/bin/env python3
"""Tests for the pure decision function of pr_karar.py. No network is used.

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
GREEN = [{"name": "build-and-test", "conclusion": "SUCCESS", "status": "COMPLETED"}]


def settings(**override):
    with open(os.path.join(os.path.dirname(HERE), "kurallar.json"), encoding="utf-8") as fh:
        loaded = copy.deepcopy(json.load(fh)["settings"])
    loaded.update(override)
    return loaded


def pull(**override):
    pr = {
        "repo": "metafrappe/backend", "number": 7, "head": "abc123", "is_draft": False,
        "mergeable": "MERGEABLE", "merge_state": "CLEAN", "labels": ["auto-merge"], "checks": GREEN,
        "paths": ["apps/x/y.py"],
        "commits": [{"oid": "1111111122", "message": "Bir iş", "author_emails": [ME], "committed_at": "2026-11-28T10:00:00Z"}],
        "approval_labelled_at": "2026-11-28T12:00:00Z", "propr_verdict": "ready",
    }
    pr.update(override)
    return pr


class Decide(unittest.TestCase):
    def rule(self, pr, **kwargs):
        return pr_karar.decide(pr, kwargs.pop("settings", settings()), **kwargs)["rule"]

    def test_01_draft_waits(self):
        self.assertEqual(self.rule(pull(is_draft=True)), "K-01")

    def test_02_conflict_goes_to_propr(self):
        self.assertEqual(self.rule(pull(mergeable="CONFLICTING", merge_state="DIRTY")), "K-02")

    def test_03_red_check_goes_to_author_and_names_the_check(self):
        result = pr_karar.decide(pull(checks=[{"name": "naming", "conclusion": "FAILURE", "status": "COMPLETED"}]), settings())
        self.assertEqual(result["rule"], "K-03")
        self.assertEqual(result["checks"], ["naming"])

    def test_04_running_check_waits(self):
        self.assertEqual(self.rule(pull(checks=[{"name": "ci", "conclusion": "", "status": "IN_PROGRESS"}])), "K-04")

    def test_05_stale_branch_or_missing_ci_is_updated(self):
        self.assertEqual(self.rule(pull(merge_state="BLOCKED")), "K-05")
        self.assertEqual(self.rule(pull(checks=[])), "K-05")

    def test_06_unknown_state_is_retried(self):
        self.assertEqual(self.rule(pull(merge_state="UNKNOWN")), "K-06")

    def test_07_model_line_in_commit_message_is_rejected(self):
        commits = [{"oid": "2222222233", "message": "Düzeltme\n\nModel: Claude Opus 5.5", "author_emails": [ME], "committed_at": "2026-11-28T10:00:00Z"}]
        result = pr_karar.decide(pull(commits=commits), settings())
        self.assertEqual(result["rule"], "K-07")
        self.assertEqual(result["line"], "Model: Claude Opus 5.5")

    def test_07b_co_author_line_is_rejected_but_plain_word_model_is_not(self):
        with_trailer = [{"oid": "3", "message": "x\n\nCo-Authored-By: Bot <b@example.com>", "author_emails": [ME], "committed_at": "2026-11-28T10:00:00Z"}]
        self.assertEqual(self.rule(pull(commits=with_trailer)), "K-07")
        plain = [{"oid": "4", "message": "Veri modeli güncellendi", "author_emails": [ME], "committed_at": "2026-11-28T10:00:00Z"}]
        self.assertNotEqual(self.rule(pull(commits=plain)), "K-07")

    def test_08_foreign_author_is_rejected(self):
        commits = [{"oid": "5", "message": "x", "author_emails": ["bot@example.com"], "committed_at": "2026-11-28T10:00:00Z"}]
        self.assertEqual(self.rule(pull(commits=commits)), "K-08")

    def test_08b_github_committer_is_rejected_and_named(self):
        commits = [{"oid": "2f1cf32a99", "message": "x", "author_emails": [ME], "committer_email": "noreply@github.com",
                    "committed_at": "2026-11-28T10:00:00Z"}]
        result = pr_karar.decide(pull(commits=commits), settings())
        self.assertEqual(result["rule"], "K-08")
        self.assertEqual(result["field"], "committer: noreply@github.com")
        self.assertEqual(result["commit"], "2f1cf32a")
        self.assertIn("GitHub birleşme commit'i yerelde git merge ile yeniden kurulur.", result["action"])

    def test_08c_foreign_author_is_named_first(self):
        commits = [{"oid": "5", "message": "x", "author_emails": ["bot@example.com"], "committer_email": "noreply@github.com",
                    "committed_at": "2026-11-28T10:00:00Z"}]
        result = pr_karar.decide(pull(commits=commits), settings())
        self.assertEqual(result["rule"], "K-08")
        self.assertEqual(result["field"], "yazar: bot@example.com")
        self.assertNotIn("GitHub birleşme", result["action"])

    def test_08f_missing_author_email_is_rejected(self):
        commits = [{"oid": "9", "message": "x", "author_emails": [None], "committer_email": ME, "committed_at": "2026-11-28T10:00:00Z"}]
        result = pr_karar.decide(pull(commits=commits), settings())
        self.assertEqual((result["rule"], result["field"]), ("K-08", "yazar: e-posta yok"))

    def test_08d_own_author_and_committer_pass(self):
        commits = [{"oid": "6", "message": "x", "author_emails": [ME], "committer_email": ME, "committed_at": "2026-11-28T10:00:00Z"}]
        self.assertNotEqual(self.rule(pull(commits=commits)), "K-08")

    def test_08e_github_merge_commit_on_pr_branch_is_not_exempt(self):
        commits = [{"oid": "7", "message": "Merge pull request #6 from metafrappe/pc/x\n\nBir iş", "author_emails": [ME],
                    "committer_email": "noreply@github.com", "committed_at": "2026-11-28T10:00:00Z"}]
        self.assertEqual(self.rule(pull(commits=commits)), "K-08")

    def test_09_ci_file_change_needs_security_label(self):
        self.assertEqual(self.rule(pull(paths=[".github/workflows/ci.yml"])), "K-09")
        self.assertNotEqual(self.rule(pull(paths=[".github/workflows/ci.yml"], labels=["auto-merge", "secops-onay"])), "K-09")

    def test_10_missing_approval_label_needs_acceptance(self):
        self.assertEqual(self.rule(pull(labels=[], approval_labelled_at=None, propr_verdict=None)), "K-10")

    def test_11_new_commit_after_approval_drops_it(self):
        commits = [{"oid": "6", "message": "Yeni değişiklik", "author_emails": [ME], "committed_at": "2026-11-28T13:00:00Z"}]
        self.assertEqual(self.rule(pull(commits=commits)), "K-11")

    def test_11b_base_update_commit_keeps_the_approval(self):
        commits = [{"oid": "7", "message": "Birleştir: origin/main, dal güncellendi", "author_emails": [ME], "committed_at": "2026-11-28T13:00:00Z"},
                   {"oid": "8", "message": "Merge branch 'main' into pc/x", "author_emails": [ME], "committed_at": "2026-11-28T14:00:00Z"}]
        self.assertEqual(self.rule(pull(commits=commits)), "K-15")

    def test_12_propr_not_ready_goes_to_author(self):
        self.assertEqual(self.rule(pull(propr_verdict="blocked")), "K-12")

    def test_13_propr_merges_when_access_is_ready(self):
        self.assertEqual(self.rule(pull(), settings=settings(propr_merge_access="ready")), "K-13")

    def test_14_repository_outside_propr_is_merged_with_gh(self):
        result = pr_karar.decide(pull(repo="metafrappe/safeboard", propr_verdict=None), settings())
        self.assertEqual(result["rule"], "K-14")
        self.assertEqual(result["command"], "gh pr merge 7 -R metafrappe/safeboard --merge --match-head-commit abc123")

    def test_14b_propr_policy_file_is_merged_with_gh_after_security_label(self):
        pr = pull(paths=[".propr/workflow.yml"], labels=["auto-merge", "secops-onay"])
        self.assertEqual(self.rule(pr, settings=settings(propr_merge_access="ready")), "K-14")

    def test_15_gh_is_used_while_propr_access_is_pending(self):
        result = pr_karar.decide(pull(), settings(propr_merge_access="pending"))
        self.assertEqual(result["rule"], "K-15")
        self.assertIn("--match-head-commit abc123", result["command"])

    def test_16_red_main_stops_every_merge(self):
        self.assertEqual(self.rule(pull(), main_ci_red=True), "K-16")
        self.assertEqual(self.rule(pull(repo="metafrappe/safeboard", propr_verdict=None), main_ci_red=True), "K-16")

    def test_17_no_decision_ever_asks_the_user(self):
        samples = [pull(), pull(is_draft=True), pull(merge_state="UNKNOWN"), pull(labels=[], approval_labelled_at=None),
                   pull(paths=[".github/x.yml"]), pull(propr_verdict="blocked"), pull(checks=[])]
        for sample in samples:
            result = pr_karar.decide(sample, settings())
            text = (result["action"] + " " + result["owner"]).lower()
            self.assertNotIn("kullanıcı", text)
            self.assertNotIn("müşteri", text)


RAW = {"number": 1, "title": "Bir iş", "headRefOid": "abc", "isDraft": False, "mergeable": "MERGEABLE",
       "mergeStateStatus": "CLEAN", "labels": [], "statusCheckRollup": GREEN, "files": [{"path": "a.py"}]}


def api_commit(sha, committer="noreply@github.com"):
    return {"sha": sha, "commit": {"message": "Merge pull request #6 from x/y\n\nGövde",
                                   "author": {"email": ME, "date": "2026-11-28T09:00:00Z"},
                                   "committer": {"email": committer, "date": "2026-11-28T10:00:00Z"}}}


class Normalize(unittest.TestCase):
    def run_normalize(self, commits):
        calls = []

        def fake_gh(*args):
            calls.append(args)
            return commits

        original = pr_karar.gh
        pr_karar.gh = fake_gh
        try:
            return pr_karar.normalize("metafrappe/safeboard", RAW, settings(), "token"), calls
        finally:
            pr_karar.gh = original

    def test_reads_rest_commits_and_maps_fields(self):
        pr, calls = self.run_normalize([api_commit("2f1cf32a1234")])
        self.assertEqual(calls, [("api", "repos/metafrappe/safeboard/pulls/1/commits", "--paginate")])
        self.assertEqual(pr["commits"], [{"oid": "2f1cf32a1234", "message": "Merge pull request #6 from x/y\n\nGövde",
                                          "author_emails": [ME], "committer_email": "noreply@github.com",
                                          "committed_at": "2026-11-28T10:00:00Z"}])
        result = pr_karar.decide(pr, settings())
        self.assertEqual((result["rule"], result["commit"], result["field"]), ("K-08", "2f1cf32a", "committer: noreply@github.com"))

    def test_250_commits_stop_the_decision(self):
        with self.assertRaises(SystemExit) as raised:
            self.run_normalize([api_commit("%040d" % i, ME) for i in range(250)])
        self.assertEqual(str(raised.exception), "PR'da 250 ya da daha çok commit var. PR RTE'ye gider.")


if __name__ == "__main__":
    unittest.main()
