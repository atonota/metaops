"""Tests for the work-order measurement tool. No request reaches Paperclip."""
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch


SPEC = spec_from_file_location(
    "is_sirasi_olc", Path(__file__).resolve().parents[1] / "is_sirasi_olc.py"
)
olc = module_from_spec(SPEC)
SPEC.loader.exec_module(olc)


def issue(number, title, priority="medium", status="todo",
          created="2026-12-01T10:00:00.000Z", agent="ajan-1"):
    return {
        "id": f"id-{number}",
        "identifier": f"AJA-{number}",
        "issueNumber": number,
        "title": title,
        "priority": priority,
        "status": status,
        "createdAt": created,
        "assigneeAgentId": agent,
    }


def board(**statuses):
    return {"items": {
        key.replace("_", "-"): {"status": value, "level": "mvp"}
        for key, value in statuses.items()
    }}


class FakeResponse(io.BytesIO):
    def __init__(self, payload, headers=None):
        super().__init__(json.dumps(payload).encode())
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class PrIsiKuraliTests(unittest.TestCase):
    def test_needs_pr_number_and_a_review_word(self):
        self.assertTrue(olc.pr_isi_mi("QA: corecore PR #12 dene"))
        self.assertTrue(olc.pr_isi_mi("PR 7 İnceleme bulguları"))
        self.assertTrue(olc.pr_isi_mi("Committer: #45 birleştir"))
        self.assertTrue(olc.pr_isi_mi("PR #9 kabul"))
        self.assertFalse(olc.pr_isi_mi("PR #12 için yeni ekran yaz"))
        self.assertFalse(olc.pr_isi_mi("QA denemesi yapılacak"))
        self.assertFalse(olc.pr_isi_mi("G-12 giriş ekranı"))

    def test_rule_text_is_printed_with_the_count(self):
        issues = [issue(1, "QA: PR #1 dene"), issue(2, "kod işi")]
        out = olc.rapor(olc.olcum(issues, board(), board(), {}))
        self.assertIn(olc.PR_ISI_KURALI, out)
        self.assertIn("Açık PR işi (inceleme, QA, birleştirme): 1", out)


class OlcumTests(unittest.TestCase):
    def test_counts_six_numbers_each_with_its_rule(self):
        issues = [
            issue(1, "QA: PR #1 dene", priority="high"),
            issue(2, "PR #2 incele", status="done"),
            issue(3, "corecore.dev sitesini kur",
                  created="2026-12-03T16:00:00.000Z"),
            issue(4, "corecore.app sayfa metni",
                  created="2026-12-01T16:00:00.000Z"),
            issue(5, "BRAND_DOMAIN=corecore.dev ayarı",
                  created="2026-12-03T16:00:00.000Z"),
            issue(6, "idpass.dev yorumlarını İngilizceye çevir",
                  created="2026-12-03T16:00:00.000Z"),
            issue(7, "atonota.com sitesi", agent=None,
                  created="2026-12-03T16:00:00.000Z"),
        ]
        base = board(G_1="in-progress", G_2="not-started", G_3="not-started")
        now = board(G_1="in-progress", G_2="in-progress", G_3="not-started",
                    G_4="in-progress")
        result = olc.olcum(issues, now, base,
                           {"atonota/corecore": 3, "atonota/corecore-web": 2},
                           esik=2)
        self.assertEqual(result["surmekte"], 3)
        self.assertEqual(result["erken"], ["G-2", "G-4"])
        self.assertEqual([i["identifier"] for i in result["pr_isleri"]], ["AJA-1"])
        self.assertEqual(result["pr"], {"atonota/corecore": 3,
                                        "atonota/corecore-web": 2})
        self.assertEqual([i["identifier"] for i in result["site_yeni"]], ["AJA-3"])
        self.assertEqual([i["identifier"] for i in result["site_acik"]],
                         ["AJA-3", "AJA-4"])
        out = olc.rapor(result)
        for text in (
            "Sürmekte olan MVP kalemi: 3",
            "Eşikten önce başlayan yeni MVP kalemi: 2",
            "Açık PR işi (inceleme, QA, birleştirme): 1",
            "Açık PR, corecore: 3",
            "Açık PR, corecore-web: 2",
            "Takımlara verilen site yapım işi: 1",
        ):
            self.assertIn(text, out)
        self.assertEqual(out.count("Kural:"), 6)

    def test_new_items_are_not_counted_once_threshold_is_met(self):
        base = board(G_1="not-started")
        now = board(G_1="in-progress")
        result = olc.olcum([], now, base, {})
        self.assertEqual(result["surmekte"], 1)
        self.assertEqual(result["erken"], [])

    def test_warns_when_pr_work_is_below_code_work(self):
        issues = [
            issue(1, "QA: PR #1 dene", priority="medium"),
            issue(2, "PR #2 incele", priority="high"),
            issue(3, "kod işi", priority="high"),
            issue(4, "acil kod işi", priority="critical"),
        ]
        out = olc.rapor(olc.olcum(issues, board(), board(), {}))
        self.assertIn("DİKKAT", out)
        self.assertIn("AJA-1", out)
        self.assertNotIn("AJA-2 (", out)

    def test_no_warning_when_pr_work_is_not_below_code_work(self):
        issues = [issue(1, "QA: PR #1 dene", priority="high"),
                  issue(3, "kod işi", priority="high")]
        out = olc.rapor(olc.olcum(issues, board(), board(), {}))
        self.assertNotIn("DİKKAT", out)


