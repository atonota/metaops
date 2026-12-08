"""K-09 knows both names of the metaops repository (AJA-7286, AJA-7334).

The repository moved on GitHub from `karacaismail/metaops` to `atonota/metaops`.
The rules keep the risky path list under `karacaismail/metaops`. A path in that
list must need SecOps under both names. No network is used.

Run: python3 -I -m unittest discover -s birlestirme/tests
"""
import json
import unittest
from pathlib import Path

from test_k09_son_commit import pr_karar, pull, settings

RULES_DIR = Path(__file__).resolve().parents[1]
OLD = "karacaismail/metaops"
NEW = "atonota/metaops"
METAOPS_NAMES = (NEW, "Atonota/MetaOps", OLD, "KaracaIsmail/MetaOps")
RISKY_PATHS = ("outbox_pull.py", "nobet/outbox_pull.py")
SAFE_PATHS = ("docs/notes.md", "nobet/outbox_pull.py.bak")


class MetaopsNames(unittest.TestCase):
    def test_both_names_are_mapped(self):
        self.assertEqual(pr_karar.load_settings()["repository_aliases"][NEW], OLD)
        self.assertEqual(pr_karar.REPOSITORY_RENAMES[OLD], NEW)

    def test_scoped_lists_use_the_alias_target(self):
        """A list under an alias source would never be read. The rules must not hold one."""
        rules = json.loads((RULES_DIR / "kurallar.json").read_text(encoding="utf-8"))
        k09 = next(rule for rule in rules["decision_table"]["rules"] if rule["id"] == "K-09")
        aliases = rules["settings"]["repository_aliases"]
        for config in (k09, rules["settings"]):
            self.assertEqual(sorted(set(config["risky_paths_by_repository"]) & set(aliases)), [])


class MetaopsOutboxPull(unittest.TestCase):
    def decide(self, repo, path, scoped=("**/outbox_pull.py",)):
        config = settings()
        config["risky_paths_by_repository"][OLD] = list(scoped)
        return pr_karar.decide(pull(repo=repo, paths=[path]), config)

    def test_outbox_pull_needs_secops_under_both_names(self):
        for repo in METAOPS_NAMES:
            for path in RISKY_PATHS:
                with self.subTest(repo=repo, path=path):
                    result = self.decide(repo, path)
                    self.assertEqual(result["rule"], "K-09")
                    self.assertEqual(result["paths"], [path])

    def test_other_paths_keep_their_decision(self):
        for repo in METAOPS_NAMES:
            for path in SAFE_PATHS:
                with self.subTest(repo=repo, path=path):
                    self.assertNotEqual(self.decide(repo, path)["rule"], "K-09")

    def test_folder_entry_covers_files_below_it(self):
        for repo in (NEW, OLD):
            with self.subTest(repo=repo):
                inside = self.decide(repo, "deploy/opsbot/run.sh", ["deploy/opsbot/"])
                outside = self.decide(repo, "deploy/opsbot.sh", ["deploy/opsbot/"])
                self.assertEqual(inside["rule"], "K-09")
                self.assertNotEqual(outside["rule"], "K-09")

    def test_other_repository_does_not_borrow_the_list(self):
        self.assertNotEqual(self.decide("atonota/corecore", "nobet/outbox_pull.py")["rule"], "K-09")


class RenamedRepository(unittest.TestCase):
    def test_list_under_the_new_github_name_covers_the_old_name(self):
        """A moved repository without a rule alias is found through REPOSITORY_RENAMES."""
        config = settings()
        config["risky_paths_by_repository"]["atonota/corecore-web"] = ["**/outbox_pull.py"]
        for repo in ("metafrappe/frontend", "MetaFrappe/Frontend", "atonota/corecore-web"):
            with self.subTest(repo=repo):
                result = pr_karar.decide(pull(repo=repo, paths=["nobet/outbox_pull.py"]), config)
                self.assertEqual(result["rule"], "K-09")


if __name__ == "__main__":
    unittest.main()
