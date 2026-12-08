"""The record tool leaves other repositories alone and writes under a lock (AJA-7032).

A run names some repositories. Records of every other repository stay as they are.
Two writers never lose each other's record. The tests use no network.

Run: python3 -I -m unittest discover -s birlestirme/tests
"""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from test_kayit_satiri import COMMITTERS, FakePaperclip
from test_v110 import HEAD
import pr_kayit_uret

SAMPLE = json.loads(
    (Path(__file__).with_name("ornekler") / "aja-7032.json").read_text(encoding="utf-8"))
OTHER = "karacaismail/frappesetup"
ENVIRONMENT = {
    "PAPERCLIP_API_URL": "https://example.invalid",
    "PAPERCLIP_READ_ONLY_API_KEY": "test-key",
    "PAPERCLIP_COMPANY_ID": "company",
}


def sample_pulls(repos):
    for repo in sorted(set(repos)):
        for pr in SAMPLE["open_pulls"]:
            yield repo, pr


def open_pr(number):
    return {"number": number, "state": "open", "body": "",
            "head": {"sha": HEAD, "ref": "pc/AJA-1"}}


def paperclip_with_author_lines(repo, *numbers):
    paperclip = FakePaperclip()
    for number in numbers:
        paperclip.comments["AJA-1"].append({
            "companyId": "company", "issueId": "AJA-1", "authorType": "agent",
            "authorAgentId": "author", "body": f"PR-YAZAR {repo}#{number} {HEAD}",
            "createdAt": "t", "updatedAt": "t"})
    return paperclip


class RegistryFile(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "pr-kayitlari.json"
        self.path.write_text(json.dumps(SAMPLE["registry"]), encoding="utf-8")

    def stored(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def run_tool(self, repos, pulls=sample_pulls):
        with patch.dict("os.environ", ENVIRONMENT), \
                patch("sys.argv", ["pr_kayit_uret.py", *repos, "--registry", str(self.path)]), \
                patch.object(pr_kayit_uret, "open_pulls", pulls), \
                patch.object(pr_kayit_uret, "paperclip_reader",
                             return_value=FakePaperclip().read):
            pr_kayit_uret.main()


class OtherRepositories(RegistryFile):
    def test_single_repository_run_keeps_other_repositories(self):
        self.run_tool(SAMPLE["repos"])
        stored = self.stored()
        for key in SAMPLE["kept"]:
            with self.subTest(key=key):
                self.assertEqual(stored.get(key), SAMPLE["registry"][key])

    def test_named_repository_still_loses_closed_pull_requests(self):
        self.run_tool(SAMPLE["repos"])
        stored = self.stored()
        for key in SAMPLE["dropped"]:
            with self.subTest(key=key):
                self.assertNotIn(key, stored)

    def test_old_name_of_a_named_repository_is_not_kept(self):
        registry = {"metafrappe/backend#5": SAMPLE["registry"]["atonota/corecore#12"],
                    f"{OTHER}#164": SAMPLE["registry"][f"{OTHER}#164"]}
        self.path.write_text(json.dumps(registry), encoding="utf-8")
        self.run_tool(["atonota/corecore"], pulls=lambda repos: iter(()))
        self.assertEqual(self.stored(), {f"{OTHER}#164": registry[f"{OTHER}#164"]})

    def test_readme_documents_other_repositories_and_the_lock(self):
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("Betik komutta olmayan deponun kayıtlarına dokunmaz.", readme)
        self.assertIn("Betik kayıt dosyasını kilitle yazar.", readme)


class WriteLock(RegistryFile):
    def write_line(self, paperclip, number, read=None):
        return pr_kayit_uret.write_registry_line(
            self.path, OTHER, open_pr(number), "company", COMMITTERS, read or paperclip.read)

    def test_two_line_writers_do_not_lose_a_record(self):
        paperclip = paperclip_with_author_lines(OTHER, 201, 202)
        # Both writers meet here after reading the file. A lock lets only one writer in.
        meeting = threading.Barrier(2)
        waited = threading.local()

        def read(path):
            if not getattr(waited, "done", False):
                waited.done = True
                try:
                    meeting.wait(timeout=1)
                except threading.BrokenBarrierError:
                    pass
            return paperclip.read(path)

        writers = [threading.Thread(target=self.write_line, args=(paperclip, number, read))
                   for number in (201, 202)]
        for writer in writers:
            writer.start()
        for writer in writers:
            writer.join(timeout=10)
        stored = self.stored()
        self.assertIn(f"{OTHER}#201", stored)
        self.assertIn(f"{OTHER}#202", stored)

    def test_full_run_does_not_overwrite_a_line_written_meanwhile(self):
        paperclip = paperclip_with_author_lines(OTHER, 200)
        writer = threading.Thread(target=self.write_line, args=(paperclip, 200))

        def pulls(repos):
            # The full run has read the file. Another agent writes a K-18 line now.
            writer.start()
            writer.join(timeout=0.5)
            return sample_pulls(repos)

        self.run_tool(SAMPLE["repos"], pulls=pulls)
        writer.join(timeout=10)
        stored = self.stored()
        self.assertIn(f"{OTHER}#200", stored)
        self.assertIn("atonota/safeboard#11", stored)

    def test_writer_gives_up_when_the_lock_stays_taken(self):
        paperclip = paperclip_with_author_lines(OTHER, 203)
        before = self.path.read_text(encoding="utf-8")
        with pr_kayit_uret.registry_lock(self.path):
            with patch.object(pr_kayit_uret, "LOCK_WAIT_SECONDS", 0.2):
                with self.assertRaises(pr_kayit_uret.LockTimeout):
                    self.write_line(paperclip, 203)
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)

    def test_run_leaves_only_the_lock_file_behind(self):
        self.run_tool(SAMPLE["repos"])
        leftovers = [item.name for item in self.path.parent.iterdir()
                     if item.name != self.path.name and not item.name.endswith(".kilit")]
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
