#!/usr/bin/env python3
"""R-1 and R-2: the `/review` round ceiling (AJA-7073).

corecore-web PR 33 ran 11 `/review` rounds. Each round notified the project owner.
The script counts the `/review` comments on a pull request and reads the findings
of the last round. After 3 rounds a new round is allowed only for P0, P1 or P2
findings, and never after the 4th round. No network is used.

Run: python3 -I -m unittest discover -s birlestirme/tests
"""
import copy
import json
import os
import sys
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import pr_karar  # noqa: E402

VERSION = "1.2.13"


def rule_file():
    with open(os.path.join(ROOT, "kurallar.json"), encoding="utf-8") as fh:
        return json.load(fh)


def rule_text():
    with open(os.path.join(ROOT, "kurallar.md"), encoding="utf-8") as fh:
        return fh.read()


def settings():
    return copy.deepcopy(rule_file()["settings"])


def ask(body="/review"):
    return {"author": "karacaismail", "body": body}


def answer(*levels):
    lines = ["<!-- propr-followup-handoff:atonota/corecore-web:33:x -->", "## Analysis Summary"]
    lines += ["**[%s] Bulgu %d.** Açıklama." % (level, n) for n, level in enumerate(levels, 1)]
    return {"author": "atonota-propr-gate[bot]", "body": "\n".join(lines)}


def rounds(*results):
    """One `/review` comment and one ProPR answer per round."""
    comments = []
    for levels in results:
        comments += [ask(), answer(*levels)]
    return comments


def decide(comments):
    return pr_karar.review_decision(comments, settings())


class Counting(unittest.TestCase):
    def test_only_review_comments_count(self):
        comments = [ask(), ask("/review claude-sonnet"), ask("/reviewer"), ask("Lütfen /review yazın."),
                    ask("/ultrafix"), ask("  /review\n")]
        self.assertEqual(pr_karar.review_rounds(comments), 3)

    def test_last_round_levels_come_after_the_last_review(self):
        comments = rounds(["P1"], ["P3", "P3"])
        self.assertEqual(pr_karar.last_round_levels(comments), {"P3"})

    def test_only_propr_answers_a_round(self):
        quote = {"author": "karacaismail", "body": "QA notu: önceki **[P1]** bulgu kapandı."}
        self.assertIsNone(pr_karar.last_round_levels(rounds(["P3"]) + [ask(), quote]))
        bot = dict(answer("P3"), author="atonota-propr-gate[bot]")
        self.assertEqual(pr_karar.last_round_levels([ask(), quote, bot]), {"P3"})

    def test_no_answer_yet_means_none(self):
        self.assertIsNone(pr_karar.last_round_levels(rounds(["P1"]) + [ask()]))

    def test_foreign_account_with_propr_in_name_does_not_answer_round(self):
        spoofed_authors = (
            "sahte-propr-hesabi",
            "propr",
            "atonota-propr-gate",
            "atonota-propr-gate[bot]-sahte",
            "ATONOTA-PROPR-GATE[BOT]",
            None,
            "",
        )
        for spoof in spoofed_authors:
            with self.subTest(author=spoof):
                fake_p3 = dict(answer("P3"), author=spoof)
                self.assertIsNone(pr_karar.last_round_levels([ask(), fake_p3]))
                waiting = decide(rounds(["P2"], ["P2"]) + [ask(), fake_p3])
                self.assertEqual(waiting["rule"], "R-2")
                self.assertFalse(waiting["review_allowed"])
                fake_p0 = dict(answer("P0"), author=spoof)
                self.assertEqual(pr_karar.last_round_levels([ask(), answer("P3"), fake_p0]), {"P3"})
                capped = decide(rounds(["P2"], ["P2"]) + [ask(), answer("P3"), fake_p0])
                self.assertEqual(capped["rule"], "R-1")
                self.assertFalse(capped["review_allowed"])

    def test_allowed_propr_bots_come_from_settings(self):
        cfg = settings()
        cfg["review_propr_bots"] = ["ozel-inceleme[bot]"]
        self.assertIsNone(pr_karar.last_round_levels([ask(), answer("P2")], cfg))
        custom_bot = dict(answer("P2"), author="ozel-inceleme[bot]")
        self.assertEqual(pr_karar.last_round_levels([ask(), custom_bot], cfg), {"P2"})
        result = pr_karar.review_decision(rounds(["P2"], ["P2"]) + [ask(), custom_bot], cfg)
        self.assertFalse(result["review_allowed"])
        bad_cfg = settings()
        bad_cfg["review_propr_bots"] = "atonota-propr-gate[bot]"
        with self.assertRaises(ValueError):
            pr_karar.last_round_levels([ask(), answer("P2")], bad_cfg)

    def test_foreign_review_comment_is_not_counted_as_round(self):
        foreign_authors = (
            "yabanci-hesap",
            "sahte-propr",
            "karacaismail-2",
            "KARACAISMAIL",
            "atonota-propr-gate[bot]",
            None,
            "",
        )
        foreign_reviews = [{"author": author, "body": "/review"} for author in foreign_authors]
        self.assertEqual(pr_karar.review_rounds(foreign_reviews), 0)
        self.assertEqual(pr_karar.last_round_levels(foreign_reviews), set())
        mixed = rounds(["P2"], ["P2"]) + [{"author": "yabanci-hesap", "body": "/review"}] * 4
        self.assertEqual(pr_karar.review_rounds(mixed), 2)
        self.assertEqual(pr_karar.last_round_levels(mixed), {"P2"})
        result = decide(mixed)
        self.assertEqual(result["rule"], "R-2")
        self.assertEqual(result["rounds"], 2)
        self.assertFalse(result["review_allowed"])

    def test_team_accounts_come_from_settings(self):
        cfg = settings()
        cfg["review_team_accounts"] = ["ekip-iki"]
        self.assertEqual(pr_karar.review_rounds([ask()], cfg), 0)
        team_ask = {"author": "ekip-iki", "body": "/review"}
        self.assertEqual(pr_karar.review_rounds([team_ask], cfg), 1)
        self.assertEqual(pr_karar.last_round_levels([team_ask, answer("P1")], cfg), {"P1"})
        bad_cfg = settings()
        bad_cfg["review_team_accounts"] = "karacaismail"
        with self.assertRaises(ValueError):
            pr_karar.review_rounds([ask()], bad_cfg)


