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
        "repo": "atonota/corecore", "number": 7, "head": "abc123", "is_draft": False,
        "mergeable": "MERGEABLE", "merge_state": "CLEAN", "labels": ["auto-merge"], "checks": GREEN,
        "paths": ["apps/x/y.py"],
        "commits": [{"oid": "1111111122", "message": "Bir iş", "author_emails": [ME], "committed_at": "2026-11-28T10:00:00Z"}],
        "approval_labelled_at": "2026-11-28T12:00:00Z", "propr_verdict": "ready",
    }
    pr.update(override)
    return pr


class RiskyPullFiles(unittest.TestCase):
    def decide_from_files(self, repo, pages, *, ultrafix=False, current_head="abc123"):
        config = settings(ultrafix_max_age_hours=None)
        raw = {
            "number": 7, "title": "Bir iş", "headRefOid": "abc123", "isDraft": False,
            "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN",
            "labels": [{"name": "ultrafix"}] if ultrafix else [],
            "statusCheckRollup": GREEN,
            "files": [{"path": item["filename"]} for page in pages for item in page],
        }

        def github(*args):
            if args[1] == f"repos/{repo}/pulls/7/files?per_page=100":
                return pages
            if args[:2] == ("pr", "view"):
                return {"headRefOid": current_head}
            return []

        with patch.object(pr_karar, "gh", side_effect=github):
            pr = pr_karar.normalize(repo, raw, config, None)
        return pr_karar.decide(pr, config)

    def test_corecore_source_change_requires_secops(self):
        path = "dev/ai_readiness/source.py"
        pages = [[{"filename": path, "status": "modified"}]]
        result = self.decide_from_files("atonota/corecore", pages)
        self.assertEqual(result["rule"], "K-09")
        self.assertEqual(result["paths"], [path])
        self.assertNotEqual(self.decide_from_files("karacaismail/metaops", pages)["rule"], "K-09")

    def test_old_risky_path_on_later_page_requires_secops(self):
        path = ".github/workflows/ci.yml"
        pages = [[{"filename": "README.md", "status": "modified"}],
                 [{"filename": "docs/ci.yml", "status": "renamed", "previous_filename": path}]]
        result = self.decide_from_files("atonota/corecore", pages)
        self.assertEqual(result["rule"], "K-09")
        self.assertEqual(result["paths"], [path])

    def test_renamed_risky_file_stops_ultrafix(self):
        path = "dev/ai_readiness/source.py"
        pages = [[{"filename": "dev/source.py", "status": "renamed", "previous_filename": path}]]
        result = self.decide_from_files("atonota/corecore", pages, ultrafix=True)
        self.assertEqual(result["rule"], "K-21")
        self.assertEqual(result["owner"], "Committer")
        self.assertEqual(result["paths"], [path])

    def test_renamed_exact_shared_path_requires_secops(self):
        path = "birlestirme/pr_karar.py"
        pages = [[{"filename": "birlestirme/karar.py", "status": "renamed", "previous_filename": path}]]
        result = self.decide_from_files("karacaismail/metaops", pages)
        self.assertEqual(result["rule"], "K-09")
        self.assertEqual(result["paths"], [path])

    def test_changed_head_stops_the_decision(self):
        pages = [[{"filename": "README.md", "status": "modified"}]]
        with self.assertRaisesRegex(SystemExit, "son commit'i değişti"):
            self.decide_from_files("atonota/corecore", pages, current_head="def456")

    def test_missing_old_path_stops_the_decision(self):
        pages = [[{"filename": "README.md", "status": "renamed"}]]
        with self.assertRaisesRegex(SystemExit, "eski yolunu vermedi"):
            self.decide_from_files("atonota/corecore", pages)

    def test_github_file_limit_stops_the_decision(self):
        page = [{"filename": f"docs/{index}.md", "status": "modified"} for index in range(100)]
        with self.assertRaisesRegex(SystemExit, "GitHub sınırına ulaştı"):
            self.decide_from_files("atonota/corecore", [page] * 30)


