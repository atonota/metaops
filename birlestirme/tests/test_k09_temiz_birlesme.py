#!/usr/bin/env python3
"""K-09 keeps the SecOps approval over a clean merge of the target branch (AJA-6666).

The Committer updates the branch right before the merge. That update is a new commit,
so the `secops/approval` status stays on the older commit. The script keeps the approval
only when it proves that the new commits are untouched merges of the target branch.

Every test builds a small real repository. GitHub answers come from that repository.
No network is used.

Run: python3 -I -m unittest discover -s birlestirme/tests
"""
import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import pr_karar  # noqa: E402

ME = "35493655+karacaismail@users.noreply.github.com"
GREEN = [{"name": "build-and-test", "conclusion": "SUCCESS", "status": "COMPLETED"}]
REPO = "metafrappe/backend"
RISKY = ".github/workflows/ci.yml"
LABEL = "secops-onay"
CI_LINES = ["satir %d" % n for n in range(1, 21)]
START = {RISKY: "\n".join(CI_LINES) + "\n", "app.py": "x = 1\n", "other.txt": "bir\n"}


def settings():
    with open(os.path.join(os.path.dirname(HERE), "kurallar.json"), encoding="utf-8") as fh:
        return copy.deepcopy(json.load(fh)["settings"])


def ci_text(**changed):
    """The CI file with some lines replaced. Example: ci_text(l2="yeni")."""
    lines = list(CI_LINES)
    for key, value in changed.items():
        lines[int(key[1:]) - 1] = value
    return "\n".join(lines) + "\n"


class Depot:
    """A bare repository that plays GitHub. Commits are written without a work tree."""

    def __init__(self, directory):
        self.directory = os.path.join(directory, "github.git")
        self.env = {
            "PATH": os.environ["PATH"], "HOME": directory,
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "karacaismail", "GIT_AUTHOR_EMAIL": ME,
            "GIT_COMMITTER_NAME": "karacaismail", "GIT_COMMITTER_EMAIL": ME,
            "GIT_AUTHOR_DATE": "2026-12-03T10:00:00Z", "GIT_COMMITTER_DATE": "2026-12-03T10:00:00Z",
        }
        subprocess.run(["git", "init", "-q", "--bare", self.directory], check=True, env=self.env)
        # GitHub serves any commit by its ID and accepts a blob filter.
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")
        self.git("config", "uploadpack.allowFilter", "true")
        self.count = 0
        self.blobs = {}
        self.main = None
        self.statuses = {}

    def git(self, *args, text=None, env=None):
        done = subprocess.run(["git", "-C", self.directory, *args], input=text, capture_output=True,
                              text=True, check=True, env={**self.env, **(env or {})})
        return done.stdout.strip()

    def tree(self, files):
        self.count += 1
        index = {"GIT_INDEX_FILE": os.path.join(self.directory, "index-%d" % self.count)}
        entries = []
        for path, content in files.items():
            if content not in self.blobs:
                self.blobs[content] = self.git("hash-object", "-w", "--stdin", text=content)
            entries += ["--cacheinfo", "100644,%s,%s" % (self.blobs[content], path)]
        self.git("update-index", "--add", *entries, env=index)
        return self.git("write-tree", env=index)

    def commit(self, files, *parents, message="Bir iş"):
        tree = files if isinstance(files, str) else self.tree(files)
        self.count += 1
        args = [arg for parent in parents for arg in ("-p", parent)]
        return self.git("commit-tree", tree, *args, "-m", "%s %d" % (message, self.count))

    def clean_merge(self, first, second):
        """What `git merge origin/main` writes when nothing conflicts."""
        tree = self.git("merge-tree", "--write-tree", first, second).splitlines()[0]
        return self.commit(tree, first, second, message="Merge remote-tracking branch 'origin/main'")

    def approve(self, sha, state="success", number=7, base="main"):
        self.statuses.setdefault(sha, []).append({
            "context": "secops/approval", "state": state,
            "description": "SecOps onayı: PR #%d, hedef %s" % (number, base),
        })

    def github(self, broken=()):
        """Stand in for pr_karar.gh. `broken` names the answers GitHub fails to give."""
        calls = []

        def answer(command, target, *args):
            calls.append(target)
            if any(word in target for word in broken):
                raise SystemExit("gh hata verdi")
            root = "repos/%s/" % REPO
            if command != "api" or not target.startswith(root):
                raise KeyError(target)
            path = target[len(root):]
            if path == "branches/main":
                return {"name": "main", "commit": {"sha": self.main}}
            if path.startswith("commits/") and path.endswith("/status?per_page=100"):
                sha = path.split("/")[1]
                found = self.statuses.get(sha, [])
                return {"sha": sha, "total_count": len(found), "statuses": found}
            if path.startswith("compare/"):
                base, head = path[len("compare/"):].split("...")
                count = lambda spec: int(self.git("rev-list", "--count", spec))  # noqa: E731
                ahead, behind = count("%s..%s" % (base, head)), count("%s..%s" % (head, base))
                state = "diverged" if ahead and behind else "ahead" if ahead else "behind" if behind else "identical"
                return {"status": state, "ahead_by": ahead, "behind_by": behind}
            raise KeyError(target)

        answer.calls = calls
        return answer


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.depot = Depot(folder.name)
        d = self.depot
        self.start = d.commit(START)
        # The pull request changes the CI file and one ordinary file. SecOps approved this commit.
        self.approved = d.commit({**START, RISKY: ci_text(l2="pr satiri"), "app.py": "x = 2\n"}, self.start)
        d.approve(self.approved)
        # The target branch moved on in another file.
        d.main = d.commit({**START, "other.txt": "iki\n"}, self.start)
        self.head = d.clean_merge(self.approved, d.main)

    def pull(self, head=None, **override):
        pr = {
            "repo": REPO, "number": 7, "title": "CI değişikliği", "head": head or self.head, "base": "main",
            "is_draft": False, "mergeable": "MERGEABLE", "merge_state": "CLEAN",
            "labels": ["auto-merge", LABEL], "checks": GREEN, "paths": [RISKY, "app.py"],
            "commits": [{"oid": head or self.head, "message": "Bir iş", "author_emails": [ME],
                         "committed_at": "2026-11-28T10:00:00Z"}],
            "approval_labelled_at": "2026-11-28T12:00:00Z", "propr_verdict": "ready",
        }
        pr.update(override)
        return pr

    def kept(self, head=None, broken=(), **override):
        self.github = self.depot.github(broken)
        with patch.object(pr_karar, "gh", side_effect=self.github), \
                patch.object(pr_karar, "repository_url", return_value="file://" + self.depot.directory):
            return pr_karar.secops_kept_by_clean_merge(self.pull(head, **override), settings())

    def more_main(self, text):
        d = self.depot
        d.main = d.commit({**START, "other.txt": text}, d.main)
        return d.main