class RoundCeiling(unittest.TestCase):
    def test_fourth_round_refused_for_p3(self):
        result = decide(rounds(["P2"], ["P2"], ["P3", "P3"]))
        self.assertEqual(result["rule"], "R-1")
        self.assertFalse(result["review_allowed"])
        self.assertNotIn("/review", result["action"])
        self.assertIn("ayrı", result["action"])
        self.assertEqual(result["rounds"], 3)

    def test_fourth_round_refused_without_findings(self):
        result = decide(rounds(["P2"], ["P2"], []))
        self.assertEqual(result["rule"], "R-1")
        self.assertFalse(result["review_allowed"])

    def test_fourth_round_allowed_for_p2_with_reason(self):
        """Keep the historical test ID. AJA-7082 forbids manual review requests."""
        for level in ("P0", "P1", "P2"):
            result = decide(rounds(["P2"], ["P2"], ["P3", level]))
            self.assertEqual(result["rule"], "R-1", level)
            self.assertFalse(result["review_allowed"], level)
            self.assertIn("ProPR", result["action"])

    def test_fifth_round_refused_even_for_p1(self):
        result = decide(rounds(["P1"], ["P1"], ["P1"], ["P1"]))
        self.assertEqual(result["rule"], "R-1")
        self.assertFalse(result["review_allowed"])
        self.assertEqual(result["owner"], "Team SAFe RTE")

    def test_fifth_round_refused_for_p3_goes_to_developer(self):
        result = decide(rounds(["P1"], ["P1"], ["P1"], ["P3"]))
        self.assertFalse(result["review_allowed"])
        self.assertEqual(result["owner"], "Geliştirici")

    def test_pr33_baseline_is_refused(self):
        result = decide(rounds(*([["P2"]] * 10 + [["P3"]])))
        self.assertFalse(result["review_allowed"])
        self.assertEqual(result["rounds"], 11)