class Decide(unittest.TestCase):
    def rule(self, pr, **kwargs):
        return pr_karar.decide(pr, kwargs.pop("settings", settings()), **kwargs)["rule"]

    def test_01_draft_waits(self):
        self.assertEqual(self.rule(pull(is_draft=True)), "K-01")

    def test_02_conflict_goes_to_the_author_not_to_propr(self):
        """Keep the historical test ID. AJA-7082 reverses the old ownership rule."""
        result = pr_karar.decide(pull(mergeable="CONFLICTING", merge_state="DIRTY"), settings())
        self.assertEqual(result["rule"], "K-02")
        self.assertEqual(result["owner"], "ProPR")
        self.assertNotIn("command", result)
        self.assertNotIn("git merge", result["action"])
        self.assertIn("RTE", result["action"])

    def test_02b_rule_file_and_script_agree_on_conflict_owner(self):
        with open(os.path.join(os.path.dirname(HERE), "kurallar.json"), encoding="utf-8") as fh:
            rules = json.load(fh)
        k02 = next(r for r in rules["decision_table"]["rules"] if r["id"] == "K-02")
        self.assertEqual(k02["owner"], "propr")
        propr = next(r for r in rules["roles"] if r["id"] == "propr")
        self.assertIn("Çakışmayı çözer.", propr["does"])
        self.assertIn("T-11", [r["id"] for r in rules["derived_rules"]["items"]])

    def test_03_red_check_goes_to_author_and_names_the_check(self):
        result = pr_karar.decide(pull(checks=[{"name": "naming", "conclusion": "FAILURE", "status": "COMPLETED"}]), settings())
        self.assertEqual(result["rule"], "K-03")
        self.assertEqual(result["checks"], ["naming"])

    def test_04_running_check_waits(self):
        self.assertEqual(self.rule(pull(checks=[{"name": "ci", "conclusion": "", "status": "IN_PROGRESS"}])), "K-04")

    def test_05_stale_branch_or_missing_ci_is_updated(self):
        self.assertEqual(self.rule(pull(merge_state="BEHIND")), "K-05")
        self.assertEqual(self.rule(pull(merge_state="BLOCKED", behind=True)), "K-05")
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
        approved = pull(paths=[".github/workflows/ci.yml"], labels=["auto-merge", "secops-onay"], secops_at_head=True)
        self.assertNotEqual(self.rule(approved), "K-09")
        # The label alone is not enough. SecOps must have approved the newest commit (AJA-3989).
        self.assertEqual(self.rule({**approved, "secops_at_head": False}), "K-09")

    def test_10_missing_approval_label_needs_acceptance(self):
        self.assertEqual(self.rule(pull(labels=[], approval_labelled_at=None, propr_verdict=None)), "K-10")

    def test_11_new_commit_after_approval_drops_it(self):
        commits = [{"oid": "6", "message": "Yeni değişiklik", "author_emails": [ME], "committed_at": "2026-11-28T13:00:00Z"}]
        self.assertEqual(self.rule(pull(commits=commits)), "K-11")

    def test_11b_base_update_commit_keeps_the_approval(self):
        commits = [{"oid": "7", "message": "Birleştir: origin/main, dal güncellendi", "author_emails": [ME], "committed_at": "2026-11-28T13:00:00Z"},
                   {"oid": "8", "message": "Merge branch 'main' into pc/x", "author_emails": [ME], "committed_at": "2026-11-28T14:00:00Z"}]
        self.assertEqual(self.rule(pull(commits=commits)), "K-15")

    def test_11c_backend_update_keeps_the_approval(self):
        commits = [{
            "oid": "9", "message": "Merge branch 'origin/backend'",
            "author_emails": [ME], "committed_at": "2026-11-28T13:00:00Z",
        }]
        self.assertEqual(self.rule(pull(base="backend", commits=commits)), "K-15")

    def test_11d_main_update_drops_approval_for_backend_pr(self):
        commits = [{
            "oid": "9", "message": "Merge branch 'origin/main'",
            "author_emails": [ME], "committed_at": "2026-11-28T13:00:00Z",
        }]
        self.assertEqual(self.rule(pull(base="backend", commits=commits)), "K-11")

    def test_12_propr_not_ready_goes_to_author(self):
        self.assertEqual(self.rule(pull(propr_verdict="blocked")), "K-12")

    def test_13_propr_merges_when_access_is_ready(self):
        self.assertEqual(self.rule(pull(), settings=settings(propr_merge_access="ready")), "K-13")

    def test_14_repository_outside_propr_is_merged_with_gh(self):
        result = pr_karar.decide(pull(repo="metafrappe/safeboard", propr_verdict=None), settings())
        self.assertEqual(result["rule"], "K-14")
        self.assertEqual(result["command"], "gh pr merge 7 -R metafrappe/safeboard --merge --match-head-commit abc123")

    def test_old_and_new_repository_names_during_transfer(self):
        config = settings()
        for repo in ("metafrappe/backend", "metafrappe/frontend",
                     "atonota/corecore", "atonota/corecore-web", "atonota/safeboard"):
            with self.subTest(repo=repo):
                self.assertEqual(self.rule(pull(repo=repo, propr_verdict="blocked"), settings=config), "K-12")

    def test_safeboard_continues_when_propr_readiness_is_unavailable(self):
        repo = "atonota/safeboard"
        pr = pull(repo=repo, propr_verdict="unavailable")
        result = pr_karar.decide(pr, settings(propr_merge_access="pending"))
        self.assertEqual(result["rule"], "K-15")
        self.assertEqual(result["command"], "gh pr merge 7 -R atonota/safeboard --merge --match-head-commit abc123")

    def test_14b_propr_policy_file_is_merged_with_gh_after_security_label(self):
        pr = pull(paths=[".propr/workflow.yml"], labels=["auto-merge", "secops-onay"], secops_at_head=True)
        self.assertEqual(self.rule(pr, settings=settings(propr_merge_access="ready")), "K-14")

    def test_14_github_folder_is_protected_like_propr_config(self):
        # ProPR's workflow.yml in metafrappe repos protects .github/** too (AJA-3129).
        pr = pull(paths=[".github/workflows/ci.yml"], labels=["auto-merge", "secops-onay"], propr_verdict="blocked",
                  secops_at_head=True)
        result = pr_karar.decide(pr, settings(propr_merge_access="ready"))
        self.assertEqual(result["rule"], "K-14")
        self.assertIn("--match-head-commit abc123", result["command"])

    def test_15_gh_is_used_while_propr_access_is_pending(self):
        result = pr_karar.decide(pull(), settings(propr_merge_access="pending"))
        self.assertEqual(result["rule"], "K-15")
        self.assertIn("--match-head-commit abc123", result["command"])

    def test_16_red_main_stops_every_merge(self):
        self.assertEqual(self.rule(pull(), main_ci_red=True), "K-16")
        for repo in ("metafrappe/safeboard", "atonota/safeboard"):
            with self.subTest(repo=repo):
                self.assertEqual(self.rule(pull(repo=repo, propr_verdict=None), main_ci_red=True), "K-16")

    def test_16b_revert_that_restores_last_green_main_is_not_stopped(self):
        restoring = pull(restores_green_main=True)
        result = pr_karar.decide(restoring, settings(), main_ci_red=True)
        self.assertEqual(result["rule"], "K-15")
        self.assertIn("--match-head-commit abc123", result["command"])
        self.assertIn("son yeşil", result["action"])
        outside = pr_karar.decide(pull(repo="metafrappe/safeboard", propr_verdict=None, restores_green_main=True),
                                  settings(), main_ci_red=True)
        self.assertEqual(outside["rule"], "K-14")
        migrated = pull(repo="atonota/safeboard", propr_verdict=None, restores_green_main=True)
        self.assertEqual(self.rule(migrated, settings=settings(propr_merge_access="pending"), main_ci_red=True), "K-15")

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

    def test_19e_rule_file_lists_k19_right_after_k20(self):
        with open(os.path.join(os.path.dirname(HERE), "kurallar.json"), encoding="utf-8") as fh:
            rules = json.load(fh)["decision_table"]["rules"]
        self.assertEqual([rule["id"] for rule in rules[:2]], ["K-20", "K-19"])
        self.assertEqual(rules[1]["owner"], "none")

    def test_17_no_decision_ever_asks_the_user(self):
        samples = [pull(), pull(is_draft=True), pull(merge_state="UNKNOWN"), pull(labels=[], approval_labelled_at=None),
                   pull(paths=[".github/x.yml"]), pull(propr_verdict="blocked"), pull(checks=[]),
                   pull(state="MERGED", merge_commit="abc"), pull(state="CLOSED")]
        for sample in samples:
            result = pr_karar.decide(sample, settings())
            text = (result["action"] + " " + result["owner"]).lower()
            self.assertNotIn("kullanıcı", text)
            self.assertNotIn("müşteri", text)