class KeptApproval(Case):
    def test_clean_merge_of_main_keeps_the_approval(self):
        self.assertIs(self.kept(), True)

    def test_the_strict_check_of_the_head_commit_does_not_change(self):
        # K-16 reads secops_at_head. That check still asks for the status on the newest commit.
        with patch.object(pr_karar, "gh", side_effect=self.depot.github()):
            self.assertIs(pr_karar.secops_at_head(self.pull(), LABEL), False)
            self.assertIs(pr_karar.secops_at_head(self.pull(self.approved), LABEL), True)

    def test_main_changed_a_far_part_of_the_same_risky_file(self):
        # The change of the pull request in the risky file is the same, line for line.
        d = self.depot
        d.main = d.commit({**START, RISKY: ci_text(l18="main satiri")}, self.start)
        head = d.clean_merge(self.approved, d.main)
        self.assertEqual(d.git("show", head + ":" + RISKY), ci_text(l2="pr satiri", l18="main satiri").strip())
        self.assertIs(self.kept(head), True)

    def test_five_merges_in_a_row_keep_the_approval(self):
        head = self.head
        for step in range(4):
            head = self.depot.clean_merge(head, self.more_main("main %d\n" % step))
        self.assertIs(self.kept(head), True)


class OneBrokenCondition(Case):
    """Acceptance 2: each condition alone drops the approval."""

    def test_1_newest_commit_is_not_a_merge(self):
        d = self.depot
        plain = d.commit({**START, RISKY: ci_text(l2="pr satiri"), "app.py": "x = 3\n"}, self.approved)
        self.assertIs(self.kept(plain), False)

    def test_1_newest_commit_has_three_parents(self):
        d = self.depot
        tree = d.git("rev-parse", self.head + "^{tree}")
        octopus = d.commit(tree, self.approved, d.main, self.start)
        self.assertIs(self.kept(octopus), False)

    def test_2_first_parent_chain_never_reaches_an_approved_commit(self):
        self.depot.statuses.clear()
        self.assertIs(self.kept(), False)

    def test_2_ordinary_commit_between_the_approval_and_the_merge(self):
        d = self.depot
        plain = d.commit({**START, RISKY: ci_text(l2="pr satiri"), "app.py": "x = 3\n"}, self.approved)
        self.assertIs(self.kept(d.clean_merge(plain, d.main)), False)

    def test_2_first_parent_is_main_and_second_parent_is_the_branch(self):
        d = self.depot
        tree = d.git("rev-parse", self.head + "^{tree}")
        self.assertIs(self.kept(d.commit(tree, d.main, self.approved)), False)

    def test_2_six_merges_in_a_row_are_too_many(self):
        head = self.head
        for step in range(5):
            head = self.depot.clean_merge(head, self.more_main("main %d\n" % step))
        self.assertIs(self.kept(head), False)

    def test_3_second_parent_is_not_in_the_history_of_main(self):
        d = self.depot
        side = d.commit({**START, "other.txt": "yan dal\n"}, self.start)
        self.assertIs(self.kept(d.clean_merge(self.approved, side)), False)

    def test_3_main_is_read_from_github_and_not_from_a_local_branch(self):
        d = self.depot
        side = d.commit({**START, "other.txt": "yan dal\n"}, self.start)
        head = d.clean_merge(self.approved, side)
        # A local branch named main points at the side commit. GitHub's main does not hold it.
        d.git("update-ref", "refs/heads/main", side)
        d.git("update-ref", "refs/remotes/origin/main", side)
        self.assertIs(self.kept(head), False)
        self.assertIn("repos/%s/branches/main" % REPO, self.github.calls)

    def test_4_tree_differs_from_the_merge_tree_output(self):
        d = self.depot
        other = d.commit({**START, RISKY: ci_text(l2="pr satiri"), "app.py": "x = 2\n", "other.txt": "uc\n"},
                         self.approved, d.main)
        self.assertIs(self.kept(other), False)

    def test_5_main_changed_a_line_next_to_the_risky_change(self):
        # The merge is clean, but the lines around the change are not the lines SecOps saw.
        d = self.depot
        d.main = d.commit({**START, RISKY: ci_text(l4="main satiri")}, self.start)
        head = d.clean_merge(self.approved, d.main)
        self.assertEqual(d.git("show", head + ":" + RISKY), ci_text(l2="pr satiri", l4="main satiri").strip())
        self.assertIs(self.kept(head), False)

    def test_5_main_already_holds_the_risky_change(self):
        # The risky change is no longer part of the pull request. Its difference is not the same.
        d = self.depot
        d.main = d.commit({**START, RISKY: ci_text(l2="pr satiri")}, self.start)
        self.assertIs(self.kept(d.clean_merge(self.approved, d.main)), False)

    def test_5_main_holds_one_of_two_risky_files(self):
        d = self.depot
        second = ".github/workflows/deploy.yml"
        approved = d.commit({**START, RISKY: ci_text(l2="pr satiri"), second: "yeni\n"}, self.start)
        d.approve(approved)
        d.main = d.commit({**START, second: "yeni\n"}, self.start)
        self.assertIs(self.kept(d.clean_merge(approved, d.main), paths=[RISKY, second]), False)

    def test_6_approval_must_be_one_success_for_this_pull_request_and_target(self):
        d = self.depot
        for name, change in {
            "failure": lambda: d.approve(self.approved, state="failure"),
            "pending": lambda: d.approve(self.approved, state="pending"),
            "other pull request": lambda: d.approve(self.approved, number=8),
            "other target branch": lambda: d.approve(self.approved, base="backend"),
            "two approvals": lambda: (d.approve(self.approved), d.approve(self.approved)),
        }.items():
            with self.subTest(name=name):
                d.statuses.clear()
                change()
                self.assertIs(self.kept(), False)

    def test_6_approval_of_another_target_does_not_count_for_this_target(self):
        self.assertIs(self.kept(base="backend"), False)

    def test_7_label_is_missing_and_nothing_is_read(self):
        self.assertIs(self.kept(labels=["auto-merge"]), False)
        self.assertEqual(self.github.calls, [])


