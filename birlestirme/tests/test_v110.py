"""Acceptance checks for the decision rules introduced in 1.1.0."""
import json
from pathlib import Path
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from test_pr_karar import pr_karar, pull, settings


HEAD, MAIN = "a" * 40, "b" * 40
REPO = "metafrappe/backend"


def comment(agent, action, sha=HEAD):
    return {
        "authorType": "agent", "authorAgentId": agent,
        "issueId": "issue", "companyId": "company",
        "body": f"{action} {REPO}#7 {sha}",
    }


class CommitterAcceptance(unittest.TestCase):
    def evidence(self, votes, status=200):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(votes).encode())

            def log_message(self, *_):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                return pr_karar.committer_acceptance(
                    f"http://127.0.0.1:{server.server_port}", "fixture", "company", "issue",
                    REPO, 7, HEAD, {"team-a": ["a1", "a2"], "team-b": ["b1"]},
                )
            finally:
                server.shutdown()
                thread.join()

    def decide(self, votes, status=200, **overrides):
        evidence = self.evidence(votes, status)
        return pr_karar.decide(
            pull(head=HEAD, committer_acceptance=evidence, **overrides), settings()
        )

    def test_ac01_other_team_approves_current_head(self):
        result = self.decide([comment("a1", "PR-YAZAR"), comment("b1", "PR-KABUL")])
        self.assertEqual(result["rule"], "K-15")
        self.assertEqual(
            self.decide([comment("a1", "PR-YAZAR"), comment("b1", "PR-KABUL")],
                        qa_at_head=False)["owner"], "QA",
        )

    def test_ac02_stale_acceptance(self):
        result = self.decide([comment("a1", "PR-YAZAR"), comment("b1", "PR-KABUL", MAIN)])
        self.assertEqual(result["rule"], "K-11")

    def test_ac03_self_or_same_team_acceptance(self):
        for agent in ("a1", "a2"):
            with self.subTest(agent=agent):
                result = self.decide([comment("a1", "PR-YAZAR"), comment(agent, "PR-KABUL")])
                self.assertEqual(result["rule"], "K-10")

    def test_ac04_paperclip_unavailable_or_missing_record(self):
        for status, votes in ((200, []), (200, [comment("a1", "PR-YAZAR")]), (503, [])):
            with self.subTest(status=status, votes=votes):
                result = self.decide(votes, status)
                self.assertEqual(result["owner"], "Team SAFe RTE")

    def test_ac05_security_label_still_required(self):
        result = self.decide(
            [comment("a1", "PR-YAZAR"), comment("b1", "PR-KABUL")],
            paths=[".github/workflows/ci.yml"],
        )
        self.assertEqual(result["rule"], "K-09")