def git_merge_target(action):
    import re
    return re.findall(r"git merge origin/[\w./-]+", action)


class TargetBranch(unittest.TestCase):
    """The decision follows the branch the pull request targets (AJA-3602)."""

    def test_t1_fields_ask_github_for_the_target_branch(self):
        self.assertIn("baseRefName", pr_karar.PR_FIELDS.split(","))

    def test_t1c_fields_keep_k19_state_fields(self):
        # K-19 needs state and mergeCommit; the AJA-3806 merge must not drop them.
        fields = pr_karar.PR_FIELDS.split(",")
        self.assertIn("state", fields)
        self.assertIn("mergeCommit", fields)

    def test_t1b_normalize_keeps_the_target_branch(self):
        raw = {"number": 7, "title": "x", "headRefOid": "a" * 40, "isDraft": False, "mergeable": "MERGEABLE",
               "mergeStateStatus": "CLEAN", "labels": [], "statusCheckRollup": [], "files": [],
               "baseRefName": "backend"}
        with patch.object(pr_karar, "gh", side_effect=[[], [], raw]):
            pr = pr_karar.normalize("atonota/corecore", raw, settings(), "fixture")
        self.assertEqual(pr["base"], "backend")

    def test_t2_backend_conflict_and_update_name_origin_backend(self):
        """Only the ordinary update names the target in a merge command."""
        conflict = pr_karar.decide(pull(base="backend", mergeable="CONFLICTING", merge_state="DIRTY"), settings())
        self.assertEqual(conflict["rule"], "K-02")
        self.assertEqual(conflict["owner"], "ProPR")
        self.assertEqual(git_merge_target(conflict["action"]), [])
        behind = pr_karar.decide(pull(base="backend", merge_state="BEHIND"), settings())
        self.assertEqual(behind["rule"], "K-05")
        self.assertEqual(git_merge_target(behind["action"]), ["git merge origin/backend"])
        self.assertNotIn("main", behind["action"])

    def test_t3_main_conflict_and_update_still_name_origin_main(self):
        for pr in (pull(base="main", mergeable="CONFLICTING", merge_state="DIRTY"), pull(merge_state="DIRTY")):
            result = pr_karar.decide(pr, settings())
            self.assertEqual(result["rule"], "K-02")
            self.assertEqual(result["owner"], "ProPR")
            self.assertEqual(git_merge_target(result["action"]), [])
        for pr in (pull(base="main", merge_state="BEHIND"), pull(merge_state="BEHIND")):
            result = pr_karar.decide(pr, settings())
            self.assertEqual(result["rule"], "K-05")
            self.assertEqual(git_merge_target(result["action"]), ["git merge origin/main"])

    def test_t4_target_branch_ci_is_read_for_k16(self):
        calls = []

        def fake_gh(*args):
            calls.append(args[1])
            return {"commit": {"sha": "c" * 40}}

        green = [{"status": "completed", "conclusion": "success"}]
        with patch.object(pr_karar, "gh", side_effect=fake_gh), \
                patch.object(pr_karar, "commit_checks", return_value=green):
            self.assertIs(pr_karar.base_is_red("atonota/corecore", "backend"), False)
        self.assertEqual(calls, ["repos/atonota/corecore/branches/backend"])

    def test_t4b_red_target_branch_stops_merge_and_names_the_branch(self):
        result = pr_karar.decide(pull(base="backend"), settings(), main_ci_red=True)
        self.assertEqual(result["rule"], "K-16")
        self.assertIn("backend dalının CI'ı kırmızı", result["action"])
        self.assertNotIn("main", result["action"])

    def test_t4c_each_target_branch_is_judged_by_its_own_ci(self):
        verdicts = {"main": True, "backend": False}
        with patch.object(pr_karar, "base_is_red", side_effect=lambda repo, base: verdicts[base]) as reader:
            cache = {}
            self.assertIs(pr_karar.red_for_base("r/x", "backend", cache), False)
            self.assertIs(pr_karar.red_for_base("r/x", "main", cache), True)
            self.assertIs(pr_karar.red_for_base("r/x", "backend", cache), False)
        self.assertEqual(reader.call_count, 2)

    def test_t4d_unreadable_target_ci_is_unknown(self):
        with patch.object(pr_karar, "base_is_red", side_effect=SystemExit("gh hata verdi")):
            self.assertIsNone(pr_karar.red_for_base("r/x", "backend", {}))

    def test_t5_blocked_is_k05_only_when_really_behind(self):
        self.assertEqual(self.rule(pull(merge_state="BLOCKED", behind=True)), "K-05")
        self.assertNotEqual(self.rule(pull(merge_state="BLOCKED", behind=False)), "K-05")
        self.assertNotEqual(self.rule(pull(merge_state="BLOCKED", behind=None)), "K-05")
        self.assertNotEqual(self.rule(pull(merge_state="BLOCKED")), "K-05")

    def test_t5b_behind_reads_the_target_branch_distance(self):
        seen = []

        def fake_gh(*args):
            seen.append(args[1])
            return {"behind_by": 3}

        with patch.object(pr_karar, "gh", side_effect=fake_gh):
            self.assertIs(pr_karar.behind_base("r/x", "backend", "a" * 40), True)
        self.assertEqual(seen, ["repos/r/x/compare/backend...%s" % ("a" * 40)])
        with patch.object(pr_karar, "gh", return_value={"behind_by": 0}):
            self.assertIs(pr_karar.behind_base("r/x", "backend", "a" * 40), False)
        with patch.object(pr_karar, "gh", side_effect=SystemExit("gh hata verdi")):
            self.assertIsNone(pr_karar.behind_base("r/x", "backend", "a" * 40))

    def test_t6_unsafe_target_name_is_never_sent_to_github(self):
        with patch.object(pr_karar, "gh", side_effect=AssertionError("gh çağrılmamalı")):
            for bad in ("main&per_page=1", "../x", "a b", "x?y", ""):
                self.assertIsNone(pr_karar.red_for_base("r/x", bad, {}))
                self.assertIsNone(pr_karar.behind_base("r/x", bad, "a" * 40))
                self.assertFalse(pr_karar.restores_green_main(pull(head="a" * 40, base=bad), ("b" * 40, "t"), bad))
                self.assertEqual(pr_karar.forward_fix_evidence(
                    pull(head="a" * 40, base=bad), ("scripts/ci/**",)), {})

    def rule(self, pr):
        return pr_karar.decide(pr, settings())["rule"]

    def test_t7_rule_history_has_the_script_fix_note(self):
        with open(os.path.join(os.path.dirname(HERE), "kurallar.md"), encoding="utf-8") as fh:
            history = fh.read().split("## Sürüm geçmişi", 1)[1]
        notes = [line for line in history.splitlines() if "AJA-3602" in line]
        self.assertEqual(len(notes), 1)
        self.assertIn("Betik düzeltmesi", notes[0])