class ManualAndHiddenChanges(Case):
    def test_merge_with_a_conflict_solved_by_hand_drops_the_approval(self):
        # Acceptance 4: main changed the same line. Someone picked a result by hand.
        d = self.depot
        d.main = d.commit({**START, RISKY: ci_text(l2="main satiri")}, self.start)
        solved = d.commit({**START, RISKY: ci_text(l2="pr satiri"), "app.py": "x = 2\n"}, self.approved, d.main)
        self.assertIs(self.kept(solved), False)

    def test_merge_with_a_hidden_extra_change_drops_the_approval(self):
        # Acceptance 5: the merge commit carries a change that neither parent holds.
        # The change is outside the risky paths, so only the tree comparison can see it.
        d = self.depot
        hidden = d.commit({**START, RISKY: ci_text(l2="pr satiri"), "app.py": "import os\nx = 2\n", "other.txt": "iki\n"},
                          self.approved, d.main)
        self.assertIs(self.kept(hidden), False)

    def test_hidden_change_in_an_older_merge_of_the_chain_drops_the_approval(self):
        d = self.depot
        hidden = d.commit({**START, RISKY: ci_text(l2="pr satiri"), "app.py": "import os\nx = 2\n", "other.txt": "iki\n"},
                          self.approved, d.main)
        self.assertIs(self.kept(d.clean_merge(hidden, self.more_main("uc\n"))), False)


