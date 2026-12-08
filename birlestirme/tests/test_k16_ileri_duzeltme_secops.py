"""K-16 forward fix with a SecOps approval at the newest commit (AJA-7376).

The decision belongs to Team SAFe RTE (AJA-7363). The first case copies corecore PR #308.
No network is used.
"""
import os
import unittest
from unittest.mock import patch

from test_pr_karar import pr_karar, pull, settings

HEAD, MAIN = "a" * 40, "b" * 40
REPO = "atonota/corecore"
CI_INPUTS = ("dev/security/**", "dev/naming/**")
APPROVED = ["auto-merge", "secops-onay"]


def changed(path, removed=(), added=("yeni satır",), status="modified", **extra):
    lines = ["-" + line for line in removed] + ["+" + line for line in added]
    return {"filename": path, "status": status, "patch": "@@ -1 +1 @@\n" + "\n".join(lines),
            "additions": len(added), "deletions": len(removed), **extra}


# The four files of corecore PR #308 with the same line counts.
PR_308 = (
    changed("deploy/tests/test_handoff_domains.py", ["eski"] * 3, ["yeni"] * 10),
    changed("dev/Dockerfile.tenant", ["eski"] * 2, ["yeni"] * 4),
    changed("dev/security/tenant-endpoints.json", [], ["yeni"] * 27),
    changed("dev/tests/test_tenant_image_contracts.py", ["eski"], ["yeni"] * 5),
)


class ForwardFixWithSecopsApproval(unittest.TestCase):
    def evidence(self, files=PR_308, *, labels=APPROVED, approved=True):
        pr = pull(head=HEAD, labels=list(labels), secops_at_head=approved,
                  paths=[file["filename"] for file in files])
        check = lambda sha, result: {"name": "ci", "head_sha": sha, "status": "completed",  # noqa: E731
                                     "conclusion": result, "app": {"id": 42}}
        endpoints = {
            f"repos/{REPO}/branches/main": {"commit": {"sha": MAIN}, "protection": {
                "required_status_checks": {"enforcement_level": "off"}}},
            f"repos/{REPO}/compare/{MAIN}...{HEAD}": {"behind_by": 0},
            f"repos/{REPO}/rules/branches/main": [{"type": "required_status_checks", "parameters": {
                "strict_required_status_checks_policy": True,
                "required_status_checks": [{"context": "ci"}]}}],
            f"repos/{REPO}/commits/{MAIN}/check-runs?filter=latest&per_page=100": {
                "total_count": 1, "check_runs": [check(MAIN, "failure")]},
            f"repos/{REPO}/commits/{HEAD}/check-runs?filter=latest&per_page=100": {
                "total_count": 1, "check_runs": [check(HEAD, "success")]},
            f"repos/{REPO}/commits/{MAIN}/status?per_page=100": {"sha": MAIN, "total_count": 0, "statuses": []},
            f"repos/{REPO}/commits/{HEAD}/status?per_page=100": {"sha": HEAD, "total_count": 0, "statuses": []},
            f"repos/{REPO}/pulls/7": {"head": {"sha": HEAD}, "base": {"ref": "main", "sha": MAIN},
                                      "changed_files": len(files)},
            f"repos/{REPO}/pulls/7/files?per_page=100": list(files),
        }
        with patch.object(pr_karar, "gh", side_effect=lambda _, path, *args: endpoints[path]):
            pr["forward_fix"] = pr_karar.forward_fix_evidence(pr, CI_INPUTS)
        return pr

    def rule(self, *args, **kwargs):
        return pr_karar.decide(self.evidence(*args, **kwargs), settings(), main_ci_red=True)["rule"]

    def test_pr_308_passes_with_approval_at_the_newest_commit(self):
        pr = self.evidence()
        self.assertIs(pr["forward_fix"].get("verified"), True)
        self.assertEqual(pr_karar.decide(pr, settings(), main_ci_red=True)["rule"], "K-14")

    def test_pr_308_stays_blocked_without_approval(self):
        for labels, approved in ((["auto-merge"], False), (APPROVED, False), (APPROVED, None),
                                 (["auto-merge"], True)):
            with self.subTest(labels=labels, approved=approved):
                self.assertEqual(self.rule(labels=labels, approved=approved), "K-16")

    def test_only_true_counts_as_approval(self):
        self.assertEqual(self.rule(approved="yes"), "K-16")

    def test_protected_input_alone_passes_with_approval(self):
        files = (changed("dev/security/tenant-endpoints.json", ["eski"], ["yeni"]),)
        self.assertEqual(self.rule(files), "K-14")
        self.assertEqual(self.rule(files, approved=False), "K-16")

    def test_changed_test_line_alone_passes_with_approval(self):
        files = (changed("dev/tests/test_x.py", ["assert a == 1"], ["assert a == 2"]),)
        self.assertEqual(self.rule(files), "K-14")
        self.assertEqual(self.rule(files, approved=False), "K-16")

    def test_bans_hold_with_approval(self):
        for name, file in (
            ("CI dosyası", changed(".github/workflows/ci.yml", ["run: pytest"], ["run: true"])),
            ("test ayarı", changed("pytest.ini", [], ["addopts = -k nothing"])),
            ("atlama işareti", changed("dev/tests/test_x.py", ["x"], ["@pytest.mark.skip"])),
            ("test kısalır", changed("dev/tests/test_x.py", ["assert a", "assert b"], ["pass"])),
            ("yalnız silinen satır", changed("dev/tests/test_x.py", ["assert a"], [])),
            ("test dosyası silinir", changed("dev/tests/test_x.py", ["assert a"], [], status="removed")),
            ("korunan girdi silinir", changed("dev/security/a.json", ["{}"], [], status="removed")),
            ("korunan girdinin adı değişir", changed(
                "dev/other/a.json", ["a"], ["b"], status="renamed", previous_filename="dev/security/a.json")),
            ("dosya korunan yola taşınır", changed(
                "dev/security/b.json", ["a"], ["b"], status="renamed", previous_filename="dev/other/b.json")),
        ):
            with self.subTest(name):
                self.assertEqual(self.rule(PR_308 + (file,)), "K-16")

    def test_missing_or_cut_patch_blocks_with_approval(self):
        whole = changed("dev/security/tenant-endpoints.json", [], ["yeni"] * 3)
        for name, file in (("fark yok", {**whole, "patch": None}),
                           ("fark kesik", {**whole, "additions": 4})):
            with self.subTest(name):
                self.assertEqual(self.rule((file,)), "K-16")

    def test_corrected_revert_path_is_unchanged(self):
        # restores_green_main calls weakens_checks without an approval argument.
        file = changed("dev/tests/test_x.py", ["assert a == 1"], ["assert a == 2"])
        self.assertTrue(pr_karar.weakens_checks([file], ()))