BAD_NAMES = ("../x", "a b", "main;rm", "main$(id)")


class UnsafeTargetName(unittest.TestCase):
    """An unsafe target name never reaches a decision text (AJA-3650)."""

    def assertClean(self, result, bad):
        text = json.dumps(result, ensure_ascii=False)
        self.assertNotIn(bad, text)
        self.assertNotIn("git merge", text)

    def test_u1_conflict_k02_state_never_writes_the_name(self):
        for bad in BAD_NAMES:
            with self.subTest(bad=bad):
                result = pr_karar.decide(pull(base=bad, mergeable="CONFLICTING", merge_state="DIRTY"), settings())
                self.assertEqual(result["rule"], "K-06")
                self.assertEqual(result["owner"], "Team SAFe RTE")
                self.assertClean(result, bad)

    def test_u2_stale_k05_state_never_writes_the_name(self):
        for bad in BAD_NAMES:
            for pr in (pull(base=bad, merge_state="BEHIND"), pull(base=bad, merge_state="BLOCKED", behind=True),
                       pull(base=bad, checks=[])):
                with self.subTest(bad=bad, state=pr["merge_state"]):
                    result = pr_karar.decide(pr, settings())
                    self.assertEqual(result["rule"], "K-06")
                    self.assertClean(result, bad)

    def test_u3_red_target_k16_never_writes_the_name(self):
        for bad in BAD_NAMES:
            for pr in (pull(base=bad), pull(base=bad, merge_state="BEHIND"), pull(base=bad, restores_green_main=True)):
                with self.subTest(bad=bad):
                    result = pr_karar.decide(pr, settings(), main_ci_red=True)
                    self.assertEqual(result["rule"], "K-06")
                    self.assertClean(result, bad)
            self.assertNotIn(bad, json.dumps(pr_karar.blocked_main(bad), ensure_ascii=False))
            self.assertNotIn(bad, pr_karar.unverified_base_text(bad))

    def test_u4_main_and_backend_still_work(self):
        for good in ("main", "backend"):
            conflict = pr_karar.decide(pull(base=good, mergeable="CONFLICTING", merge_state="DIRTY"), settings())
            self.assertEqual(conflict["rule"], "K-02")
            self.assertEqual(git_merge_target(conflict["action"]), [])
            stale = pr_karar.decide(pull(base=good, merge_state="BEHIND"), settings())
            self.assertEqual(stale["rule"], "K-05")
            self.assertEqual(git_merge_target(stale["action"]), ["git merge origin/%s" % good])
            red = pr_karar.decide(pull(base=good), settings(), main_ci_red=True)
            self.assertEqual(red["rule"], "K-16")
            self.assertIn("%s dalının CI'ı kırmızı" % good, red["action"])
            self.assertIn("%s denetimleri" % good, pr_karar.unverified_base_text(good))
        self.assertEqual(pr_karar.decide(pull(base="main"), settings()), pr_karar.decide(pull(), settings()))