class Unreadable(Case):
    """Acceptance 3: anything the script cannot read counts as no approval."""

    def test_git_merge_tree_does_not_run(self):
        real = subprocess.run

        def run(command, *args, **kwargs):
            if "merge-tree" in command:
                return subprocess.CompletedProcess(command, 128, "", "fatal: merge-tree yok")
            return real(command, *args, **kwargs)

        with patch.object(pr_karar.subprocess, "run", side_effect=run):
            self.assertIs(self.kept(), False)

    def test_git_merge_tree_writes_something_that_is_not_a_tree(self):
        real = subprocess.run

        def run(command, *args, **kwargs):
            if "merge-tree" in command:
                return subprocess.CompletedProcess(command, 0, "bilinmeyen\n", "")
            return real(command, *args, **kwargs)

        with patch.object(pr_karar.subprocess, "run", side_effect=run):
            self.assertIs(self.kept(), False)

    def test_git_is_missing(self):
        real = subprocess.run

        def run(command, *args, **kwargs):
            if command[0] == "git":
                raise FileNotFoundError("git")
            return real(command, *args, **kwargs)

        with patch.object(pr_karar.subprocess, "run", side_effect=run):
            self.assertIs(self.kept(), False)

    def test_commits_cannot_be_fetched(self):
        github = self.depot.github()
        with patch.object(pr_karar, "gh", side_effect=github), \
                patch.object(pr_karar, "repository_url", return_value="file://" + self.depot.directory + "-yok"):
            self.assertIs(pr_karar.secops_kept_by_clean_merge(self.pull(), settings()), False)

    def test_github_does_not_answer(self):
        for name in ("branches/main", "compare/", "/status"):
            with self.subTest(name=name):
                self.assertIs(self.kept(broken=(name,)), False)

    def test_github_answers_in_an_unknown_shape(self):
        for name, answer in {
            "branch without commit": {"branches/main": {"name": "main"}},
            "compare without numbers": {"compare/": {"status": "behind"}},
            "compare with a true value": {"compare/": {"status": "behind", "ahead_by": False, "behind_by": 1}},
            "cut status list": {"/status": {"sha": self.approved, "total_count": 2, "statuses": [
                {"context": "secops/approval", "state": "success", "description": "SecOps onayı: PR #7, hedef main"}]}},
        }.items():
            with self.subTest(name=name):
                real = self.depot.github()

                def github(command, target, *args, answer=answer, real=real):
                    for word, value in answer.items():
                        if word in target:
                            return value
                    return real(command, target, *args)

                with patch.object(pr_karar, "gh", side_effect=github), \
                        patch.object(pr_karar, "repository_url", return_value="file://" + self.depot.directory):
                    self.assertIs(pr_karar.secops_kept_by_clean_merge(self.pull(), settings()), False)

    def test_target_branch_name_is_not_safe(self):
        self.assertIs(self.kept(base="--upload-pack=x"), False)
        self.assertEqual(self.github.calls, [])

    def test_commit_id_is_not_a_full_sha(self):
        self.assertIs(self.kept("--upload-pack=x"), False)
        self.assertEqual(self.github.calls, [])