class ForwardFix(unittest.TestCase):
    def decide(self, *, distance=0, required=("ci",), observed="success",
               observed_sha=HEAD, deleted=None, changed=None, incomplete=False, ci_inputs=("scripts/ci/**",), **overrides):
        pr = pull(head=HEAD, **overrides)
        endpoints = {
            f"repos/{REPO}/branches/main": {"commit": {"sha": MAIN}, "protection": {
                "required_status_checks": {"enforcement_level": "off"},
            }},
            f"repos/{REPO}/compare/{MAIN}...{HEAD}": {"behind_by": distance},
            f"repos/{REPO}/rules/branches/main": [
                {"type": "required_status_checks", "parameters": {
                    "strict_required_status_checks_policy": True,
                    "required_status_checks": [{"context": name} for name in required],
                }},
            ] if required else [],
            f"repos/{REPO}/commits/{MAIN}/check-runs?filter=latest&per_page=100": {
                "total_count": 1, "check_runs": [self.check(MAIN, "failure")],
            },
            f"repos/{REPO}/commits/{HEAD}/check-runs?filter=latest&per_page=100": {
                "total_count": int(observed is not None),
                "check_runs": [self.check(observed_sha, observed)] if observed is not None else [],
            },
            f"repos/{REPO}/commits/{MAIN}/status?per_page=100": {
                "sha": MAIN, "total_count": 0, "statuses": [],
            },
            f"repos/{REPO}/commits/{HEAD}/status?per_page=100": {
                "sha": HEAD, "total_count": 0, "statuses": [],
            },
            f"repos/{REPO}/pulls/7": {"head": {"sha": HEAD}, "base": {"ref": "main", "sha": MAIN},
                                      "changed_files": 1},
            f"repos/{REPO}/pulls/7/files?per_page=100": [
                changed or {"filename": deleted or "app.py", "status": "removed" if deleted else "modified",
                            "patch": None if deleted else "@@ -1 +1 @@\n-broken\n+fixed",
                            "additions": 1, "deletions": 1},
            ],
        }
        if incomplete:
            del endpoints[f"repos/{REPO}/compare/{MAIN}...{HEAD}"]["behind_by"]
        with patch.object(pr_karar, "gh", side_effect=lambda _, path, *args: endpoints[path]):
            pr["forward_fix"] = pr_karar.forward_fix_evidence(pr, ci_inputs)
        return pr_karar.decide(pr, settings(), main_ci_red=True)

    @staticmethod
    def check(sha, conclusion):
        return {"name": "ci", "head_sha": sha, "status": "completed",
                "conclusion": conclusion, "app": {"id": 42}}

    def test_ac06_exact_head_passes_and_other_gates_still_apply(self):
        self.assertEqual(self.decide()["rule"], "K-14")
        self.assertEqual(self.decide(labels=[])["rule"], "K-10")

    def test_ac07_head_does_not_contain_current_main(self):
        self.assertEqual(self.decide(distance=1, merge_state="BEHIND")["rule"], "K-16")

    def test_ac08_missing_check(self):
        self.assertEqual(self.decide(observed=None)["rule"], "K-16")

    def test_ac08_skipped_check(self):
        self.assertEqual(self.decide(observed="skipped")["rule"], "K-16")

    def test_ac08_result_at_old_commit(self):
        self.assertEqual(self.decide(observed_sha=MAIN)["rule"], "K-16")

    def test_ac09_no_required_check(self):
        self.assertEqual(self.decide(required=())["rule"], "K-16")

    def test_ac10_ci_file_deletion_requires_secops(self):
        self.assertEqual(self.decide(deleted=".github/workflows/ci.yml")["rule"], "K-09")

    def test_ac10_test_file_deletion_requires_secops(self):
        self.assertEqual(self.decide(deleted="tests/test_app.py")["rule"], "K-09")

    def test_ac11_weakens_check_even_with_secops(self):
        for path, lines in (
            ("tests/test_app.py", "-test_enabled()\n+test_skip()"),
            ("tests/test_app.py", "+@pytest.mark.skip"),
            (".github/workflows/ci.yml", "-run: pytest\n+run: true"),
            ("package.json", '-"test": "pytest"\n+"test": "true"'),
            ("scripts/ci/check", "-pytest\n+true"),
        ):
            with self.subTest(path=path, lines=lines):
                file = {"filename": path, "status": "modified",
                        "patch": "@@ -1 +1 @@\n" + lines, "additions": 1,
                        "deletions": int(lines.startswith("-"))}
                self.assertEqual(self.decide(changed=file, labels=["auto-merge", "secops-onay"])["rule"], "K-16")

    def config_change(self, path, line):
        file = {"filename": path, "status": "modified",
                "patch": "@@ -1,0 +1 @@\n+" + line, "additions": 1, "deletions": 0}
        return self.decide(changed=file, labels=["auto-merge", "secops-onay"])["rule"]

    def test_ac15_root_conftest_change_is_not_forward_fix(self):
        # AJA-3493: a root conftest.py can deselect every test without a skip marker.
        self.assertEqual(self.config_change("conftest.py", "collect_ignore_glob = ['*']"), "K-16")

    def test_ac15_test_config_change_is_not_forward_fix(self):
        # AJA-3493: an added line without a bypass word must still hold the PR at K-16.
        for path, line in (
            ("pkg/conftest.py", "collect_ignore_glob = ['*']"),
            ("pytest.ini", "addopts = -k nothing"),
            ("pyproject.toml", "addopts = '-k nothing'"),
            ("setup.cfg", "addopts = -k nothing"),
            ("tox.ini", "commands = true"),
            ("package.json", '"pretest": "exit 0",'),
            ("Makefile", "test: ; true"),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.config_change(path, line), "K-16")

    def test_ac12_incomplete_response(self):
        self.assertEqual(self.decide(incomplete=True)["rule"], "K-16")
        self.assertEqual(self.decide(ci_inputs=())["rule"], "K-16")

    def test_ac13_restore_remains_allowed(self):
        result = self.decide(distance=1, restores_green_main=True)
        self.assertEqual(result["rule"], "K-15")

    def test_ac14_rule_change_requires_secops(self):
        pr = pull(repo="karacaismail/metaops", paths=["birlestirme/pr_karar.py"])
        self.assertEqual(pr_karar.decide(pr, settings())["rule"], "K-09")

    def test_rule_ids_are_unique(self):
        rule_file = Path(pr_karar.HERE) / "kurallar.json"
        rules = json.loads(rule_file.read_text())["decision_table"]["rules"]
        identifiers = [rule["id"] for rule in rules]
        self.assertEqual(len(identifiers), len(set(identifiers)))

    def test_main_with_pending_or_absent_checks_remains_unverified(self):
        success = self.check(MAIN, "success")
        pending = {**self.check(MAIN, None), "status": "in_progress"}
        failure = self.check(MAIN, "failure")
        for checks, expected in (([], None), ([pending], None),
                                 ([success, pending], None), ([success, failure], True),
                                 ([success], False)):
            with self.subTest(checks=checks):
                with patch.object(pr_karar, "gh", return_value={"commit": {"sha": MAIN}}), \
                     patch.object(pr_karar, "commit_checks", return_value=checks):
                    self.assertIs(pr_karar.main_is_red(REPO), expected)
