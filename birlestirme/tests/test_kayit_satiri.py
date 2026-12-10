"""The tool writes PR-YAZAR, PR-KABUL and K-18 records from the pull request (AJA-6317)."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_pr_karar import pr_karar, pull, settings
from test_v110 import HEAD, MAIN, REPO
import pr_kayit_uret

TEAMS = {"team-a": ["committer-a"], "team-b": ["committer-b"]}
COMMITTERS = {"committer-a", "committer-b"}


class FakePaperclip:
    """Paperclip with one linked issue, AJA-1, that the author worked on."""

    def __init__(self):
        self.issues = {"AJA-1": {"id": "AJA-1", "identifier": "AJA-1",
                                 "companyId": "company", "assigneeAgentId": "author"}}
        self.comments = {"AJA-1": []}
        self.runs = {"AJA-1": [{"agentId": "author"}]}
        self.activity = {"AJA-1": []}
        self.posted = []
        self.clock = 0

    def read(self, path):
        if path.startswith("heartbeat-runs/"):
            return None
        _, issue, *rest = path.split("/")
        table = {"comments": self.comments, "runs": self.runs,
                 "activity": self.activity, "": self.issues}[rest[0] if rest else ""]
        return table.get(issue)

    def post(self, caller):
        def post(issue_id, body):
            self.clock += 1
            stamp = f"2026-12-02T10:00:{self.clock:02d}Z"
            item = {"id": f"c{self.clock}", "companyId": "company", "issueId": issue_id,
                    "authorType": "agent", "authorAgentId": caller, "body": body,
                    "createdAt": stamp, "updatedAt": stamp}
            self.comments[issue_id].append(item)
            self.posted.append((issue_id, body))
            return item
        return post


def open_pr():
    return {"number": 7, "head": {"sha": HEAD, "ref": "pc/AJA-1"}, "body": ""}


class AuthorLine(unittest.TestCase):
    def setUp(self):
        self.paperclip = FakePaperclip()

    def line(self, caller="author", pr=None):
        return pr_kayit_uret.author_line(
            REPO, pr or open_pr(), caller, "company", self.paperclip.read)

    def test_builds_author_line_from_pull_request(self):
        issue, body = self.line()
        self.assertEqual(issue, "AJA-1")
        self.assertEqual(body, f"PR-YAZAR {REPO}#7 {HEAD}")

    def test_written_line_satisfies_registry_and_decision_script(self):
        issue, body = self.line()
        pr_kayit_uret.post_once(self.paperclip.read, self.paperclip.post("author"),
                                issue, "author", "company", body)
        registry, _ = pr_kayit_uret.build_records(
            [(REPO, open_pr())], {}, "company", COMMITTERS, self.paperclip.read, freeze=False)
        self.assertEqual(registry[f"{REPO}#7"],
                         {"issue_id": "AJA-1", "author_agent_id": "author", "head": HEAD})

    def test_agent_without_assignment_or_run_cannot_claim(self):
        for assignee, runs in (("someone", [{"agentId": "author"}]),
                               ("author", [{"agentId": "someone"}]),
                               ("author", None)):
            with self.subTest(assignee=assignee, runs=runs):
                self.paperclip.issues["AJA-1"]["assigneeAgentId"] = assignee
                self.paperclip.runs["AJA-1"] = runs
                with self.assertRaises(pr_kayit_uret.LineError):
                    self.line()

    def test_historical_assignment_counts(self):
        self.paperclip.issues["AJA-1"]["assigneeAgentId"] = "qa"
        self.paperclip.activity["AJA-1"] = [{
            "action": "issue.updated", "companyId": "company",
            "createdAt": "2026-12-02T09:00:00Z",
            "details": {"changes": {"assigneeAgentId": {"to": "author"}}},
        }]
        self.assertEqual(self.line()[0], "AJA-1")

    def test_pull_request_without_issue_is_rejected(self):
        pr = open_pr()
        pr["head"]["ref"] = "feature"
        with self.assertRaises(pr_kayit_uret.LineError):
            self.line(pr=pr)

    def test_old_or_short_head_is_rejected(self):
        pr = open_pr()
        pr["head"]["sha"] = HEAD[:7]
        with self.assertRaises(pr_kayit_uret.LineError):
            self.line(pr=pr)

    def test_second_author_is_rejected(self):
        self.paperclip.comments["AJA-1"].append({
            "companyId": "company", "issueId": "AJA-1", "authorType": "agent",
            "authorAgentId": "other", "body": f"PR-YAZAR {REPO}#7 {HEAD}",
            "createdAt": "t", "updatedAt": "t"})
        with self.assertRaises(pr_kayit_uret.LineError):
            self.line()

    def test_accepter_cannot_become_author(self):
        self.paperclip.comments["AJA-1"].append({
            "companyId": "company", "issueId": "AJA-1", "authorType": "agent",
            "authorAgentId": "author", "body": f"PR-KABUL {REPO}#7 {MAIN}",
            "createdAt": "t", "updatedAt": "t"})
        with self.assertRaises(pr_kayit_uret.LineError):
            self.line()


class AcceptanceLine(unittest.TestCase):
    def setUp(self):
        self.paperclip = FakePaperclip()
        self.paperclip.comments["AJA-1"].append({
            "companyId": "company", "issueId": "AJA-1", "authorType": "agent",
            "authorAgentId": "author", "body": f"PR-YAZAR {REPO}#7 {HEAD}",
            "createdAt": "t", "updatedAt": "t"})

    def line(self, caller):
        return pr_kayit_uret.acceptance_line(
            REPO, open_pr(), caller, "company", TEAMS, self.paperclip.read)

    def test_builds_acceptance_line_for_author_issue(self):
        self.assertEqual(self.line("committer-a"),
                         ("AJA-1", f"PR-KABUL {REPO}#7 {HEAD}"))

    def test_author_cannot_write_own_acceptance(self):
        with self.assertRaises(pr_kayit_uret.LineError):
            self.line("author")

    def test_committer_author_cannot_accept_and_own_team_cannot_accept(self):
        self.paperclip.issues["AJA-1"]["assigneeAgentId"] = "committer-a"
        self.paperclip.comments["AJA-1"][0]["authorAgentId"] = "committer-a"
        for caller in ("committer-a",):
            with self.subTest(caller=caller), self.assertRaises(pr_kayit_uret.LineError):
                self.line(caller)
        self.assertEqual(self.line("committer-b")[0], "AJA-1")

    def test_non_committer_cannot_accept(self):
        with self.assertRaises(pr_kayit_uret.LineError):
            self.line("qa")

    def test_missing_author_record_blocks_acceptance(self):
        self.paperclip.comments["AJA-1"] = []
        with self.assertRaises(pr_kayit_uret.LineError):
            self.line("committer-a")

    def test_written_acceptance_carries_committer_and_head(self):
        issue, body = self.line("committer-b")
        pr_kayit_uret.post_once(self.paperclip.read, self.paperclip.post("committer-b"),
                                issue, "committer-b", "company", body)
        records = [(item["authorAgentId"], *item["body"].split(" ")[::2])
                   for item in self.paperclip.comments["AJA-1"]]
        self.assertIn(("committer-b", "PR-KABUL", HEAD), records)


class RegistryLine(unittest.TestCase):
    def setUp(self):
        self.paperclip = FakePaperclip()
        self.paperclip.comments["AJA-1"].append({
            "companyId": "company", "issueId": "AJA-1", "authorType": "agent",
            "authorAgentId": "author", "body": f"PR-YAZAR {REPO}#7 {HEAD}",
            "createdAt": "t", "updatedAt": "t"})

    def test_k18_entry_is_written_and_kept_other_keys(self):
        existing = {"ci_inputs": {REPO: ["checks/runner.py"]},
                    "other/repo#1": {"issue_id": "AJA-9", "author_agent_id": "x", "head": MAIN}}
        updated, changed = pr_kayit_uret.registry_line(
            REPO, open_pr(), existing, "company", COMMITTERS, self.paperclip.read)
        self.assertTrue(changed)
        self.assertEqual(updated["other/repo#1"], existing["other/repo#1"])
        self.assertEqual(updated["ci_inputs"], existing["ci_inputs"])
        self.assertEqual(updated[f"{REPO}#7"],
                         {"issue_id": "AJA-1", "author_agent_id": "author", "head": HEAD})
        # Paperclip ortamı sabitlenir; test ajan ortamına bağlı kalmaz.
        paperclip_env = {"PAPERCLIP_API_URL": "https://example.invalid",
                         "PAPERCLIP_API_KEY": "test", "PAPERCLIP_COMPANY_ID": "company"}
        with patch.dict("os.environ", paperclip_env), \
                patch.object(pr_karar, "trusted_registry", return_value=updated):
            with patch.object(pr_karar, "committer_acceptance", return_value="missing"):
                pr = pull(head=HEAD)
                pr["committer_acceptance"] = pr_karar.paperclip_evidence(pr, settings())
        self.assertNotEqual(pr_karar.decide(pr, settings())["rule"], "K-18")

    def test_k18_entry_is_not_written_twice(self):
        first, changed = pr_kayit_uret.registry_line(
            REPO, open_pr(), {}, "company", COMMITTERS, self.paperclip.read)
        self.assertTrue(changed)
        second, changed = pr_kayit_uret.registry_line(
            REPO, open_pr(), first, "company", COMMITTERS, self.paperclip.read)
        self.assertFalse(changed)
        self.assertEqual(first, second)

    def test_unverified_author_has_no_k18_entry(self):
        self.paperclip.comments["AJA-1"] = []
        with self.assertRaises(pr_kayit_uret.LineError):
            pr_kayit_uret.registry_line(
                REPO, open_pr(), {}, "company", COMMITTERS, self.paperclip.read)


class WriteOnce(unittest.TestCase):
    def test_same_line_is_not_posted_twice(self):
        paperclip = FakePaperclip()
        body = f"PR-YAZAR {REPO}#7 {HEAD}"
        post = paperclip.post("author")
        self.assertTrue(pr_kayit_uret.post_once(
            paperclip.read, post, "AJA-1", "author", "company", body))
        self.assertFalse(pr_kayit_uret.post_once(
            paperclip.read, post, "AJA-1", "author", "company", body))
        self.assertEqual(paperclip.posted, [("AJA-1", body)])

    def test_line_is_posted_alone(self):
        paperclip = FakePaperclip()
        body = f"PR-KABUL {REPO}#7 {HEAD}"
        pr_kayit_uret.post_once(paperclip.read, paperclip.post("committer-b"),
                                "AJA-1", "committer-b", "company", body)
        self.assertEqual(paperclip.comments["AJA-1"][-1]["body"], body)

    def test_other_agents_identical_line_does_not_count_as_written(self):
        paperclip = FakePaperclip()
        body = f"PR-KABUL {REPO}#7 {HEAD}"
        paperclip.post("committer-a")("AJA-1", body)
        self.assertTrue(pr_kayit_uret.post_once(
            paperclip.read, paperclip.post("committer-b"), "AJA-1", "committer-b",
            "company", body))

    def test_edited_line_does_not_count_as_written(self):
        # AJA-6481: claims() skips an edited comment, so post_once must write a fresh one.
        paperclip = FakePaperclip()
        body = f"PR-YAZAR {REPO}#7 {HEAD}"
        paperclip.post("author")("AJA-1", body)
        paperclip.comments["AJA-1"][-1]["updatedAt"] = "2026-12-02T11:00:00Z"
        self.assertTrue(pr_kayit_uret.post_once(
            paperclip.read, paperclip.post("author"), "AJA-1", "author", "company", body))
        self.assertEqual(len(paperclip.posted), 2)
        registry, _ = pr_kayit_uret.build_records(
            [(REPO, open_pr())], {}, "company", COMMITTERS, paperclip.read, freeze=False)
        self.assertEqual(registry[f"{REPO}#7"]["author_agent_id"], "author")

    def test_line_without_provenance_does_not_count_as_written(self):
        paperclip = FakePaperclip()
        body = f"PR-YAZAR {REPO}#7 {HEAD}"
        for extra in ({"authorUserId": "user"}, {"onBehalfOfUserId": "local-board"}):
            paperclip.post("author")("AJA-1", body)
            paperclip.comments["AJA-1"][-1].update(extra)
            self.assertTrue(pr_kayit_uret.post_once(
                paperclip.read, paperclip.post("author"), "AJA-1", "author",
                "company", body))
            paperclip.comments["AJA-1"].clear()

    def test_line_on_another_issue_does_not_count_as_written(self):
        paperclip = FakePaperclip()
        body = f"PR-YAZAR {REPO}#7 {HEAD}"
        paperclip.post("author")("AJA-1", body)
        paperclip.comments["AJA-1"][-1]["issueId"] = "AJA-2"
        self.assertTrue(pr_kayit_uret.post_once(
            paperclip.read, paperclip.post("author"), "AJA-1", "author", "company", body))

    def test_registry_file_is_not_rewritten_when_unchanged(self):
        paperclip = FakePaperclip()
        paperclip.comments["AJA-1"].append({
            "companyId": "company", "issueId": "AJA-1", "authorType": "agent",
            "authorAgentId": "author", "body": f"PR-YAZAR {REPO}#7 {HEAD}",
            "createdAt": "t", "updatedAt": "t"})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "kayit.json"
            path.write_text("{}\n", encoding="utf-8")
            self.assertTrue(pr_kayit_uret.write_registry_line(
                path, REPO, open_pr(), "company", COMMITTERS, paperclip.read))
            before = path.stat().st_mtime_ns
            self.assertFalse(pr_kayit_uret.write_registry_line(
                path, REPO, open_pr(), "company", COMMITTERS, paperclip.read))
            self.assertEqual(path.stat().st_mtime_ns, before)
            self.assertIn(f"{REPO}#7", json.loads(path.read_text(encoding="utf-8")))


class ReadFunctionsKeepTheirNames(unittest.TestCase):
    def test_team_b_handoff_reads_are_unchanged(self):
        for name in ("committer_acceptance", "paperclip_evidence", "trusted_registry",
                     "agent_comment_has_provenance", "marker_repository_names",
                     "load_transition_list", "data_file_path"):
            self.assertTrue(callable(getattr(pr_karar, name)), name)


if __name__ == "__main__":
    unittest.main()
