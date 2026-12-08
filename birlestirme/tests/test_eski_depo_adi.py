"""Kayıt dosyası eski depo adını tutsa da betik kaydı bulur (AJA-7327)."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_pr_karar import pr_karar

HEAD = "a" * 40
ENV = {"PAPERCLIP_API_URL": "http://paperclip.invalid", "PAPERCLIP_API_KEY": "fixture",
       "PAPERCLIP_COMPANY_ID": "company"}


class OldRepositoryNameRecords(unittest.TestCase):
    def registry(self, data):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name, "pr-kayitlari.json")
        path.write_text(json.dumps(data), encoding="utf-8")
        patcher = patch.dict(os.environ, {**ENV, "BIRLESTIRME_PR_KAYITLARI": str(path)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_metaops_rename_is_known(self):
        self.assertEqual(pr_karar.REPOSITORY_RENAMES["karacaismail/metaops"], "atonota/metaops")

    def test_author_record_under_old_name_is_found(self):
        self.registry({"karacaismail/metaops#108": {
            "issue_id": "issue", "author_agent_id": "dev", "head": HEAD}})
        pr = {"repo": "atonota/metaops", "number": 108, "head": HEAD}
        with patch.object(pr_karar, "committer_acceptance", return_value="accepted") as accept:
            self.assertEqual(pr_karar.paperclip_evidence(pr, {"committer_teams": {}}), "accepted")
        self.assertEqual(accept.call_args.args[3], "issue")
        self.assertEqual(accept.call_args.kwargs["author_head"], HEAD)

    def test_current_name_record_wins_over_old_name(self):
        self.registry({
            "karacaismail/metaops#110": {"issue_id": "old", "author_agent_id": "dev", "head": HEAD},
            "atonota/metaops#110": {"issue_id": "new", "author_agent_id": "dev", "head": HEAD},
        })
        pr = {"repo": "atonota/metaops", "number": 110, "head": HEAD}
        with patch.object(pr_karar, "committer_acceptance", return_value="accepted") as accept:
            pr_karar.paperclip_evidence(pr, {"committer_teams": {}})
        self.assertEqual(accept.call_args.args[3], "new")

    def test_unrelated_repository_record_is_not_used(self):
        self.registry({"karacaismail/frappesetup#108": {
            "issue_id": "issue", "author_agent_id": "dev", "head": HEAD}})
        pr = {"repo": "atonota/metaops", "number": 108, "head": HEAD}
        with patch.object(pr_karar, "committer_acceptance") as accept:
            self.assertEqual(pr_karar.paperclip_evidence(pr, {"committer_teams": {}}), "unknown")
        accept.assert_not_called()

    def test_ci_inputs_and_check_aliases_under_old_name_are_found(self):
        self.registry({
            "ci_inputs": {"karacaismail/metaops": ["birlestirme/**"]},
            "check_aliases": {"karacaismail/metaops": {"test": "test (pr)"}},
        })
        self.assertEqual(pr_karar.protected_ci_inputs("atonota/metaops"), ("birlestirme/**",))
        self.assertEqual(pr_karar.check_aliases("atonota/metaops"), {"test": "test (pr)"})

    def test_ci_inputs_current_name_wins(self):
        self.registry({"ci_inputs": {"karacaismail/metaops": ["eski/**"],
                                     "atonota/metaops": ["yeni/**"]}})
        self.assertEqual(pr_karar.protected_ci_inputs("atonota/metaops"), ("yeni/**",))


if __name__ == "__main__":
    unittest.main()
