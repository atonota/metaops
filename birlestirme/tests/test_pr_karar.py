#!/usr/bin/env python3
"""Tests for the pure decision function of pr_karar.py. No network is used.

Run: python3 -I -m unittest discover -s birlestirme/tests
"""
import contextlib
import copy
import io
import json
import os
import sys
import unittest
from unittest.mock import patch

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

    def test_02_conflict_goes_to_the_author_not_to_propr(self):
        result = pr_karar.decide(pull(mergeable="CONFLICTING", merge_state="DIRTY"), settings())
        self.assertEqual(result["rule"], "K-02")
        self.assertEqual(result["owner"], "Geliştirici")
        self.assertIn("git merge origin/main", result["action"])
        self.assertIn("ProPR çakışma çözmez", result["action"])

    def test_02b_rule_file_and_script_agree_on_conflict_owner(self):
        with open(os.path.join(os.path.dirname(HERE), "kurallar.json"), encoding="utf-8") as fh:
            rules = json.load(fh)
        k02 = next(r for r in rules["decision_table"]["rules"] if r["id"] == "K-02")
        self.assertEqual(k02["owner"], "developer")
        propr = next(r for r in rules["roles"] if r["id"] == "propr")
        self.assertFalse(any("çözmeyi dener" in line for line in propr["does"]))
        self.assertIn("T-11", [r["id"] for r in rules["derived_rules"]["items"]])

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

    def test_08b_github_committer_on_branch_update_commit_is_rejected(self):
        commits = [{"oid": "9a", "message": "Merge branch 'main' into pc/x", "author_emails": [ME],
                    "committer_email": "noreply@github.com", "committer_name": "GitHub", "committed_at": "2026-11-28T10:00:00Z"}]
        result = pr_karar.decide(pull(commits=commits), settings())
        self.assertEqual(result["rule"], "K-08")
        self.assertEqual(result["commit"], "9a")

    def test_08c_github_committer_on_merged_pull_request_commit_is_accepted(self):
        commits = [{"oid": "9b", "message": "Merge pull request #6 from metafrappe/pc/y", "author_emails": [ME],
                    "committer_email": "noreply@github.com", "committer_name": "GitHub", "committed_at": "2026-11-28T10:00:00Z"}]
        self.assertNotEqual(self.rule(pull(commits=commits)), "K-08")

    def test_08d_foreign_committer_is_rejected(self):
        commits = [{"oid": "9c", "message": "x", "author_emails": [ME], "committer_email": "pane@example.com",
                    "committer_name": "Pane", "committed_at": "2026-11-28T10:00:00Z"}]
        self.assertEqual(self.rule(pull(commits=commits)), "K-08")

    def test_08e_own_committer_is_accepted(self):
        commits = [{"oid": "9d", "message": "x", "author_emails": [ME], "committer_email": ME,
                    "committer_name": "karacaismail", "committed_at": "2026-11-28T10:00:00Z"}]
        self.assertNotEqual(self.rule(pull(commits=commits)), "K-08")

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

    def test_14_github_folder_is_protected_like_propr_config(self):
        # ProPR's workflow.yml in metafrappe repos protects .github/** too (AJA-3129).
        pr = pull(paths=[".github/workflows/ci.yml"], labels=["auto-merge", "secops-onay"], propr_verdict="blocked")
        result = pr_karar.decide(pr, settings(propr_merge_access="ready"))
        self.assertEqual(result["rule"], "K-14")
        self.assertIn("--match-head-commit abc123", result["command"])

    def test_15_gh_is_used_while_propr_access_is_pending(self):
        result = pr_karar.decide(pull(), settings(propr_merge_access="pending"))
        self.assertEqual(result["rule"], "K-15")
        self.assertIn("--match-head-commit abc123", result["command"])

    def test_16_red_main_stops_every_merge(self):
        self.assertEqual(self.rule(pull(), main_ci_red=True), "K-16")
        self.assertEqual(self.rule(pull(repo="metafrappe/safeboard", propr_verdict=None), main_ci_red=True), "K-16")

    def test_16b_revert_that_restores_last_green_main_is_not_stopped(self):
        restoring = pull(restores_green_main=True)
        result = pr_karar.decide(restoring, settings(), main_ci_red=True)
        self.assertEqual(result["rule"], "K-15")
        self.assertIn("--match-head-commit abc123", result["command"])
        self.assertIn("son yeşil", result["action"])
        outside = pr_karar.decide(pull(repo="metafrappe/safeboard", propr_verdict=None, restores_green_main=True),
                                  settings(), main_ci_red=True)
        self.assertEqual(outside["rule"], "K-14")

    def test_16c_restoring_pull_request_still_needs_every_earlier_gate(self):
        unlabelled = pull(labels=[], approval_labelled_at=None, propr_verdict=None, restores_green_main=True)
        self.assertEqual(self.rule(unlabelled, main_ci_red=True), "K-10")
        red_check = pull(checks=[{"name": "ci", "conclusion": "FAILURE", "status": "COMPLETED"}], restores_green_main=True)
        self.assertEqual(self.rule(red_check, main_ci_red=True), "K-03")

    def test_16d_last_green_main_commit_ignores_commits_with_any_failed_run(self):
        runs = [
            {"head_sha": "red1", "conclusion": "failure"},
            {"head_sha": "red1", "conclusion": "success"},
            {"head_sha": "mix2", "conclusion": "success"},
            {"head_sha": "mix2", "conclusion": "cancelled"},
            {"head_sha": "good3", "conclusion": "success"},
            {"head_sha": "old4", "conclusion": "success"},
        ]
        self.assertEqual(pr_karar.last_green_main_sha(runs), "good3")
        self.assertIsNone(pr_karar.last_green_main_sha([{"head_sha": "x", "conclusion": "failure"}]))
        self.assertIsNone(pr_karar.last_green_main_sha([]))

    def test_19_merged_pull_request_has_no_work_and_names_the_merge_commit(self):
        # metaops PR #8 merged on 29 November 2026. GitHub then reports UNKNOWN mergeability (AJA-3269).
        merge = "432223bab7c439a14a034a89045216faca254f92"
        result = pr_karar.decide(pull(state="MERGED", merge_commit=merge, mergeable="UNKNOWN", merge_state="UNKNOWN"), settings())
        self.assertEqual(result["rule"], "K-19")
        self.assertIn("PR birleşmiş, iş yok", result["action"])
        self.assertEqual(result["merge_commit"], merge)
        self.assertIn(merge, result["action"])

    def test_19b_closed_pull_request_has_no_work(self):
        result = pr_karar.decide(pull(state="CLOSED", mergeable="UNKNOWN", merge_state="UNKNOWN"), settings())
        self.assertEqual(result["rule"], "K-19")
        self.assertIn("PR kapalı, iş yok", result["action"])
        self.assertNotIn("merge_commit", result)

    def test_19c_state_is_checked_before_every_other_rule(self):
        for extra in ({"is_draft": True}, {"mergeable": "CONFLICTING"}, {"checks": []}, {"labels": []}):
            for state in ("MERGED", "CLOSED"):
                self.assertEqual(self.rule(pull(state=state, **extra)), "K-19")
        self.assertEqual(self.rule(pull(state="MERGED"), main_ci_red=True), "K-19")

    def test_19d_open_pull_request_keeps_its_decision(self):
        self.assertEqual(self.rule(pull(state="OPEN", merge_state="UNKNOWN")), "K-06")
        self.assertEqual(self.rule(pull(state="OPEN", is_draft=True)), "K-01")
        self.assertEqual(self.rule(pull(state="OPEN")), self.rule(pull()))

    def test_19e_rule_file_lists_k19_first(self):
        with open(os.path.join(os.path.dirname(HERE), "kurallar.json"), encoding="utf-8") as fh:
            rules = json.load(fh)["decision_table"]["rules"]
        self.assertEqual(rules[0]["id"], "K-19")
        self.assertEqual(rules[0]["owner"], "none")

    def test_17_no_decision_ever_asks_the_user(self):
        samples = [pull(), pull(is_draft=True), pull(merge_state="UNKNOWN"), pull(labels=[], approval_labelled_at=None),
                   pull(paths=[".github/x.yml"]), pull(propr_verdict="blocked"), pull(checks=[]),
                   pull(state="MERGED", merge_commit="abc"), pull(state="CLOSED")]
        for sample in samples:
            result = pr_karar.decide(sample, settings())
            text = (result["action"] + " " + result["owner"]).lower()
            self.assertNotIn("kullanıcı", text)
            self.assertNotIn("müşteri", text)


