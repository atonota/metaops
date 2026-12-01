"""Forward-fix decisions based on current main and exact PR head."""
import unittest
from unittest.mock import patch

from test_pr_karar import pr_karar, pull, settings
from test_v110 import HEAD, MAIN, REPO


class DalGuncelligi(unittest.TestCase):
    def decide(self, *, distance=0, strict=False, checks=None, merge_state="CLEAN"):
        pr = pull(head=HEAD, merge_state=merge_state)
        root = f"repos/{REPO}"
        endpoints = {
            f"{root}/branches/main": {
                "commit": {"sha": MAIN},
                "protection": {"required_status_checks": {"enforcement_level": "everyone"}},
            },
            f"{root}/compare/{MAIN}...{HEAD}": {"behind_by": distance},
            f"{root}/rules/branches/main": [],
            f"{root}/branches/main/protection/required_status_checks": {
                "strict": strict, "contexts": ["required"],
            },
            f"{root}/pulls/7": {
                "head": {"sha": HEAD}, "base": {"ref": "main", "sha": MAIN}, "changed_files": 1,
            },
            f"{root}/pulls/7/files?per_page=100": [
                {"filename": "app.py", "status": "modified", "additions": 1, "deletions": 0,
                 "patch": "@@ -1 +1,2 @@\n existing\n+fixed"},
            ],
        }

        def run(name, conclusion):
            return {"name": name, "status": "completed", "conclusion": conclusion,
                    "app": {"id": 42}}

        def commit_checks(repo, sha):
            self.assertEqual(repo, REPO)
            if sha == MAIN:
                return [run("failed-on-main", "failure")]
            self.assertEqual(sha, HEAD)
            if checks is False:
                raise ValueError("Denetim kaydı okunamadı.")
            return [run(name, "success") for name in
                    (("required", "failed-on-main") if checks is None else checks)]

        with patch.object(pr_karar, "gh", side_effect=lambda _, path: endpoints[path]), \
             patch.object(pr_karar, "commit_checks", side_effect=commit_checks):
            pr["forward_fix"] = pr_karar.forward_fix_evidence(pr, ("scripts/ci/**",))
        return pr_karar.decide(pr, settings(), main_ci_red=True)

    def test_compare_behind_assigns_developer(self):
        for state in ("CLEAN", "BEHIND"):
            with self.subTest(state=state):
                result = self.decide(distance=1, merge_state=state)
                self.assertEqual(result["owner"], "Geliştirici")
                self.assertEqual(result["command"], "git merge origin/main")

    def test_head_requires_both_groups_of_checks(self):
        for present in (("required",), ("failed-on-main",)):
            with self.subTest(present=present):
                self.assertEqual(self.decide(strict=True, checks=present)["owner"], "Team SAFe RTE")

    def test_unreadable_compare_or_ci_assigns_rte(self):
        for kwargs in ({"distance": None}, {"distance": False}, {"checks": False}):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(self.decide(strict=True, **kwargs)["owner"], "Team SAFe RTE")

    def test_strict_is_reported_and_is_not_a_gate(self):
        for strict in (False, True):
            with self.subTest(strict=strict):
                result = self.decide(strict=strict)
                self.assertEqual(result["rule"], "K-14")
                self.assertIs(result["strict"], strict)