class MainReadsApprovalBeforeForwardFix(unittest.TestCase):
    def test_forward_fix_evidence_reads_the_approval_set_by_main(self):
        with open(pr_karar.__file__, encoding="utf-8") as fh:
            source = fh.read()
        body = source.split("def main(argv=None):", 1)[1]
        self.assertLess(body.index('pr["secops_at_head"] = secops_at_head('),
                        body.index('pr["forward_fix"] = forward_fix_evidence('))


class RuleText(unittest.TestCase):
    SENTENCES = (
        "İleri düzeltme korunan CI girdisine dokunabilir.",
        "İleri düzeltme test dosyasındaki satırı değiştirebilir.",
        "Bu iki durumda PR'da `secops-onay` etiketi olmalıdır.",
        "PR'ın son commit'inde `secops/approval` durumu başarılı olmalıdır.",
        "İleri düzeltme CI dosyasını değiştirmez.",
        "İleri düzeltme test dosyasını silmez.",
        "İleri düzeltme test dosyasını kısaltmaz.",
        "İleri düzeltme teste atlama işareti eklemez.",
        "İleri düzeltme korunan CI girdisini silmez ve adını değiştirmez.",
        "Onay yoksa ya da betik onayı okuyamazsa K-16 sürer.",
    )

    def read(self, name):
        with open(os.path.join(os.path.dirname(pr_karar.__file__), name), encoding="utf-8") as fh:
            return fh.read()

    def test_markdown_rule_tells_the_forward_fix_conditions(self):
        section = self.read("kurallar.md").split("### K-16\n", 1)[1].split("### K-17\n", 1)[0]
        for sentence in self.SENTENCES:
            with self.subTest(sentence):
                self.assertIn(sentence, section)

    def test_version_note_names_the_decision_owner(self):
        for name in ("kurallar.md", "kurallar.json"):
            with self.subTest(name):
                note = next(line for line in self.read(name).splitlines() if "1.2.12 (AJA-7376)" in line)
                self.assertIn("Karar Team SAFe RTE'nindir (AJA-7363)", note)


if __name__ == "__main__":
    unittest.main()
