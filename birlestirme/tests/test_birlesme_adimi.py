#!/usr/bin/env python3
"""The merge is one step for the Committer (AJA-6318, AJA-6303 T-3, T-4, T-7).

Run: python3 -I -m unittest discover -s birlestirme/tests
"""
import contextlib
import io
import json
import os
import unittest

from test_pr_karar import pr_karar, pull, settings

RULES_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MERGE_RULES = ("K-13", "K-14", "K-15")

# Each step must name the work it does, in this order.
STEP_MARKERS = (
    "git merge origin/",
    "gh pr checks",
    "birleştirir",
    "CI sonucunu denetler",
    "sürüm notu",
)


def merge_decisions():
    """One decision for each merge rule."""
    return {
        "K-13": pr_karar.decide(pull(), settings(propr_merge_access="ready")),
        "K-14": pr_karar.decide(pull(repo="metafrappe/safeboard", propr_verdict=None), settings()),
        "K-15": pr_karar.decide(pull(), settings(propr_merge_access="pending")),
    }


class OneMergeStep(unittest.TestCase):
    def test_every_merge_rule_is_one_step_owned_by_the_committer(self):
        for rule, result in merge_decisions().items():
            with self.subTest(rule=rule):
                self.assertEqual(result["rule"], rule)
                self.assertEqual(result["owner"], "Committer")
                self.assertIsInstance(result.get("steps"), list)

    def test_step_has_the_five_tasks_in_order(self):
        for rule, result in merge_decisions().items():
            with self.subTest(rule=rule):
                steps = result["steps"]
                self.assertEqual(len(steps), 5)
                for step, marker in zip(steps, STEP_MARKERS):
                    self.assertIn(marker, step)
                    self.assertTrue(step.startswith("Committer "), step)

    def test_steps_name_the_target_branch_and_pull_request(self):
        result = pr_karar.decide(pull(base="backend"), settings(propr_merge_access="pending"))
        self.assertEqual(result["rule"], "K-15")
        self.assertIn("git merge origin/backend", result["steps"][0])
        self.assertIn("gh pr checks 7 --repo atonota/corecore --watch --fail-fast", result["steps"][1])
        self.assertIn("backend", result["steps"][3])

    def test_gh_merge_step_uses_the_merge_command(self):
        result = merge_decisions()["K-14"]
        self.assertIn("gh pr merge 7 -R metafrappe/safeboard --merge --match-head-commit", result["steps"][2])
        # The existing command field stays for the tools that read it (PR #71).
        self.assertEqual(result["command"], "gh pr merge 7 -R metafrappe/safeboard --merge --match-head-commit abc123")

    def test_propr_merge_step_names_propr(self):
        self.assertIn("ProPR", merge_decisions()["K-13"]["steps"][2])

    def test_old_action_text_is_kept(self):
        decisions = merge_decisions()
        self.assertTrue(decisions["K-13"]["action"].startswith("Committer birleştirmeyi ProPR'a yaptırır."))
        self.assertTrue(decisions["K-14"]["action"].startswith("Committer PR'ı gh ile birleştirir."))
        self.assertTrue(decisions["K-15"]["action"].startswith("Committer PR'ı gh ile birleştirir."))

    def test_report_prints_the_steps_in_order(self):
        result = merge_decisions()["K-15"]
        result.update({"repo": "atonota/corecore", "number": 7, "title": "Bir iş"})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            pr_karar.report([result], as_json=False)
        text = out.getvalue()
        positions = [text.index("    %d. Committer" % n) for n in range(1, 6)]
        self.assertEqual(positions, sorted(positions))


class NoSeparateStepAfterMerge(unittest.TestCase):
    def test_merged_pull_request_has_no_work(self):
        result = pr_karar.decide({"number": 7, "title": "Bir iş", "state": "MERGED",
                                  "merge_commit": "c" * 40}, settings())
        self.assertEqual(result["rule"], "K-19")
        self.assertEqual(result["owner"], "Kimse")
        self.assertNotIn("steps", result)
        for word in ("sürüm notu", "CI"):
            self.assertNotIn(word, result["action"])

    def test_no_decision_names_release_note_or_main_ci_outside_the_merge_step(self):
        source = open(os.path.join(RULES_DIR, "pr_karar.py"), encoding="utf-8").read()
        self.assertEqual(source.count("sürüm notu"), 1)

    def test_only_merge_rules_carry_steps(self):
        others = [
            pull(is_draft=True),
            pull(mergeable="CONFLICTING", merge_state="DIRTY"),
            pull(labels=[], approval_labelled_at=None, propr_verdict=None),
        ]
        for pr in others:
            result = pr_karar.decide(pr, settings())
            with self.subTest(rule=result["rule"]):
                self.assertNotIn(result["rule"], MERGE_RULES)
                self.assertNotIn("steps", result)


class AuthorCannotAcceptOwnPullRequest(unittest.TestCase):
    """The author's own PR-KABUL is not acceptance. test_v110 also covers the same team."""

    def test_author_vote_does_not_reach_the_merge_step(self):
        import test_v110
        helper = test_v110.CommitterAcceptance("test_ac01_other_team_approves_current_head")
        result = helper.decide([test_v110.comment("a1", "PR-YAZAR"), test_v110.comment("a1", "PR-KABUL")])
        self.assertEqual(result["rule"], "K-10")
        self.assertNotIn("steps", result)


class RuleFiles(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(RULES_DIR, name), encoding="utf-8") as fh:
            return fh.read()

    def test_markdown_describes_the_merge_step_in_order(self):
        text = self.read("kurallar.md")
        self.assertIn("### Birleşme adımı", text)
        section = text.split("### Birleşme adımı", 1)[1].split("\n### ", 1)[0]
        positions = [section.index(marker) for marker in STEP_MARKERS]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("ayrı iş açılmaz", section)

    def test_json_lists_the_same_merge_step(self):
        rules = json.loads(self.read("kurallar.json"))
        steps = rules["merge_step"]["steps"]
        self.assertEqual(len(steps), 5)
        for step, marker in zip(steps, STEP_MARKERS):
            self.assertIn(marker, step)
        self.assertEqual(rules["merge_step"]["rules"], list(MERGE_RULES))

    def test_version_history_names_the_change(self):
        for name in ("kurallar.md", "kurallar.json"):
            with self.subTest(name=name):
                self.assertIn("1.2.7 (AJA-6318)", self.read(name))


if __name__ == "__main__":
    unittest.main()
