"""Repository names in the settings stay lowercase (AJA-5016).

The script lowercases the incoming repository name. It does not lowercase the names in
the settings. An uppercase name there would switch a list off without any error.

Run: python3 -I -m unittest discover -s birlestirme/tests
"""
import json
import unittest
from pathlib import Path

from test_k09_son_commit import pr_karar, settings

RULES_DIR = Path(__file__).resolve().parents[1]
CORECORE = "atonota/corecore"
ALLOW_LIST = "dev/ai_readiness/scheduler_allow_list.py"


def uppercase_repository_names(rules):
    """Return every repository name in the settings that is not lowercase."""
    config = rules["settings"]
    k09 = next(rule for rule in rules["decision_table"]["rules"] if rule["id"] == "K-09")
    names = list(config["propr_repositories"])
    names += config["risky_paths_by_repository"]
    names += k09["risky_paths_by_repository"]
    names += config["repository_aliases"]
    names += config["repository_aliases"].values()
    return sorted({name for name in names if name != name.lower()})


class RepositoryNameCase(unittest.TestCase):
    def rules(self):
        return json.loads((RULES_DIR / "kurallar.json").read_text(encoding="utf-8"))

    def test_repository_names_in_the_settings_are_lowercase(self):
        self.assertEqual(uppercase_repository_names(self.rules()), [])

    def test_limit_file_repository_names_are_lowercase(self):
        limits = json.loads((RULES_DIR / "sinirlar.json").read_text(encoding="utf-8"))
        self.assertEqual([name for name in limits["repository_limits"] if name != name.lower()], [])

    def test_an_uppercase_name_is_caught_in_every_list(self):
        def scoped(rules):
            paths = rules["settings"]["risky_paths_by_repository"]
            paths["Atonota/CoreCore"] = paths.pop(CORECORE)

        def scoped_rule(rules):
            k09 = next(rule for rule in rules["decision_table"]["rules"] if rule["id"] == "K-09")
            k09["risky_paths_by_repository"] = {"Atonota/CoreCore": []}

        def alias_key(rules):
            rules["settings"]["repository_aliases"]["Atonota/CoreCore"] = CORECORE

        def alias_value(rules):
            rules["settings"]["repository_aliases"]["metafrappe/backend"] = "Atonota/CoreCore"

        def propr(rules):
            rules["settings"]["propr_repositories"].append("Atonota/CoreCore")

        for change in (scoped, scoped_rule, alias_key, alias_value, propr):
            with self.subTest(change=change.__name__):
                rules = self.rules()
                change(rules)
                self.assertEqual(uppercase_repository_names(rules), ["Atonota/CoreCore"])

    def test_an_uppercase_scoped_name_would_switch_the_list_off(self):
        # This is why the names must be lowercase: the script lowercases only the incoming name.
        config = settings()
        config["risky_paths_by_repository"] = {"Atonota/CoreCore": [ALLOW_LIST]}
        self.assertEqual(pr_karar.risky_changed_paths([ALLOW_LIST], CORECORE, config), set())


if __name__ == "__main__":
    unittest.main()