class DuzeltTests(unittest.TestCase):
    def test_never_touches_critical_and_never_lowers(self):
        issues = [
            issue(1, "QA: PR #1 dene", priority="critical"),
            issue(2, "PR #2 incele", priority="high"),
            issue(3, "PR #3 birleştir", priority="medium"),
            issue(4, "PR #4 kabul", priority="low"),
        ]
        self.assertEqual([i["identifier"] for i in olc.duzeltilecekler(issues)],
                         ["AJA-3", "AJA-4"])
        written = []
        olc.duzelt(issues, lambda row: written.append(row["id"]))
        self.assertEqual(written, ["id-3", "id-4"])

    def test_writes_at_most_twenty_issues(self):
        issues = [issue(n, f"QA: PR #{n} dene", priority="low")
                  for n in range(30, 0, -1)]
        written = []
        olc.duzelt(issues, lambda row: written.append(row["identifier"]))
        self.assertEqual(len(written), 20)
        self.assertEqual(olc.EN_COK_YAZMA, 20)
        self.assertEqual(written, [f"AJA-{n}" for n in range(1, 21)])

    def test_patch_request_only_sets_priority_high(self):
        requests = []

        def fake_open(request, timeout):
            requests.append(request)
            return FakeResponse({})

        with patch.object(olc, "urlopen", fake_open):
            olc.oncelik_yukselt("http://127.0.0.1:3100", "anahtar",
                                {"id": "id-9", "identifier": "AJA-9"})
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].get_method(), "PATCH")
        self.assertTrue(requests[0].full_url.endswith("/api/issues/id-9"))
        self.assertEqual(json.loads(requests[0].data), {"priority": "high"})


class MainTests(unittest.TestCase):
    def run_main(self, argv):
        requests = []
        issues = [issue(1, "QA: PR #1 dene", priority="low"),
                  issue(2, "kod işi", priority="high")]

        def fake_open(request, timeout):
            requests.append(request)
            if request.get_method() == "GET":
                return FakeResponse(issues, {"X-Paperclip-Has-More": "false"})
            return FakeResponse({})

        env = {"PAPERCLIP_API_URL": "http://127.0.0.1:3100",
               "PAPERCLIP_COMPANY_ID": "sirket", "PAPERCLIP_API_KEY": "anahtar"}
        out = io.StringIO()
        with patch.dict(olc.os.environ, env, clear=True), \
                patch.object(olc, "urlopen", fake_open), \
                patch.object(olc, "pano_oku", lambda *a: (board(), "abc", board(), "def")), \
                patch.object(olc, "acik_pr_say", lambda repo: 0), \
                patch("sys.stdout", out):
            olc.main(argv)
        return requests, out.getvalue()

    def test_without_flag_tool_only_reads(self):
        requests, out = self.run_main([])
        self.assertTrue(requests)
        self.assertEqual({r.get_method() for r in requests}, {"GET"})
        self.assertIn("yalnız okudu", out)

    def test_with_flag_tool_writes_priority(self):
        requests, out = self.run_main(["--duzelt"])
        patches = [r for r in requests if r.get_method() == "PATCH"]
        self.assertEqual(len(patches), 1)
        self.assertIn("AJA-1", out)

    def test_rejects_remote_http_address(self):
        env = {"PAPERCLIP_API_URL": "http://ornek.com", "PAPERCLIP_COMPANY_ID": "s"}
        with patch.dict(olc.os.environ, env, clear=True), \
                patch("sys.stderr", io.StringIO()), \
                self.assertRaises(SystemExit):
            olc.main([])


if __name__ == "__main__":
    unittest.main()