class CorrectedRevert(unittest.TestCase):
    def run_decision(self, *, changed_files=None, checks=None, behind=0,
                     matching_commit=True, exact=False, pr_checks=GREEN, forward_fix=None, path="apps/model/renamed.py",
                     ci_inputs=("scripts/ci/**",)):
        repo = "metafrappe/backend"
        main, green, revert, head = (digit * 40 for digit in "1234")
        green_tree, corrected_tree = (digit * 40 for digit in "56")
        root = f"repos/{repo}"
        raw = {"number": 149, "mergeStateStatus": "CLEAN", "mergeable": "MERGEABLE"}
        pr = pull(repo=repo, number=149, head=head, title="Geri alma",
                  checks=pr_checks, commits=[{"oid": revert}, {"oid": head}])
        if changed_files is None:
            changed_files = [{"filename": path, "status": "modified"}]
        responses = {
            f"{root}/branches/main": {"commit": {"sha": main}},
            f"{root}/compare/main...{head}": {"behind_by": behind},
            f"{root}/actions/runs?branch=main&status=completed&per_page=40": {
                "workflow_runs": [{"head_sha": green, "conclusion": "success"}],
            },
            f"{root}/git/commits/{green}": {"tree": {"sha": green_tree}},
            f"{root}/git/commits/{head}": {
                "tree": {"sha": green_tree if exact else corrected_tree},
            },
            f"{root}/compare/{main}...{head}": {"behind_by": behind, "total_commits": 2,
                "commits": [
                    {"sha": revert, "commit": {"tree": {
                        "sha": green_tree if matching_commit else corrected_tree}}},
                    {"sha": head, "commit": {"tree": {"sha": corrected_tree}}},
                ]},
            f"{root}/compare/{green}...{main}": {
                "behind_by": 0, "files": [{"filename": path, "status": "modified"}],
            },
            f"{root}/compare/{green}...{head}": {"behind_by": 0, "files": changed_files},
        }

        def github(command, target, *args):
            return raw if command == "pr" else responses[target]

        output = io.StringIO()
        config = settings(propr_repositories=[])
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys, "argv", ["pr_karar.py", repo, "--pr", "149", "--json"]))
            for name, value in {
                "gh_token": "",
                "load_settings": config,
                "normalize": pr,
                "paperclip_evidence": "accepted",
                "qa_at_head": True,
                "main_is_red": True,
                "commit_checks": [{"status": "completed", "conclusion": "success"}]
                if checks is None else checks,
                "forward_fix_evidence": forward_fix or {},
                "protected_ci_inputs": ci_inputs,
            }.items():
                stack.enter_context(patch.object(pr_karar, name, return_value=value))
            stack.enter_context(patch.object(pr_karar, "gh", side_effect=github))
            stack.enter_context(contextlib.redirect_stdout(output))
            pr_karar.main()
        return json.loads(output.getvalue())[0]

    def test_corrected_revert_allows_merge(self):
        result = self.run_decision()
        self.assertEqual(result["rule"], "K-14")
        self.assertIn("gh pr merge 149", result["command"])

    def test_ineligible_corrected_reverts_stay_blocked(self):
        for name, inputs in {
            "unrelated": {"changed_files": [{"filename": "other.py", "status": "modified"}]},
            "added": {"changed_files": [{"filename": "new.py", "status": "added"}]},
            "copied": {"changed_files": [{"filename": "apps/model/renamed.py", "status": "copied"}]},
            "red": {"checks": [{"status": "completed", "conclusion": "failure"}]},
            "no checks": {"checks": []},
            "behind": {"behind": 1},
            "no revert": {"matching_commit": False},
            "missing CI input evidence": {"ci_inputs": ()},
        }.items():
            with self.subTest(name=name):
                self.assertEqual(self.run_decision(**inputs)["rule"], "K-16")

    def test_correction_cannot_weaken_checks(self):
        for path, file in {
            "tests/test_model.py": {"status": "modified", "patch": "@@ -1 +1 @@\n-assert ready()\n+pass",
                                    "additions": 1, "deletions": 1},
            "tests/test_removed.py": {"status": "removed", "patch": "@@ -1 +0,0 @@\n-assert ready()",
                                      "additions": 0, "deletions": 1},
            ".github/workflows/ci.yml": {"status": "modified"},
            "scripts/ci/runner.sh": {"status": "modified"},
        }.items():
            with self.subTest(path=path):
                result = self.run_decision(path=path, changed_files=[{"filename": path, **file}])
                self.assertEqual(result["rule"], "K-16")

    def test_existing_red_and_outdated_branch_decisions_keep_priority(self):
        red_checks = [{"status": "COMPLETED", "conclusion": "FAILURE"}]
        self.assertEqual(self.run_decision(pr_checks=red_checks)["rule"], "K-03")
        result = self.run_decision(behind=1, forward_fix={"behind": True})
        self.assertEqual(result["rule"], "K-05")

    def test_exact_revert_still_allows_merge(self):
        self.assertEqual(self.run_decision(exact=True, ci_inputs=())["rule"], "K-14")


if __name__ == "__main__":
    unittest.main()
