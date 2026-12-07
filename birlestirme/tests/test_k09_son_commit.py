#!/usr/bin/env python3
"""K-09 asks for the SecOps approval of the newest commit (AJA-3989).

The `secops-onay` label stays on a pull request when a new commit arrives.
So the label alone must not pass K-09. No network is used.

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
HEAD = "7" * 40
REPO = "metafrappe/backend"
RISKY = ".github/workflows/ci.yml"
STATUS_PATH = "repos/%s/commits/%s/status?per_page=100" % (REPO, HEAD)


def settings():
    with open(os.path.join(os.path.dirname(HERE), "kurallar.json"), encoding="utf-8") as fh:
        return copy.deepcopy(json.load(fh)["settings"])


def pull(**override):
    pr = {
        "repo": REPO, "number": 7, "title": "CI değişikliği", "head": HEAD, "base": "main", "is_draft": False,
        "mergeable": "MERGEABLE", "merge_state": "CLEAN", "labels": ["auto-merge", "secops-onay"],
        "checks": GREEN, "paths": [RISKY],
        "commits": [{"oid": HEAD, "message": "Bir iş", "author_emails": [ME],
                     "committed_at": "2026-11-28T10:00:00Z"}],
        "approval_labelled_at": "2026-11-28T12:00:00Z", "propr_verdict": "ready",
    }
    pr.update(override)
    return pr


def status(state="success", number=7, base="main", sha=HEAD):
    return {"sha": sha, "total_count": 1, "statuses": [{
        "context": "secops/approval", "state": state,
        "description": "SecOps onayı: PR #%d, hedef %s" % (number, base),
    }]}


GATE_RED = [{"name": "onay-kapisi", "conclusion": "FAILURE", "status": "COMPLETED"}]


class OnayKapisiInDecide(unittest.TestCase):
    """A red onay-kapisi waits for SecOps. It is not work for the author (AJA-7239)."""

    def decide(self, **override):
        return pr_karar.decide(pull(**override), settings())

    def test_red_gate_without_approval_goes_to_secops(self):
        result = self.decide(checks=GREEN + GATE_RED, labels=["auto-merge"], secops_at_head=False)
        self.assertEqual((result["rule"], result["owner"]), ("K-09", "SecOps"))

    def test_red_gate_with_stale_label_goes_to_secops(self):
        result = self.decide(checks=GREEN + GATE_RED, secops_at_head=False)
        self.assertEqual((result["rule"], result["owner"]), ("K-09", "SecOps"))

    def test_red_gate_after_approval_waits_for_the_new_run(self):
        result = self.decide(checks=GREEN + GATE_RED, secops_at_head=True)
        self.assertEqual(result["rule"], "K-04")

    def test_another_red_check_is_still_k03(self):
        other = [{"name": "build-and-test", "conclusion": "FAILURE", "status": "COMPLETED"}]
        result = self.decide(checks=other + GATE_RED, secops_at_head=False)
        self.assertEqual(result["rule"], "K-03")
        self.assertEqual(result["checks"], ["build-and-test", "onay-kapisi"])

    def test_red_gate_without_k09_path_is_k03(self):
        result = self.decide(checks=GREEN + GATE_RED, paths=["README.md"], secops_at_head=False)
        self.assertEqual(result["rule"], "K-03")


class DecideK09(unittest.TestCase):
    def decide(self, **override):
        return pr_karar.decide(pull(**override), settings())

    def test_label_without_approval_on_the_head_commit_is_k09(self):
        result = self.decide(secops_at_head=False)
        self.assertEqual(result["rule"], "K-09")
        self.assertEqual(result["owner"], "SecOps")
        self.assertEqual(result["paths"], [RISKY])

    def test_label_with_unknown_approval_is_k09(self):
        # A caller that never read the status must not pass the gate.
        self.assertEqual(self.decide()["rule"], "K-09")
        self.assertEqual(self.decide(secops_at_head=None)["rule"], "K-09")

    def test_label_with_approval_on_the_head_commit_passes_k09(self):
        self.assertEqual(self.decide(secops_at_head=True)["rule"], "K-14")

    def test_approval_without_the_label_is_still_k09(self):
        self.assertEqual(self.decide(labels=["auto-merge"], secops_at_head=True)["rule"], "K-09")

    def test_stale_label_text_tells_secops_to_review_the_newest_commit(self):
        stale = self.decide(secops_at_head=False)["action"]
        self.assertIn("son commit", stale)
        self.assertIn("secops_onay.py", stale)
        missing = self.decide(labels=["auto-merge"])["action"]
        self.assertNotEqual(stale, missing)

    def test_path_that_is_not_risky_does_not_need_the_approval(self):
        pr = pull(paths=["apps/x/y.py"], labels=["auto-merge"], repo="atonota/safeboard")
        result = pr_karar.decide(pr, {**settings(), "propr_merge_access": "pending"})
        self.assertEqual(result["rule"], "K-15")

    def test_deleted_sensitive_file_needs_the_approval_of_the_head_commit(self):
        forward = {"deleted_sensitive": ["tests/test_app.py"]}
        self.assertEqual(self.decide(paths=["apps/x/y.py"], forward_fix=forward, secops_at_head=False)["rule"], "K-09")


class MainK09(unittest.TestCase):
    """The whole script, with GitHub answers replaced."""

    def run_main(self, *, labels=("auto-merge", "secops-onay"), answer=None, paths=(RISKY,)):
        pr = pull(labels=list(labels), paths=list(paths))
        raw = {"number": 7, "title": pr["title"], "state": "OPEN", "mergeStateStatus": "CLEAN", "mergeable": "MERGEABLE"}
        self.calls = []

        def github(command, target, *args):
            self.calls.append(target)
            if command == "pr":
                return raw
            if target == STATUS_PATH and answer is not None:
                if isinstance(answer, BaseException) or isinstance(answer, type):
                    raise answer
                return answer
            raise KeyError(target)

        output = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys, "argv", ["pr_karar.py", REPO, "--pr", "7", "--json"]))
            for name, value in {
                "gh_token": "", "load_settings": settings(), "normalize": pr,
                "paperclip_evidence": "accepted", "qa_at_head": True, "base_is_red": False,
                "copy_status": {"state": "current"},
            }.items():
                stack.enter_context(patch.object(pr_karar, name, return_value=value))
            stack.enter_context(patch.object(pr_karar, "gh", side_effect=github))
            stack.enter_context(contextlib.redirect_stdout(output))
            pr_karar.main()
        return json.loads(output.getvalue())[0]

    def test_label_without_status_on_the_head_commit_is_k09(self):
        # Acceptance 1: the label is there, the newest commit carries no secops/approval status.
        result = self.run_main(answer={"sha": HEAD, "total_count": 0, "statuses": []})
        self.assertEqual(result["rule"], "K-09")
        self.assertEqual(result["owner"], "SecOps")
        self.assertIn(STATUS_PATH, self.calls)

    def test_label_with_success_status_on_the_head_commit_is_merged(self):
        self.assertEqual(self.run_main(answer=status())["rule"], "K-14")

    def test_only_a_success_status_of_this_pull_request_counts(self):
        for name, answer in {
            "failure": status(state="failure"),
            "pending": status(state="pending"),
            "other pull request": status(number=8),
            "other target branch": status(base="backend"),
            "other commit": status(sha="a" * 40),
            "cut list": {**status(), "total_count": 2},
        }.items():
            with self.subTest(name=name):
                self.assertEqual(self.run_main(answer=answer)["rule"], "K-09")

    def test_unreadable_status_is_k09(self):
        for error in (OSError, SystemExit, ValueError):
            with self.subTest(error=error.__name__):
                self.assertEqual(self.run_main(answer=error)["rule"], "K-09")
        self.assertEqual(self.run_main(answer=None)["rule"], "K-09")

    def test_status_without_the_label_is_k09_and_reads_nothing(self):
        result = self.run_main(labels=("auto-merge",), answer=status())
        self.assertEqual(result["rule"], "K-09")
        self.assertEqual([call for call in self.calls if "/status" in call], [])

    def test_pull_request_without_risky_path_is_not_asked_for_the_status(self):
        result = self.run_main(labels=("auto-merge",), paths=("apps/x/y.py",), answer=None)
        self.assertNotEqual(result["rule"], "K-09")
        self.assertEqual([call for call in self.calls if "/status" in call], [])


class RuleText(unittest.TestCase):
    """The K-09 text tells what the script does: the label alone is not enough (AJA-4001)."""

    CONDITION = "PR'da `secops-onay` etiketi yok ya da son commit'te başarılı `secops/approval` durumu yok."
    REJECTION = "SecOps ret verirse araç `secops-onay` etiketini PR'dan kaldırır."
    ACTION = "SecOps PR'ın son commit'ini inceler. Uygunsa onayı `secops_onay.py` aracıyla yazar."
    LABEL_NOTE = "`secops-onay` etiketi tek başına yetmez."
    OLD_CONDITION = "PR'da `secops-onay` etiketi yok."
    STATUS_ONLY_CONDITION = "PR'ın son commit'inde başarılı `secops/approval` durumu yok."
    OLD_ACTION = "SecOps PR'ı inceler. Uygunsa etiketi koyar."

    def read(self, name):
        with open(os.path.join(os.path.dirname(HERE), name), encoding="utf-8") as fh:
            return fh.read()

    def test_json_rule_asks_for_the_status_of_the_newest_commit(self):
        rules = json.loads(self.read("kurallar.json"))
        k09 = next(r for r in rules["decision_table"]["rules"] if r["id"] == "K-09")
        self.assertEqual(k09["conditions"], ["PR riskli bir yolu değiştiriyor.", self.CONDITION])
        self.assertEqual(k09["action"], self.ACTION)
        self.assertIn(self.LABEL_NOTE, k09["note"])
        self.assertIn(self.REJECTION, k09["note"])
        self.assertIn("Riskli yol listesini System Architect ve SecOps genişletir.", k09["note"])

    def test_markdown_rule_asks_for_the_status_of_the_newest_commit(self):
        section = self.read("kurallar.md").split("### K-09\n", 1)[1].split("### K-10\n", 1)[0]
        for sentence in ("- PR riskli bir yolu değiştiriyor.", "- " + self.CONDITION, self.ACTION, self.LABEL_NOTE,
                         self.REJECTION,
                         "Betik durumu okuyamazsa onayı yok sayar.",
                         "Riskli yol listesini System Architect ve SecOps genişletir."):
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, section)
        self.assertNotIn("- " + self.OLD_CONDITION, section)
        self.assertNotIn("- " + self.STATUS_ONLY_CONDITION, section)
        self.assertNotIn(self.OLD_ACTION, section)

    def test_rule_text_matches_the_decision_of_the_script(self):
        pr = pull(labels=["secops-onay"], secops_at_head=False)
        self.assertEqual(pr_karar.decide(pr, settings())["action"], self.ACTION)

    def test_rule_text_matches_both_signs_the_script_asks_for(self):
        """The script gives K-09 when the label is missing, and also when the status is missing."""
        for labels, at_head in (([], True), (["secops-onay"], False)):
            with self.subTest(labels=labels, at_head=at_head):
                pr = pull(labels=labels, secops_at_head=at_head)
                self.assertEqual(pr_karar.decide(pr, settings())["rule"], "K-09")

    def test_version_history_names_the_change(self):
        for name in ("kurallar.md", "kurallar.json"):
            with self.subTest(name=name):
                self.assertIn("1.1.9 (AJA-4001): K-09 kural metni değişti.", self.read(name))


if __name__ == "__main__":
    unittest.main()
