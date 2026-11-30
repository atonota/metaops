#!/usr/bin/env python3
"""Tests for secops_onay.py. A fake gh command replaces the real one. No network is used.

Run: python3 -I -m unittest discover -s birlestirme/tests
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "secops_onay.py")
HEAD = "b" * 40
OLD = "a" * 40
URL = "https://github.com/o/r/pull/5#issuecomment-1"
DESCRIPTION = "SecOps onayı: PR #5, hedef main"

FAKE_GH = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, sys
    args = sys.argv[1:]
    with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps(args) + "\\n")
    with open(os.environ["FAKE_GH_DATA"], encoding="utf-8") as fh:
        data = json.load(fh)
    path = next(a for a in args[1:] if a.startswith("repos/"))
    method = args[args.index("-X") + 1]
    if path in data.get("fail", []) or method + " " + path in data.get("fail", []):
        sys.exit(7)

    def save():
        with open(os.environ["FAKE_GH_DATA"], "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    labels = data.get("labels", [])
    if "/statuses/" in path:
        print(json.dumps({"state": "ok"}))
    elif path.endswith("/labels") and method == "POST":
        new = [a.split("=", 1)[1] for a in args if a.startswith("labels[]=")]
        data["labels"] = labels + [name for name in new if name not in labels]
        save()
        print(json.dumps({"state": "ok"}))
    elif "/labels/" in path and method == "DELETE":
        name = path.rsplit("/", 1)[1]
        if name not in labels:
            sys.stderr.write("gh: Label does not exist (HTTP 404)")
            sys.exit(1)
        data["labels"] = [label for label in labels if label != name]
        save()
        print(json.dumps([{"name": label} for label in data["labels"]]))
    elif "/labels" in path and method == "GET":
        if "labels_answer" in data:
            print(json.dumps(data["labels_answer"]))
        else:
            print(json.dumps([{"name": label} for label in labels]))
    elif "/pulls/" in path:
        print(json.dumps({"head": {"sha": data["head"]}, "base": {"ref": data.get("base", "main")},
                          "state": data.get("state", "open")}))
    elif "/status" in path:
        statuses = data.get("statuses", [])
        print(json.dumps({"sha": data.get("status_sha", data["head"]),
                          "total_count": data.get("total_count", len(statuses)), "statuses": statuses}))
    else:
        sys.exit(9)
''')


class SecopsOnay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.gh = os.path.join(self.tmp.name, "gh")
        with open(self.gh, "w", encoding="utf-8") as fh:
            fh.write(FAKE_GH)
        os.chmod(self.gh, os.stat(self.gh).st_mode | stat.S_IEXEC)
        self.log = os.path.join(self.tmp.name, "log.jsonl")
        self.data = os.path.join(self.tmp.name, "data.json")
        self.set_data(head=HEAD)

    def set_data(self, **data):
        with open(self.data, "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    def run_tool(self, *args):
        env = dict(os.environ, SECOPS_ONAY_GH=self.gh, FAKE_GH_LOG=self.log, FAKE_GH_DATA=self.data)
        return subprocess.run([sys.executable, "-I", SCRIPT, *args], env=env,
                              capture_output=True, text=True, timeout=30)

    def approve(self, *, commit=HEAD, sonuc="onay", kanit=URL):
        return self.run_tool("o/r", "--pr", "5", "--commit", commit, "--sonuc", sonuc, "--kanit", kanit)

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh]

    def status_writes(self):
        return [c for c in self.calls() if any("/statuses/" in a for a in c)]

    def label_writes(self):
        return [c for c in self.calls() if any(a.endswith("/labels") for a in c)]

    def writes(self):
        return [c for c in self.calls() if "POST" in c or "PUT" in c or "PATCH" in c or "DELETE" in c]

    def field(self, call, name):
        for i, arg in enumerate(call):
            if arg in ("-f", "--raw-field") and call[i + 1].startswith(name + "="):
                return call[i + 1].split("=", 1)[1]
        return None

    def test_approval_writes_success_on_the_head_commit(self):
        result = self.approve()
        self.assertEqual(result.returncode, 0, result.stderr)
        writes = self.status_writes()
        self.assertEqual(len(writes), 1)
        call = writes[0]
        self.assertIn("repos/o/r/statuses/" + HEAD, call)
        self.assertIn("POST", call)
        self.assertEqual(self.field(call, "state"), "success")
        self.assertEqual(self.field(call, "context"), "secops/approval")
        self.assertEqual(self.field(call, "target_url"), URL)
        self.assertEqual(self.field(call, "description"), DESCRIPTION)

    def test_description_names_the_target_branch_of_the_pull_request(self):
        self.set_data(head=HEAD, base="backend")
        self.assertEqual(self.approve().returncode, 0)
        self.assertEqual(self.field(self.status_writes()[0], "description"), "SecOps onayı: PR #5, hedef backend")

    def test_approval_puts_the_security_label_on_the_pull_request(self):
        result = self.approve()
        self.assertEqual(result.returncode, 0, result.stderr)
        labels = self.label_writes()
        self.assertEqual(len(labels), 1)
        self.assertIn("repos/o/r/issues/5/labels", labels[0])
        self.assertIn("POST", labels[0])
        self.assertEqual(self.field(labels[0], "labels[]"), "secops-onay")

    def test_commit_that_is_not_the_head_writes_nothing(self):
        result = self.approve(commit=OLD)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PR'a yeni commit geldi", result.stderr)
        self.assertEqual(self.writes(), [])

    def test_short_commit_is_refused(self):
        for short in (HEAD[:7], HEAD[:39], HEAD + "b", "g" * 40, ""):
            result = self.approve(commit=short)
            self.assertNotEqual(result.returncode, 0, short)
            self.assertIn("40", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_missing_evidence_writes_nothing(self):
        result = self.run_tool("o/r", "--pr", "5", "--commit", HEAD, "--sonuc", "onay")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Kanıt bağlantısı", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_empty_or_non_https_evidence_writes_nothing(self):
        for bad in ("", "   ", "http://example.com/x", "dosya.md", "https://"):
            result = self.approve(kanit=bad)
            self.assertNotEqual(result.returncode, 0, bad)
        self.assertEqual(self.calls(), [])

    def test_rejection_writes_failure_and_no_label(self):
        result = self.approve(sonuc="ret")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.field(self.status_writes()[0], "state"), "failure")
        self.assertEqual(self.label_writes(), [])

    def labels_on_pr(self):
        with open(self.data, encoding="utf-8") as fh:
            return json.load(fh).get("labels", [])

    def label_removals(self):
        return [c for c in self.calls() if "DELETE" in c]

    def test_rejection_removes_the_security_label(self):
        # AJA-3989: after a rejection the old label must not stay on the pull request.
        self.set_data(head=HEAD, labels=["auto-merge", "secops-onay"])
        result = self.approve(sonuc="ret")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.field(self.status_writes()[0], "state"), "failure")
        removals = self.label_removals()
        self.assertEqual(len(removals), 1)
        self.assertIn("repos/o/r/issues/5/labels/secops-onay", removals[0])
        self.assertEqual(self.labels_on_pr(), ["auto-merge"])
        self.assertIn("kaldırıldı", result.stdout)

    def test_rejection_json_reports_the_removed_label(self):
        self.set_data(head=HEAD, labels=["secops-onay"])
        result = self.run_tool("o/r", "--pr", "5", "--commit", HEAD, "--sonuc", "ret", "--kanit", URL, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        answer = json.loads(result.stdout)
        self.assertEqual(answer["state"], "failure")
        self.assertIsNone(answer["label"])
        self.assertEqual(answer["label_removed"], "secops-onay")
        self.assertEqual(self.labels_on_pr(), [])

    def test_rejection_without_the_label_removes_nothing(self):
        self.set_data(head=HEAD, labels=["auto-merge"])
        result = self.run_tool("o/r", "--pr", "5", "--commit", HEAD, "--sonuc", "ret", "--kanit", URL, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.label_removals(), [])
        self.assertIsNone(json.loads(result.stdout)["label_removed"])
        self.assertEqual(self.labels_on_pr(), ["auto-merge"])

    def test_rejection_reads_the_labels_of_this_pull_request(self):
        self.set_data(head=HEAD, labels=["secops-onay"])
        self.approve(sonuc="ret")
        reads = [c for c in self.calls() if any(a.startswith("repos/o/r/issues/5/labels?") for a in c)]
        self.assertEqual(len(reads), 1)
        self.assertIn("GET", reads[0])

    def test_failed_label_removal_is_reported(self):
        self.set_data(head=HEAD, labels=["secops-onay"], fail=["DELETE repos/o/r/issues/5/labels/secops-onay"])
        result = self.approve(sonuc="ret")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("HATA", result.stderr)
        self.assertIn("secops-onay", result.stderr)
        # The failure status is the stronger sign. It is written before the label is touched.
        self.assertEqual(self.field(self.status_writes()[0], "state"), "failure")

    def test_unreadable_labels_are_reported_after_a_rejection(self):
        for name, data in {
            "failed read": {"fail": ["GET repos/o/r/issues/5/labels?per_page=100"]},
            "not a list": {"labels_answer": {"name": "secops-onay"}},
            "not objects": {"labels_answer": ["secops-onay"]},
        }.items():
            with self.subTest(name=name):
                self.set_data(head=HEAD, labels=["secops-onay"], **data)
                result = self.approve(sonuc="ret")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("HATA", result.stderr)

    def test_refused_rejection_keeps_the_label(self):
        self.set_data(head=HEAD, labels=["secops-onay"])
        self.assertNotEqual(self.approve(commit=OLD, sonuc="ret").returncode, 0)
        self.assertNotEqual(self.approve(sonuc="ret", kanit="").returncode, 0)
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.labels_on_pr(), ["secops-onay"])

    def test_approval_never_removes_a_label(self):
        self.set_data(head=HEAD, labels=["auto-merge"])
        self.assertEqual(self.approve().returncode, 0)
        self.assertEqual(self.label_removals(), [])
        self.assertEqual(self.labels_on_pr(), ["auto-merge", "secops-onay"])

    def test_approval_after_a_rejection_puts_the_label_back(self):
        self.set_data(head=HEAD, labels=["secops-onay"])
        self.assertEqual(self.approve(sonuc="ret").returncode, 0)
        self.assertEqual(self.labels_on_pr(), [])
        self.assertEqual(self.approve().returncode, 0)
        self.assertEqual(self.labels_on_pr(), ["secops-onay"])

    def test_bad_result_or_repo_is_refused(self):
        self.assertNotEqual(self.approve(sonuc="belki").returncode, 0)
        result = self.run_tool("o/r/x", "--pr", "5", "--commit", HEAD, "--sonuc", "onay", "--kanit", URL)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls(), [])

    def test_closed_pull_request_writes_nothing(self):
        self.set_data(head=HEAD, state="closed")
        self.assertNotEqual(self.approve().returncode, 0)
        self.assertEqual(self.writes(), [])

    def test_unsafe_or_too_long_target_branch_writes_nothing(self):
        for base in ("main, hedef backend", "a b", "x" * 130, ""):
            self.set_data(head=HEAD, base=base)
            self.assertNotEqual(self.approve().returncode, 0, base)
        self.assertEqual(self.writes(), [])

    def test_failed_label_write_is_reported(self):
        self.set_data(head=HEAD, fail=["repos/o/r/issues/5/labels"])
        result = self.approve()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("HATA", result.stderr)

    def test_check_reads_the_status_and_writes_nothing(self):
        self.set_data(head=HEAD, statuses=[
            {"context": "secops/approval", "state": "success", "target_url": URL, "description": DESCRIPTION},
            {"context": "other", "state": "failure"}])
        result = self.run_tool("o/r", "--pr", "5", "--denetle")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(HEAD, result.stdout)
        self.assertIn("secops/approval: success", result.stdout)
        self.assertIn(URL, result.stdout)
        self.assertEqual(self.writes(), [])
        self.assertTrue(any("repos/o/r/commits/%s/status?per_page=100" % HEAD in c for c in self.calls()))

    def test_check_json_output(self):
        self.set_data(head=HEAD, statuses=[
            {"context": "secops/approval", "state": "success", "target_url": URL, "description": DESCRIPTION}])
        result = self.run_tool("o/r", "--pr", "5", "--denetle", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual((out["commit"], out["state"], out["target_url"], out["valid"]), (HEAD, "success", URL, True))

    def test_check_exits_non_zero_when_the_approval_does_not_count(self):
        good = {"context": "secops/approval", "state": "success", "target_url": URL, "description": DESCRIPTION}
        for name, data in {
            "missing": {"statuses": [{"context": "qa/acceptance", "state": "success"}]},
            "failure": {"statuses": [{**good, "state": "failure"}]},
            "other pull request": {"statuses": [{**good, "description": "SecOps onayı: PR #6, hedef main"}]},
            "other target": {"statuses": [good], "base": "backend"},
            "other commit": {"statuses": [good], "status_sha": OLD},
            "incomplete list": {"statuses": [good], "total_count": 2},
        }.items():
            with self.subTest(name=name):
                self.set_data(head=HEAD, **data)
                result = self.run_tool("o/r", "--pr", "5", "--denetle")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(self.writes(), [])


class SharedContract(unittest.TestCase):
    """The decision script and the SecOps tool must name the approval the same way."""

    def setUp(self):
        sys.path.insert(0, ROOT)
        self.addCleanup(sys.path.remove, ROOT)
        import pr_karar
        import secops_onay
        self.pr_karar, self.secops_onay = pr_karar, secops_onay

    def test_status_name_is_the_same_in_both_files(self):
        self.assertEqual(self.secops_onay.CONTEXT, "secops/approval")
        self.assertEqual(self.pr_karar.SECOPS_CONTEXT, self.secops_onay.CONTEXT)

    def test_description_is_the_same_in_both_files(self):
        self.assertEqual(self.secops_onay.description(5, "main"), DESCRIPTION)
        self.assertEqual(self.pr_karar.secops_description(5, "main"), self.secops_onay.description(5, "main"))

    def test_label_is_the_security_label_of_the_rules(self):
        with open(os.path.join(ROOT, "kurallar.json"), encoding="utf-8") as fh:
            self.assertEqual(self.secops_onay.LABEL, json.load(fh)["settings"]["security_label"])

    def test_rule_files_bind_the_approval_to_the_head_commit(self):
        texts = {}
        for name in ("kurallar.md", "kurallar.json"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
                texts[name] = fh.read()
        for name, text in texts.items():
            with self.subTest(name=name):
                self.assertIn("PR'ın son commit'inde `secops/approval` durumu başarılı olmalıdır.", text)
                self.assertIn("Betik durumu okuyamazsa da düzeltmeli geri alma geçmez.", text)
                self.assertIn("SecOps onayı incelediği commit'e `secops/approval` durumu olarak yazar.", text)
                self.assertNotIn("Etiket PR'ın son commit'inden sonra konmuş olmalıdır.", text)
                self.assertIn("1.1.8 (AJA-3940)", text)
        self.assertEqual(json.loads(texts["kurallar.json"])["meta"]["version"], "1.1.8")
        self.assertIn("Belgenin sürümü 1.1.8.", texts["kurallar.md"])

    def test_decision_script_accepts_what_the_tool_writes(self):
        pr = {"repo": "o/r", "number": 5, "head": HEAD, "base": "main", "labels": ["secops-onay"]}
        answer = {"sha": HEAD, "total_count": 1, "statuses": [{
            "context": self.secops_onay.CONTEXT, "state": self.secops_onay.STATES["onay"],
            "description": self.secops_onay.description(5, "main")}]}
        with unittest.mock.patch.object(self.pr_karar, "gh", return_value=answer):
            self.assertTrue(self.pr_karar.secops_at_head(pr, "secops-onay"))
            answer["statuses"][0]["state"] = self.secops_onay.STATES["ret"]
            self.assertFalse(self.pr_karar.secops_at_head(pr, "secops-onay"))


if __name__ == "__main__":
    unittest.main()