class WholeScript(Case):
    """The whole script, with GitHub answers taken from the test repository."""

    def run_main(self, head):
        pr = self.pull(head)
        raw = {"number": 7, "title": pr["title"], "state": "OPEN", "mergeStateStatus": "CLEAN", "mergeable": "MERGEABLE"}
        github = self.depot.github()

        def answer(command, target, *args):
            return raw if command == "pr" else github(command, target, *args)

        output = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys, "argv", ["pr_karar.py", REPO, "--pr", "7", "--json"]))
            for name, value in {
                "gh_token": "", "load_settings": settings(), "normalize": pr,
                "paperclip_evidence": "accepted", "qa_at_head": True, "base_is_red": False,
                "copy_status": {"state": "current"},
                "repository_url": "file://" + self.depot.directory,
            }.items():
                stack.enter_context(patch.object(pr_karar, name, return_value=value))
            stack.enter_context(patch.object(pr_karar, "gh", side_effect=answer))
            stack.enter_context(contextlib.redirect_stdout(output))
            pr_karar.main()
        return json.loads(output.getvalue())[0]

    def test_clean_merge_after_the_approval_goes_on_to_the_merge(self):
        self.assertEqual(self.run_main(self.head)["rule"], "K-14")

    def test_hidden_change_in_the_merge_is_k09(self):
        d = self.depot
        hidden = d.commit({**START, RISKY: ci_text(l2="pr satiri"), "app.py": "import os\nx = 2\n", "other.txt": "iki\n"},
                          self.approved, d.main)
        result = self.run_main(hidden)
        self.assertEqual(result["rule"], "K-09")
        self.assertEqual(result["owner"], "SecOps")


class RuleText(unittest.TestCase):
    """Acceptance 8: the K-09 text tells the new rule."""

    SENTENCES = (
        "Betik onayı temiz bir hedef dal birleşmesinde korur.",
        "Son commit iki ebeveynli bir birleşme commit'idir.",
        "Zincir en çok 5 adım olur.",
        "İkinci ebeveyn hedef dalın geçmişindedir. Betik bunu GitHub'dan okur.",
        "`git merge-tree --write-tree`",
        "PR'ın riskli yoldaki farkı onaylı commit'teki farkla aynıdır.",
        "Onaylı commit'te tek bir başarılı `secops/approval` durumu vardır.",
        "Elle çakışma çözülen birleşmede onay korunmaz.",
        "K-16 bu istisnayı kullanmaz.",
    )

    def read(self, name):
        with open(os.path.join(os.path.dirname(HERE), name), encoding="utf-8") as fh:
            return fh.read()

    def test_markdown_rule_lists_the_conditions(self):
        section = self.read("kurallar.md").split("### K-09\n", 1)[1].split("### K-10\n", 1)[0]
        for sentence in self.SENTENCES:
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, section)

    def test_json_rule_note_names_the_exception(self):
        rules = json.loads(self.read("kurallar.json"))
        k09 = next(r for r in rules["decision_table"]["rules"] if r["id"] == "K-09")
        self.assertIn("Betik onayı temiz bir hedef dal birleşmesinde korur.", k09["note"])
        self.assertIn("K-16 bu istisnayı kullanmaz.", k09["note"])

    def test_chain_limit_in_the_text_matches_the_script(self):
        self.assertEqual(pr_karar.KEPT_APPROVAL_STEPS, 5)

    def test_version_history_names_the_change(self):
        for name in ("kurallar.md", "kurallar.json"):
            with self.subTest(name=name):
                self.assertIn("(AJA-6666): K-09, temiz hedef dal birleşmesinde SecOps onayını korur.", self.read(name))


if __name__ == "__main__":
    unittest.main()
