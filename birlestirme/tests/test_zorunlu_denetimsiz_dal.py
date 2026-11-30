"""Forward fix on a target branch that has no required check (AJA-3833)."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from test_pr_karar import pr_karar, pull, settings


HEAD, BASE = "a" * 40, "b" * 40
REPO = "karacaismail/frappesetup"
APP = 15368


def run(name, sha, conclusion="success", status="completed", app=APP):
    return {"name": name, "head_sha": sha, "status": status,
            "conclusion": conclusion, "app": {"id": app}}


class BranchWithoutRequiredCheck(unittest.TestCase):
    """The target branch is `backend`. GitHub returns no ruleset and no classic protection."""

    def decide(self, *, base_runs, head_runs, aliases=None, required=(), **overrides):
        pr = pull(repo=REPO, head=HEAD, base="backend", **overrides)
        root = f"repos/{REPO}"
        endpoints = {
            f"{root}/branches/backend": {"commit": {"sha": BASE}, "protection": {
                "enabled": False,
                "required_status_checks": {"checks": [], "contexts": [], "enforcement_level": "off"},
            }},
            f"{root}/compare/{BASE}...{HEAD}": {"behind_by": 0},
            f"{root}/rules/branches/backend": [
                {"type": "required_status_checks", "parameters": {
                    "strict_required_status_checks_policy": False,
                    "required_status_checks": [{"context": name} for name in required],
                }},
            ] if required else [],
            f"{root}/commits/{BASE}/check-runs?filter=latest&per_page=100": {
                "total_count": len(base_runs), "check_runs": base_runs,
            },
            f"{root}/commits/{HEAD}/check-runs?filter=latest&per_page=100": {
                "total_count": len(head_runs), "check_runs": head_runs,
            },
            f"{root}/commits/{BASE}/status?per_page=100": {"sha": BASE, "total_count": 0, "statuses": []},
            f"{root}/commits/{HEAD}/status?per_page=100": {"sha": HEAD, "total_count": 0, "statuses": []},
            f"{root}/pulls/7": {"head": {"sha": HEAD}, "base": {"ref": "backend", "sha": BASE},
                                "changed_files": 1},
            f"{root}/pulls/7/files?per_page=100": [
                {"filename": "src/content/docs/index.md", "status": "modified",
                 "patch": "@@ -1 +1 @@\n-broken\n+fixed", "additions": 1, "deletions": 1},
            ],
        }
        with patch.object(pr_karar, "gh", side_effect=lambda _, path, *args: endpoints[path]):
            pr["forward_fix"] = pr_karar.forward_fix_evidence(
                pr, ("scripts/ci/**",), aliases or {})
        return pr_karar.decide(pr, settings(), main_ci_red=True)

    # The failed check carries the same name on the branch and on the pull request.
    SAME_NAME_BASE = [run("comment-language", BASE, "failure"), run("dist", BASE)]
    SAME_NAME_HEAD = [run("comment-language", HEAD), run("build", HEAD)]

    def test_green_forward_fix_gets_a_merge_decision(self):
        result = self.decide(base_runs=self.SAME_NAME_BASE, head_runs=self.SAME_NAME_HEAD)
        self.assertEqual(result["rule"], "K-14")
        self.assertIs(result["strict"], False)
        self.assertIn("--match-head-commit " + HEAD, result["command"])

    def test_other_gates_still_apply(self):
        result = self.decide(base_runs=self.SAME_NAME_BASE, head_runs=self.SAME_NAME_HEAD, labels=[])
        self.assertEqual(result["rule"], "K-10")

    def test_every_head_check_must_be_green(self):
        for extra in (run("press-ai", HEAD, "failure"),
                      run("press-ai", HEAD, None, status="in_progress"),
                      run("press-ai", HEAD, "cancelled")):
            with self.subTest(extra=extra):
                result = self.decide(base_runs=self.SAME_NAME_BASE,
                                     head_runs=self.SAME_NAME_HEAD + [extra])
                self.assertEqual(result["rule"], "K-16")

    def test_skipped_side_check_does_not_block(self):
        head = self.SAME_NAME_HEAD + [run("visual-baseline", HEAD, "skipped")]
        result = self.decide(base_runs=self.SAME_NAME_BASE, head_runs=head)
        self.assertEqual(result["rule"], "K-14")

    def test_failed_check_must_succeed_and_not_be_skipped(self):
        head = [run("comment-language", HEAD, "skipped"), run("build", HEAD)]
        result = self.decide(base_runs=self.SAME_NAME_BASE, head_runs=head)
        self.assertEqual(result["rule"], "K-16")

    def test_failed_check_missing_on_head_goes_to_rte(self):
        result = self.decide(base_runs=self.SAME_NAME_BASE, head_runs=[run("build", HEAD)])
        self.assertEqual((result["rule"], result["owner"]), ("K-16", "Team SAFe RTE"))

    def test_head_without_checks_is_not_verified(self):
        result = self.decide(base_runs=self.SAME_NAME_BASE, head_runs=[], checks=[])
        self.assertEqual(result["rule"], "K-16")

    def test_result_at_another_commit_is_not_verified(self):
        head = [run("comment-language", BASE), run("build", HEAD)]
        result = self.decide(base_runs=self.SAME_NAME_BASE, head_runs=head)
        self.assertEqual(result["rule"], "K-16")

    # The real case of 30 November 2026: the branch run names the job "Build and test".
    REAL_BASE = [run("comment-language", BASE, "failure"), run("Build and test", BASE, "failure"),
                 run("Deploy", BASE, "skipped"), run("press-ai", BASE)]
    REAL_HEAD = [run("comment-language", HEAD), run("build-and-test", HEAD), run("press-ai", HEAD)]
    ALIASES = {"Build and test": "build-and-test"}

    def test_different_check_name_without_alias_goes_to_rte(self):
        result = self.decide(base_runs=self.REAL_BASE, head_runs=self.REAL_HEAD)
        self.assertEqual((result["rule"], result["owner"]), ("K-16", "Team SAFe RTE"))

    def test_trusted_alias_matches_the_check_name(self):
        result = self.decide(base_runs=self.REAL_BASE, head_runs=self.REAL_HEAD, aliases=self.ALIASES)
        self.assertEqual(result["rule"], "K-14")

    def test_alias_destination_already_on_base_goes_to_rte(self):
        for competing_check in (run("build-and-test", BASE), run("build-and-test", BASE, app=99)):
            with self.subTest(competing_check=competing_check):
                result = self.decide(base_runs=self.REAL_BASE + [competing_check],
                                     head_runs=self.REAL_HEAD, aliases=self.ALIASES)
                self.assertEqual((result["rule"], result["owner"]), ("K-16", "Team SAFe RTE"))

    def test_aliased_check_must_be_green(self):
        head = [run("comment-language", HEAD), run("build-and-test", HEAD, "failure")]
        result = self.decide(base_runs=self.REAL_BASE, head_runs=head, aliases=self.ALIASES)
        self.assertEqual(result["rule"], "K-16")

    def test_aliased_check_must_come_from_the_same_app(self):
        head = [run("comment-language", HEAD), run("build-and-test", HEAD, app=99)]
        result = self.decide(base_runs=self.REAL_BASE, head_runs=head, aliases=self.ALIASES)
        self.assertEqual((result["rule"], result["owner"]), ("K-16", "Team SAFe RTE"))

    def test_required_check_keeps_the_old_path(self):
        # With a required check the old rule stays: a skipped side check on the head is fine,
        # the required check and the failed check must be green.
        head = self.SAME_NAME_HEAD + [run("build-and-test", HEAD)]
        result = self.decide(base_runs=self.SAME_NAME_BASE, head_runs=head, required=("build-and-test",))
        self.assertEqual(result["rule"], "K-14")
        result = self.decide(base_runs=self.SAME_NAME_BASE, head_runs=self.SAME_NAME_HEAD,
                             required=("build-and-test",))
        self.assertEqual((result["rule"], result["owner"]), ("K-16", "Team SAFe RTE"))


class TrustedAliases(unittest.TestCase):
    def read(self, content):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "kayit.json")
            with open(path, "w", encoding="utf-8") as target:
                target.write(content)
            with patch.dict(os.environ, {"BIRLESTIRME_PR_KAYITLARI": path}):
                return pr_karar.check_aliases(REPO)

    def test_reads_the_repository_aliases(self):
        content = json.dumps({"check_aliases": {REPO: {"Build and test": "build-and-test"}}})
        self.assertEqual(self.read(content), {"Build and test": "build-and-test"})

    def test_missing_or_broken_record_gives_no_alias(self):
        for content in ("{}", "not json", json.dumps({"check_aliases": {REPO: ["x"]}}),
                        json.dumps({"check_aliases": {REPO: {"Build and test": ""}}}),
                        json.dumps({"check_aliases": {REPO: {"Build and test": 3}}}),
                        json.dumps({"check_aliases": {"other/repo": {"a": "b"}}})):
            with self.subTest(content=content):
                self.assertEqual(self.read(content), {})

    def test_missing_variable_gives_no_alias(self):
        with patch.dict(os.environ, clear=True):
            self.assertEqual(pr_karar.check_aliases(REPO), {})


if __name__ == "__main__":
    unittest.main()