GIT_REJECTED_NAMES = (".x", "a/.b", "x.lock", "a..b", "a/b.lock", "x.", "a/", "/a", "a//b")


class ReviewFindings(unittest.TestCase):
    """The three findings of the AJA-3702 review (AJA-3714)."""

    def rule(self, pr):
        return pr_karar.decide(pr, settings())["rule"]

    def test_r1_blocked_without_checks_is_k05_only_when_behind(self):
        self.assertEqual(self.rule(pull(merge_state="BLOCKED", behind=True, checks=[])), "K-05")
        self.assertNotEqual(self.rule(pull(merge_state="BLOCKED", behind=False, checks=[])), "K-05")
        self.assertNotEqual(self.rule(pull(merge_state="BLOCKED", behind=None, checks=[])), "K-05")
        self.assertNotEqual(self.rule(pull(merge_state="BLOCKED", checks=[])), "K-05")

    def test_r1b_up_to_date_or_unknown_blocked_without_checks_is_retried(self):
        for behind in (False, None):
            with self.subTest(behind=behind):
                self.assertEqual(self.rule(pull(merge_state="BLOCKED", behind=behind, checks=[])), "K-06")

    def test_r1c_missing_ci_outside_blocked_is_still_k05(self):
        self.assertEqual(self.rule(pull(checks=[])), "K-05")
        self.assertEqual(self.rule(pull(merge_state="BEHIND", checks=[])), "K-05")

    def test_r2_git_rejected_names_never_reach_a_decision_text(self):
        for bad in GIT_REJECTED_NAMES:
            with self.subTest(bad=bad):
                self.assertFalse(pr_karar.safe_ref(bad))
                for pr in (pull(base=bad, mergeable="CONFLICTING", merge_state="DIRTY"),
                           pull(base=bad, merge_state="BEHIND"), pull(base=bad, checks=[])):
                    result = pr_karar.decide(pr, settings())
                    self.assertEqual(result["rule"], "K-06")
                    self.assertNotIn("git merge", json.dumps(result, ensure_ascii=False))
                self.assertNotIn(bad, json.dumps(pr_karar.blocked_main(bad), ensure_ascii=False))

    def test_r2b_old_bad_names_are_still_rejected_and_good_names_work(self):
        for bad in BAD_NAMES:
            self.assertFalse(pr_karar.safe_ref(bad))
        for good in ("main", "backend", "release/1.2", "pc/aja3602-hedef-dal", "v1.0"):
            self.assertTrue(pr_karar.safe_ref(good), good)

    def test_r3_version_note_says_main_means_the_target_branch(self):
        with open(os.path.join(os.path.dirname(HERE), "kurallar.md"), encoding="utf-8") as fh:
            history = fh.read().split("## Sürüm geçmişi", 1)[1]
        note = next(line for line in history.splitlines() if line.startswith("- 1.1.1:"))
        self.assertIn("`main` yazan yerde PR'ın hedef dalı anlaşılır.", note)
        for rule in ("K-02", "K-05", "K-16"):
            self.assertIn(rule, note)


class SecondReviewFindings(unittest.TestCase):
    """The two findings of the AJA-3721 review (AJA-3714)."""

    def test_s1_wrong_typed_distance_is_unknown(self):
        for value in (True, False, -1, -5, "3", 3.0, None, [], {}):
            with self.subTest(value=value):
                with patch.object(pr_karar, "gh", return_value={"behind_by": value}):
                    behind = pr_karar.behind_base("r/x", "backend", "a" * 40)
                self.assertIsNone(behind)
                pr = pull(merge_state="BLOCKED", behind=behind, checks=[])
                self.assertNotEqual(pr_karar.decide(pr, settings())["rule"], "K-05")

    def test_s1b_real_distances_still_work(self):
        for value, expected in ((0, False), (1, True), (7, True)):
            with patch.object(pr_karar, "gh", return_value={"behind_by": value}):
                self.assertIs(pr_karar.behind_base("r/x", "backend", "a" * 40), expected)

    def test_s2_dash_and_head_names_never_reach_a_decision_text(self):
        self.assertFalse(pr_karar.safe_ref("-"))
        self.assertEqual(pr_karar.branch_label("-"), "Hedef")
        for bad in ("-x", "HEAD", "--force"):
            with self.subTest(bad=bad):
                self.assertFalse(pr_karar.safe_ref(bad))
                self.assertEqual(pr_karar.branch_label(bad), "Hedef")
                for pr in (pull(base=bad, mergeable="CONFLICTING", merge_state="DIRTY"),
                           pull(base=bad, merge_state="BEHIND"), pull(base=bad, checks=[])):
                    result = pr_karar.decide(pr, settings())
                    self.assertEqual(result["rule"], "K-06")
                    self.assertNotIn(bad, json.dumps(result, ensure_ascii=False))
                self.assertNotIn(bad, json.dumps(pr_karar.blocked_main(bad), ensure_ascii=False))
                self.assertNotIn(bad, pr_karar.unverified_base_text(bad))

    def test_s2b_names_that_only_contain_dash_or_head_still_work(self):
        for good in ("main", "backend", "a-x", "HEADS", "feature/HEAD-fix", "x-y"):
            with self.subTest(good=good):
                self.assertTrue(pr_karar.safe_ref(good))

    def test_s3_lone_dash_gives_the_same_texts_as_an_unsafe_name(self):
        # A lone "-" also appears in rule ids like "K-06", so a plain text search cannot test it.
        # Its output must equal the output of "-x", which test_s2 already proves clean.
        for make in (lambda b: pull(base=b, mergeable="CONFLICTING", merge_state="DIRTY"),
                     lambda b: pull(base=b, merge_state="BEHIND"), lambda b: pull(base=b, checks=[])):
            with self.subTest(pr=make("-")):
                result = pr_karar.decide(make("-"), settings())
                self.assertEqual(result["rule"], "K-06")
                self.assertEqual(result, pr_karar.decide(make("-x"), settings()))
        red = pr_karar.decide(pull(base="-"), settings(), main_ci_red=True)
        self.assertEqual(red, pr_karar.decide(pull(base="-x"), settings(), main_ci_red=True))
        self.assertEqual(pr_karar.blocked_main("-"), pr_karar.blocked_main("-x"))
        self.assertEqual(pr_karar.unverified_base_text("-"), pr_karar.unverified_base_text("-x"))
        self.assertIn("Hedef dalının", pr_karar.blocked_main("-")["action"])
        self.assertTrue(pr_karar.unverified_base_text("-").startswith("Hedef denetimleri"))