class BatchedFixes(unittest.TestCase):
    def test_first_round_allowed(self):
        """Keep the historical test ID. AJA-7082 forbids manual review requests."""
        result = decide([])
        self.assertEqual(result["rule"], "R-2")
        self.assertFalse(result["review_allowed"])
        self.assertIn("ProPR", result["action"])

    def test_second_round_allowed_after_answer(self):
        """Keep the historical test ID. AJA-7082 forbids manual review requests."""
        result = decide(rounds(["P3"]))
        self.assertEqual(result["rule"], "R-2")
        self.assertFalse(result["review_allowed"])

    def test_waiting_round_refused(self):
        result = decide(rounds(["P2"]) + [ask()])
        self.assertEqual(result["rule"], "R-2")
        self.assertFalse(result["review_allowed"])
        self.assertIn("bekle", result["action"])

    def test_waiting_round_counts_toward_ceiling(self):
        result = decide(rounds(["P2"], ["P2"]) + [ask()])
        self.assertFalse(result["review_allowed"])
        self.assertEqual(result["rounds"], 3)


class Command(unittest.TestCase):
    def test_review_command_reads_issue_comments(self):
        pages = [[{"user": {"login": "karacaismail"}, "body": "/review"},
                  {"user": {"login": "atonota-propr-gate[bot]"}, "body": "**[P3] Bulgu.**"}]] * 3
        with patch.object(pr_karar, "copy_status", return_value={"state": "current"}), \
             patch.object(pr_karar, "stale_copy_decision", return_value=None), \
             patch.object(pr_karar, "gh", return_value=pages) as gh, \
             patch.object(pr_karar, "report", side_effect=lambda results, as_json: results) as report:
            pr_karar.main(["review", "atonota/corecore-web", "--pr", "33"])
        args = gh.call_args[0]
        self.assertIn("repos/atonota/corecore-web/issues/33/comments", args)
        self.assertIn("--paginate", args)
        result = report.call_args[0][0][0]
        self.assertEqual(result["rule"], "R-1")
        self.assertEqual(result["number"], 33)
        self.assertFalse(result["review_allowed"])

    def test_stale_copy_decides_nothing(self):
        stale = {"rule": "K-20", "action": "Kopya geride.", "owner": "Team SAFe RTE"}
        with patch.object(pr_karar, "copy_status", return_value={"state": "behind"}), \
             patch.object(pr_karar, "stale_copy_decision", return_value=stale), \
             patch.object(pr_karar, "gh") as gh, \
             patch.object(pr_karar, "report", side_effect=lambda results, as_json: results) as report:
            pr_karar.main(["review", "atonota/corecore-web", "--pr", "33"])
        gh.assert_not_called()
        self.assertEqual(report.call_args[0][0][0]["rule"], "K-20")


class RuleText(unittest.TestCase):
    def test_settings(self):
        s = settings()
        self.assertEqual(s["review_round_limit"], 3)
        self.assertEqual(s["review_round_max"], 4)
        self.assertEqual(s["review_extra_round_levels"], ["P0", "P1", "P2"])
        self.assertEqual(s["review_propr_bots"], ["atonota-propr-gate[bot]"])
        self.assertEqual(s["review_team_accounts"], ["karacaismail"])

    def test_rules_in_both_files(self):
        items = {item["id"]: item for item in rule_file()["review_rules"]["items"]}
        self.assertEqual(set(items), {"R-1", "R-2"})
        text = rule_text()
        self.assertIn("## Review tur kuralları", text)
        for rule_id in ("R-1", "R-2"):
            self.assertIn("### %s." % rule_id, text)
        self.assertIn("pr_karar.py review", text)
        self.assertIn("AJA-7073", text)

    def test_version_and_history(self):
        rules, text = rule_file(), rule_text()
        version = rules["meta"]["version"]
        self.assertIn("Belgenin sürümü %s." % version, text)
        self.assertTrue(any(c.startswith("1.2.10 (AJA-7082)") for c in rules["meta"]["changes"]))
        self.assertTrue(any(note.startswith(VERSION + " ") for note in rules["meta"]["changes"]))
        history = text.split("## Sürüm geçmişi", 1)[1]
        self.assertIn("- 1.2.10 (AJA-7082)", history)
        self.assertIn("- %s (AJA-6660)" % VERSION, history)


if __name__ == "__main__":
    unittest.main()
