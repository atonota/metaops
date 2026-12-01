#!/usr/bin/env python3
"""K-20: the script makes no decision from a copy behind origin/main (AJA-3794).

The git tests use throwaway local repositories. No network is used.
Run: python3 -I -m unittest discover -s birlestirme/tests
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_pr_karar import pr_karar

ME = "35493655+karacaismail@users.noreply.github.com"
GIT_ENV = {
    **{k: v for k, v in os.environ.items() if k not in pr_karar.GIT_LOCATION_VARIABLES},
    "GIT_AUTHOR_NAME": "karacaismail", "GIT_AUTHOR_EMAIL": ME,
    "GIT_COMMITTER_NAME": "karacaismail", "GIT_COMMITTER_EMAIL": ME,
}


def git(directory, *args):
    subprocess.run(["git", "-C", directory, *args], check=True, capture_output=True, text=True, env=GIT_ENV)


def commit(directory, name):
    with open(os.path.join(directory, name), "w", encoding="utf-8") as fh:
        fh.write(name)
    git(directory, "add", name)
    git(directory, "commit", "-q", "-m", name)


class CopyStatus(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.origin = os.path.join(root, "origin.git")
        self.copy = os.path.join(root, "copy")
        self.other = os.path.join(root, "other")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.origin], check=True, env=GIT_ENV)
        subprocess.run(["git", "clone", "-q", self.origin, self.other], check=True, capture_output=True, env=GIT_ENV)
        git(self.other, "checkout", "-q", "-b", "main")
        commit(self.other, "a.txt")
        os.mkdir(os.path.join(self.other, "birlestirme"))
        commit(self.other, "birlestirme/kurallar.json")
        git(self.other, "push", "-q", "origin", "main")
        subprocess.run(["git", "clone", "-q", self.origin, self.copy], check=True, capture_output=True, env=GIT_ENV)

    def tearDown(self):
        self.tmp.cleanup()

    def state(self, directory=None):
        return pr_karar.copy_status(directory or os.path.join(self.copy, "birlestirme"))["state"]

    def test_current_copy_is_current(self):
        self.assertEqual(self.state(), "current")

    def test_copy_behind_origin_main_is_behind_even_without_fetch(self):
        commit(self.other, "b.txt")
        git(self.other, "push", "-q", "origin", "main")
        self.assertEqual(self.state(), "behind")

    def test_fetched_but_not_merged_copy_is_behind(self):
        commit(self.other, "b.txt")
        git(self.other, "push", "-q", "origin", "main")
        git(self.copy, "fetch", "-q", "origin")
        self.assertEqual(self.state(), "behind")

    def test_branch_that_contains_origin_main_is_current(self):
        git(self.copy, "checkout", "-q", "-b", "is")
        commit(self.copy, "c.txt")
        self.assertEqual(self.state(), "current")

    def assert_blocks_copy(self, directory=None):
        result = pr_karar.stale_copy_decision({"state": self.state(directory)})
        self.assertIsNotNone(result)
        self.assertEqual(result["rule"], "K-20")

    def test_copy_nested_in_another_checkout_is_blocked(self):
        nested = os.path.join(self.copy, "nested", "birlestirme")
        os.makedirs(nested)
        self.assert_blocks_copy(nested)

    def test_uncommitted_changes_in_rule_directory_are_blocked(self):
        tracked = os.path.join(self.copy, "birlestirme", "kurallar.json")
        untracked = os.path.join(self.copy, "birlestirme", "yeni.json")
        with open(tracked, "a", encoding="utf-8") as fh:
            fh.write("changed")
        with self.subTest(change="unstaged"):
            self.assert_blocks_copy()
        git(self.copy, "add", tracked)
        with self.subTest(change="staged"):
            self.assert_blocks_copy()
        git(self.copy, "restore", "--source=HEAD", "--staged", "--worktree", tracked)
        with open(untracked, "w", encoding="utf-8") as fh:
            fh.write("{}")
        with self.subTest(change="untracked"):
            self.assert_blocks_copy()

    def test_committed_changes_in_rule_directory_are_blocked(self):
        commit(self.copy, "birlestirme/yeni.json")
        self.assert_blocks_copy()

    def test_git_config_overrides_are_not_passed_to_git(self):
        overrides = {
            "GIT_CONFIG_COUNT": "0",
            "GIT_CONFIG_KEY_2": "unused",
            "GIT_CONFIG_VALUE_2": "unused",
            "GIT_CONFIG_PARAMETERS": "",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
        }
        with patch.dict(os.environ, overrides), patch.object(
            pr_karar.subprocess, "run", wraps=subprocess.run
        ) as run:
            self.assertEqual(self.state(), "current")
        for call in run.call_args_list:
            self.assertFalse(overrides.keys() & call.kwargs["env"].keys())

    def test_missing_origin_is_unreadable(self):
        git(self.copy, "remote", "remove", "origin")
        self.assertEqual(self.state(), "unreadable")

    def test_origin_without_main_is_unreadable(self):
        empty = os.path.join(self.tmp.name, "empty.git")
        subprocess.run(["git", "init", "-q", "--bare", empty], check=True, env=GIT_ENV)
        git(self.copy, "remote", "set-url", "origin", empty)
        self.assertEqual(self.state(), "unreadable")

    def test_folder_outside_git_is_unreadable(self):
        self.assertEqual(self.state(self.tmp.name), "unreadable")


class MainRefusesStaleCopy(unittest.TestCase):
    RAW = {"number": 151, "title": "Bir iş", "headRefOid": "a" * 40, "baseRefName": "main", "isDraft": True,
           "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN", "labels": [], "statusCheckRollup": [], "files": []}

    def run_main(self, state, *extra):
        asked = []

        def github(*args):
            asked.append(" ".join(args))
            if args[0] == "pr" and args[1] == "view":
                return self.RAW
            if args[0] == "pr" and args[1] == "list":
                return [self.RAW]
            return []

        output = io.StringIO()
        status = {"state": state, "head": "1" * 40, "origin_main": "2" * 40}
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys, "argv", ["pr_karar.py", "karacaismail/metaops", *extra, "--json"]))
            stack.enter_context(patch.object(pr_karar, "copy_status", return_value=status))
            stack.enter_context(patch.object(pr_karar, "gh_token", return_value=""))
            stack.enter_context(patch.object(pr_karar, "paperclip_evidence", return_value="accepted"))
            stack.enter_context(patch.object(pr_karar, "qa_at_head", return_value=True))
            stack.enter_context(patch.object(pr_karar, "base_is_red", return_value=False))
            stack.enter_context(patch.object(pr_karar, "gh", side_effect=github))
            stack.enter_context(contextlib.redirect_stdout(output))
            pr_karar.main()
        return json.loads(output.getvalue()), asked

    def test_behind_copy_gives_k20_to_rte(self):
        for extra in (("--pr", "151"), ()):
            with self.subTest(extra=extra):
                results, asked = self.run_main("behind", *extra)
                self.assertEqual([r["rule"] for r in results], ["K-20"])
                self.assertEqual(results[0]["owner"], "Team SAFe RTE")
                self.assertEqual(results[0]["number"], 151)
                self.assertIn("kopyası eski", results[0]["action"])
                self.assertFalse([a for a in asked if a.startswith("api")], asked)

    def test_unreadable_origin_main_gives_k20_to_rte(self):
        results, _ = self.run_main("unreadable", "--pr", "151")
        self.assertEqual(results[0]["rule"], "K-20")
        self.assertEqual(results[0]["owner"], "Team SAFe RTE")
        self.assertIn("origin/main", results[0]["action"])

    def test_current_copy_decides_as_before(self):
        results, _ = self.run_main("current", "--pr", "151")
        self.assertEqual(results[0]["rule"], "K-01")

    def test_stale_copy_without_open_prs_still_reports_k20(self):
        output = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys, "argv", ["pr_karar.py", "karacaismail/metaops", "--json"]))
            stack.enter_context(patch.object(pr_karar, "copy_status", return_value={"state": "behind"}))
            stack.enter_context(patch.object(pr_karar, "gh_token", return_value=""))
            stack.enter_context(patch.object(pr_karar, "gh", return_value=[]))
            stack.enter_context(contextlib.redirect_stdout(output))
            pr_karar.main()
        results = json.loads(output.getvalue())
        self.assertEqual([r["rule"] for r in results], ["K-20"])
        self.assertIsNone(results[0]["number"])

    def test_inherited_git_dir_does_not_redirect_the_check(self):
        with tempfile.TemporaryDirectory() as outside:
            with patch.dict(os.environ, {"GIT_DIR": os.path.join(pr_karar.HERE, os.pardir, ".git")}):
                self.assertEqual(pr_karar.copy_status(outside)["state"], "unreadable")

    def test_text_output_names_k20(self):
        output = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys, "argv", ["pr_karar.py", "karacaismail/metaops", "--pr", "151"]))
            stack.enter_context(patch.object(pr_karar, "copy_status", return_value={"state": "behind"}))
            stack.enter_context(patch.object(pr_karar, "gh_token", return_value=""))
            stack.enter_context(patch.object(pr_karar, "gh", return_value=self.RAW))
            stack.enter_context(contextlib.redirect_stdout(output))
            pr_karar.main()
        self.assertIn("#151 K-20", output.getvalue())
        self.assertIn("Team SAFe RTE", output.getvalue())


class RuleFiles(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(pr_karar.HERE, "kurallar.json"), encoding="utf-8") as fh:
            self.rules = json.load(fh)
        with open(os.path.join(pr_karar.HERE, "kurallar.md"), encoding="utf-8") as fh:
            self.text = fh.read()

    def test_k20_is_first_in_the_decision_table_and_goes_to_rte(self):
        first = self.rules["decision_table"]["rules"][0]
        self.assertEqual(first["id"], "K-20")
        self.assertEqual(first["owner"], "rte")

    def test_k20_is_written_in_the_markdown_before_k01(self):
        order = self.text.split("## Karar sırası", 1)[1]
        self.assertIn("### K-20", order)
        self.assertLess(order.index("### K-20"), order.index("### K-01"))

    def test_version_note_names_the_issue(self):
        history = self.text.split("## Sürüm geçmişi", 1)[1]
        notes = [line for line in history.splitlines() if "AJA-3794" in line]
        self.assertEqual(len(notes), 1)
        self.assertIn("K-20", notes[0])
        self.assertIn(self.rules["meta"]["version"], notes[0])
        self.assertIn("Belgenin sürümü %s." % self.rules["meta"]["version"], self.text)


if __name__ == "__main__":
    unittest.main()