class ThirdReviewFindings(unittest.TestCase):
    """Findings of the review in AJA-3768."""

    def test_v1_lone_dash_rule_is_checked_on_its_own_in_every_case(self):
        # Equal outputs can be wrong together. The rule code is checked separately.
        cases = ((pull(base="-", mergeable="CONFLICTING", merge_state="DIRTY"), False),
                 (pull(base="-", merge_state="BEHIND"), False),
                 (pull(base="-", checks=[]), False),
                 (pull(base="-"), True))
        for pr, red in cases:
            with self.subTest(pr=pr, red=red):
                self.assertEqual(pr_karar.decide(pr, settings(), main_ci_red=red)["rule"], "K-06")

    def test_v2_empty_target_name_is_not_main(self):
        for pr in (pull(base=""), pull(base="", merge_state="BEHIND"),
                   pull(base="", mergeable="CONFLICTING", merge_state="DIRTY")):
            with self.subTest(pr=pr):
                self.assertEqual(pr_karar.decide(pr, settings())["rule"], "K-06")
        raw = {"number": 7, "title": "x", "headRefOid": "a" * 40, "isDraft": False, "mergeable": "MERGEABLE",
               "mergeStateStatus": "CLEAN", "labels": [], "statusCheckRollup": [], "files": [],
               "baseRefName": ""}
        with patch.object(pr_karar, "gh", side_effect=[[], [], raw]):
            self.assertEqual(pr_karar.normalize("r/x", raw, settings(), "fixture")["base"], "")

    def test_v2b_empty_target_name_asks_github_nothing_about_a_branch(self):
        raw = {"number": 7, "title": "x", "headRefOid": "a" * 40, "isDraft": False, "mergeable": "MERGEABLE",
               "mergeStateStatus": "BLOCKED", "labels": [], "statusCheckRollup": GREEN, "files": [],
               "baseRefName": ""}
        asked = []

        def github(*args):
            asked.append(" ".join(args))
            if args[0] == "pr":
                return raw
            if args[1].endswith(("/commits", "/files?per_page=100")):
                return []
            raise AssertionError("dal sorulmamalı: %s" % args[1])

        output = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys, "argv", ["pr_karar.py", "r/x", "--pr", "7", "--json"]))
            stack.enter_context(patch.object(pr_karar, "gh_token", return_value=""))
            stack.enter_context(patch.object(pr_karar, "paperclip_evidence", return_value="unknown"))
            stack.enter_context(patch.object(pr_karar, "copy_status", return_value={"state": "current"}))
            stack.enter_context(patch.object(pr_karar, "gh", side_effect=github))
            stack.enter_context(contextlib.redirect_stdout(output))
            pr_karar.main()
        self.assertEqual(json.loads(output.getvalue())[0]["rule"], "K-06")
        self.assertFalse([a for a in asked if "branches/" in a or "compare/" in a or "branch=" in a], asked)

    def test_v3_missing_target_field_still_means_main(self):
        pr = pull(merge_state="BEHIND")
        pr.pop("base", None)
        result = pr_karar.decide(pr, settings())
        self.assertEqual(result["rule"], "K-05")
        self.assertIn("origin/main", result["action"])


HEAD = "4" * 40
LABELLED_AT = "2026-11-30T10:05:00Z"


def approval(state="success", number=149, base="main", sha=HEAD, **override):
    """The combined status answer of GitHub for a commit that SecOps judged."""
    answer = {"sha": sha, "total_count": 1, "statuses": [{
        "context": "secops/approval", "state": state,
        "description": "SecOps onayı: PR #%d, hedef %s" % (number, base),
    }]}
    answer.update(override)
    return answer


