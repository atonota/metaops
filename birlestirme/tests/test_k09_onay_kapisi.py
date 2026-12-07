"""The approval gate script is a K-09 risky path (AJA-7313).

The `onay-kapisi` workflow runs `birlestirme/onay_kapisi.py` from the pull
request's own copy. A pull request could weaken that script without SecOps.
No network is used.
"""
import json
import unittest
from pathlib import Path

from test_k09_son_commit import pr_karar, pull, settings

RULES_DIR = Path(__file__).resolve().parents[1]
GATE = "birlestirme/onay_kapisi.py"


class OnayKapisiPath(unittest.TestCase):
    def decide(self, repo, paths, labels=()):
        return pr_karar.decide(pull(repo=repo, paths=paths, labels=labels), settings())

    def test_gate_script_requires_secops_in_every_repository(self):
        for repo in ("atonota/metaops", "atonota/corecore", "karacaismail/frappesetup"):
            with self.subTest(repo=repo):
                result = self.decide(repo, [GATE])
                self.assertEqual(result["rule"], "K-09")
                self.assertEqual(result["paths"], [GATE])

    def test_similar_path_keeps_its_decision(self):
        for path in (GATE + ".bak", "birlestirme/tests/test_onay_kapisi.py"):
            with self.subTest(path=path):
                self.assertEqual(self.decide("atonota/metaops", [path])["rule"], "K-10")

    def test_ultrafix_cannot_run_on_gate_script(self):
        # K-21 only applies to repositories connected to ProPR.
        result = self.decide("atonota/corecore", [GATE], ["ultrafix"])
        self.assertEqual(result["rule"], "K-21")
        self.assertEqual(result.get("paths"), [GATE])

    def test_both_lists_name_the_gate_script(self):
        rules = json.loads((RULES_DIR / "kurallar.json").read_text(encoding="utf-8"))
        k09 = next(rule for rule in rules["decision_table"]["rules"] if rule["id"] == "K-09")
        self.assertIn(GATE, k09["risky_paths"])
        self.assertIn(GATE, rules["settings"]["risky_paths"])


if __name__ == "__main__":
    unittest.main()