class CorrectedRevert(unittest.TestCase):
    def run_decision(self, *, changed_files=None, checks=None, behind=0,
                     matching_commit=True, exact=False, pr_checks=GREEN, forward_fix=None, path="apps/model/renamed.py",
                     ci_inputs=("scripts/ci/**",), status=None, labelled=False,
                     committed_at="2026-11-30T10:00:00Z", risky_paths=(), acceptance="accepted"):
        repo = "atonota/corecore"
        main, green, revert, head = (digit * 40 for digit in "1234")
        green_tree, corrected_tree = (digit * 40 for digit in "56")
        root = f"repos/{repo}"
        raw = {"number": 149, "mergeStateStatus": "CLEAN", "mergeable": "MERGEABLE"}
        pr = pull(repo=repo, number=149, head=head, title="Geri alma",
                  checks=pr_checks, commits=[{"oid": revert}, {
                      "oid": head, "committed_at": committed_at,
                  }])
        pr["paths"] = [path]
        if labelled:
            pr["labels"] = [*pr["labels"], "secops-onay"]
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
                "behind_by": 0, "files": [
                    {"filename": name, "status": "modified"}
                    for name in {path, *(file["previous_filename"] for file in changed_files
                                        if "previous_filename" in file)}
                ],
            },
            f"{root}/compare/{green}...{head}": {"behind_by": 0, "files": changed_files},
            # The label is always newer than 10:00 here. The label time must not decide anything.
            f"{root}/issues/149/events": [[{"event": "labeled", "label": {"name": "secops-onay"},
                                            "created_at": LABELLED_AT}]],
        }
        if status is not None:
            responses[f"{root}/commits/{head}/status?per_page=100"] = status
        self.calls = []

        def github(command, target, *args):
            self.calls.append(target)
            if command == "pr":
                return raw
            answer = responses[target]
            if isinstance(answer, BaseException):
                raise answer
            return answer

        output = io.StringIO()
        config = settings(propr_repositories=[], risky_paths=risky_paths)
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys, "argv", ["pr_karar.py", repo, "--pr", "149", "--json"]))
            for name, value in {
                "copy_status": {"state": "current"},
                "gh_token": "",
                "load_settings": config,
                "normalize": pr,
                "paperclip_evidence": acceptance,
                "qa_at_head": True,
                "base_is_red": True,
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

    PROTECTED = "scripts/ci/runner.sh"

    def protected(self, **inputs):
        file = {"filename": self.PROTECTED, "status": "modified", "patch": "@@ -1 +1 @@\n-old\n+new",
                "additions": 1, "deletions": 1}
        inputs.setdefault("labelled", True)
        return self.run_decision(path=self.PROTECTED, changed_files=[file], **inputs)

    def assertSecOps(self, result):
        self.assertEqual(result["rule"], "K-16")
        self.assertEqual(result["owner"], "SecOps")
        self.assertEqual(result["paths"], [self.PROTECTED])

    def test_commit_pushed_after_the_label_goes_to_secops(self):
        # The finding of AJA-3934: the commit is older than the label but SecOps never saw it.
        self.assertSecOps(self.protected(committed_at="2026-11-30T10:00:00Z"))
        # When the path is also on the risky list, K-09 stops the pull request first (AJA-3989).
        risky = self.protected(committed_at="2026-11-30T10:00:00Z", risky_paths=(self.PROTECTED,))
        self.assertEqual((risky["rule"], risky["owner"], risky["paths"]), ("K-09", "SecOps", [self.PROTECTED]))

    def test_approval_on_the_head_commit_allows_merge_whatever_the_commit_date(self):
        for committed_at in ("2026-11-30T10:00:00Z", "2026-11-30T10:10:00Z"):
            with self.subTest(committed_at=committed_at):
                result = self.protected(status=approval(), committed_at=committed_at)
                self.assertEqual(result["rule"], "K-14")

    def test_approval_status_without_the_label_goes_to_secops(self):
        self.assertSecOps(self.protected(status=approval(), labelled=False))

    def test_only_a_successful_approval_status_counts(self):
        for state in ("failure", "pending", "error", "", None, "SUCCESS"):
            with self.subTest(state=state):
                self.assertSecOps(self.protected(status=approval(state=state)))

    def test_approval_of_another_commit_does_not_count(self):
        self.assertSecOps(self.protected(status=approval(sha="9" * 40)))

    def test_incomplete_status_list_does_not_count(self):
        for total in (2, 0, "1", None, True):
            with self.subTest(total=total):
                self.assertSecOps(self.protected(status=approval(total_count=total)))
        answer = approval()
        del answer["total_count"]
        self.assertSecOps(self.protected(status=answer))

    def test_unreadable_approval_does_not_count(self):
        for name, status in {
            "gh fails": SystemExit("gh hata verdi"),
            "os error": OSError("gh yok"),
            "no answer": None,
            "empty answer": {},
            "not an object": [],
            "no statuses": {"sha": HEAD, "total_count": 1},
            "statuses is not a list": approval(statuses={"context": "secops/approval", "state": "success"}),
            "status is not an object": approval(statuses=["secops/approval"]),
            "no approval status": approval(statuses=[{"context": "qa/acceptance", "state": "success"}]),
            "two approval statuses": approval(total_count=2, statuses=approval()["statuses"] * 2),
        }.items():
            with self.subTest(name=name):
                self.assertSecOps(self.protected(status=status))

    def test_approval_written_for_another_pull_request_does_not_count(self):
        for number in (14, 1490, 150):
            with self.subTest(number=number):
                self.assertSecOps(self.protected(status=approval(number=number)))

    def test_approval_written_for_another_target_branch_does_not_count(self):
        for base in ("backend", "main2", "mai"):
            with self.subTest(base=base):
                self.assertSecOps(self.protected(status=approval(base=base)))
        answer = approval()
        del answer["statuses"][0]["description"]
        self.assertSecOps(self.protected(status=answer))

    def test_security_approval_never_reads_the_label_time(self):
        for status in (None, approval()):
            self.protected(status=status)
            self.assertIn("repos/atonota/corecore/commits/%s/status?per_page=100" % HEAD, self.calls)
            self.assertEqual([call for call in self.calls if "/events" in call], [])
        self.assertFalse(hasattr(pr_karar, "fresh_revert_security_label"))

    def test_approval_status_is_not_read_when_the_label_is_missing(self):
        self.protected(status=approval(), labelled=False)
        self.assertEqual([call for call in self.calls if "/status" in call], [])

    def test_ci_workflow_correction_preserves_security_gate(self):
        path = ".github/workflows/ci.yml"
        for labelled in (False, True):
            with self.subTest(labelled=labelled):
                result = self.run_decision(path=path, labelled=labelled, risky_paths=(".github/**",),
                                           status=approval())
                self.assertEqual(result["rule"], "K-16" if labelled else "K-09")
                self.assertEqual(result["owner"], "Committer" if labelled else "SecOps")

    def test_forward_fix_takes_priority_over_corrected_revert(self):
        for path in (".github/workflows/ci.yml", "scripts/ci/runner.sh"):
            file = {"filename": path, "status": "modified", "patch": "@@ -1 +1 @@\n-old\n+new",
                    "additions": 1, "deletions": 1}
            for evidence, expected in {
                "verified": ("K-14", "Committer"),
                "unreadable": ("K-16", "Team SAFe RTE"),
                "behind": ("K-05", "Geliştirici"),
            }.items():
                with self.subTest(path=path, evidence=evidence):
                    result = self.run_decision(path=path, changed_files=[file], labelled=True,
                                               forward_fix={evidence: True})
                    self.assertEqual((result["rule"], result["owner"]), expected)

    def test_corrected_revert_is_skipped_for_other_initial_decisions(self):
        with patch.object(pr_karar, "restores_green_main") as restore:
            result = self.run_decision(acceptance="unknown")
        restore.assert_not_called()
        self.assertEqual(result["rule"], "K-18")

    def test_security_approval_is_ignored_when_the_status_read_fails(self):
        pr = pull(labels=["secops-onay"], head=HEAD, number=149)
        for error in (OSError, SystemExit, ValueError):
            with patch.object(pr_karar, "gh", side_effect=error):
                self.assertFalse(pr_karar.secops_at_head(pr, "secops-onay"))
        with patch.object(pr_karar, "gh", return_value=approval()):
            self.assertTrue(pr_karar.secops_at_head(pr, "secops-onay"))
            self.assertFalse(pr_karar.secops_at_head({**pr, "head": "a" * 40}, "secops-onay"))
            self.assertFalse(pr_karar.secops_at_head({**pr, "labels": []}, "secops-onay"))

    def test_security_label_cannot_approve_invalid_corrections(self):
        for path, changes in (
            (".github/workflows/ci.yml", {}),
            ("scripts/ci/test_scans.py", {}),
            ("scripts/ci/test_scans.py", {
                "patch": "@@ -1 +1,2 @@\n old\n+@pytest.mark.skip", "deletions": 0,
            }),
            ("scripts/ci/runner.sh", {"status": "removed"}),
            ("scripts/ci/runner.sh", {"status": "renamed", "previous_filename": "before.sh"}),
            ("scripts/ci/runner.sh", {"patch": None}),
            ("scripts/ci/runner.sh", {"additions": 2}),
        ):
            with self.subTest(path=path, changes=changes):
                file = {"filename": path, "status": "modified", "patch": "@@ -1 +1 @@\n-old\n+new",
                        "additions": 1, "deletions": 1, **changes}
                result = self.run_decision(path=path, changed_files=[file], labelled=True,
                                           status=approval())
                self.assertEqual(result["rule"], "K-16")
                self.assertEqual(result["owner"], "Committer")

    def test_existing_red_and_outdated_branch_decisions_keep_priority(self):
        red_checks = [{"status": "COMPLETED", "conclusion": "FAILURE"}]
        self.assertEqual(self.run_decision(pr_checks=red_checks)["rule"], "K-03")
        result = self.run_decision(behind=1, forward_fix={"behind": True})
        self.assertEqual(result["rule"], "K-05")

    def test_exact_revert_still_allows_merge(self):
        self.assertEqual(self.run_decision(exact=True, ci_inputs=())["rule"], "K-14")

    def test_exact_revert_reads_the_target_branch(self):
        repo, tip, head, tree = "r/x", "1" * 40, "2" * 40, "5" * 40
        responses = {
            f"repos/{repo}/branches/backend": {"commit": {"sha": tip}},
            f"repos/{repo}/compare/{tip}...{head}": {"behind_by": 0},
            f"repos/{repo}/git/commits/{head}": {"tree": {"sha": tree}},
        }
        with patch.object(pr_karar, "gh", side_effect=lambda command, target, *a: responses[target]):
            self.assertTrue(pr_karar.restores_green_main(pull(repo=repo, head=head, base="backend"),
                                                         ("3" * 40, tree), "backend"))
            # Backend evidence does not count as main evidence.
            self.assertFalse(pr_karar.restores_green_main(pull(repo=repo, head=head, base="backend"),
                                                          ("3" * 40, tree), "main"))


if __name__ == "__main__":
    unittest.main()
