import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from test_devir import DevirTestBase, KLASOR, SIRKET

sys.path.insert(0, KLASOR)
sys.path.insert(0, os.path.join(KLASOR, "..", "birlestirme"))
import devir
import pr_karar

PR = "karacaismail/metaops#71"
YOL = "/api/companies/%s/issues" % SIRKET


class IsAcTest(DevirTestBase):
    def setUp(self):
        super().setUp()
        self.is_kaydi("a", [])
        self.fake.write_responses[YOL] = (201, {"identifier": "AJA-6401"})
        self.fake.get_responses[YOL] = (200, [])
        self.raw = {
            "number": 71, "headRefOid": "a" * 40, "baseRefName": "main", "state": "OPEN",
            "isDraft": False, "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN",
            "labels": [], "statusCheckRollup": [],
        }

    def kayit(self, adim="qa", durum="todo", pr=PR):
        self.fake.get_responses[YOL][1].append({
            "identifier": "AJA-6400", "status": durum,
            "description": f"pr-isi: {pr}\nadim: {adim}",
        })

    def ac(self, *ek, github_hatasi=None):
        cikti, hata = io.StringIO(), io.StringIO()
        ortam = {"PAPERCLIP_API_URL": self.fake.url, "PAPERCLIP_API_KEY": "sahte",
                 "PAPERCLIP_COMPANY_ID": SIRKET}
        with patch.dict(os.environ, ortam), patch.object(
            pr_karar, "gh", return_value=self.raw, side_effect=github_hatasi
        ), redirect_stdout(cikti), redirect_stderr(hata):
            try:
                kod = devir.main(["ac", "--pr", PR, "--adim", "qa", "--kime", "b",
                                 "--baslik", "QA", "--aciklama", self.yorum,
                                 "--ust", "AJA-1234", *ek])
            except SystemExit as sonuc:
                kod = sonuc.code
        return kod, cikti.getvalue(), hata.getvalue()

    def ret(self, kural, ayrinti):
        kod, _, hata = self.ac()
        self.assertEqual(kod, 1)
        self.assertTrue(hata.startswith(kural + ":"), hata)
        self.assertIn(ayrinti, hata)
        self.assertEqual(self.fake.writes(), [])

    def test_ayni_adim(self):
        self.kayit()
        self.ret("T-8", "AJA-6400")

    def test_baska_adim(self):
        self.kayit(adim="gelistirme")
        self.ret("T-1", "AJA-6400")

    def test_kapali_is_neden_ister(self):
        self.kayit(durum="done")
        self.ret("NEDEN", "AJA-6400")

    def test_cakisma(self):
        self.raw["mergeable"] = "CONFLICTING"
        self.ret("T-6", "ProPR sonucunu bekleyin.")

    def test_kirmizi_ci(self):
        self.raw["statusCheckRollup"] = [{"name": "lint", "conclusion": "FAILURE"}]
        self.ret("T-6", "lint")

    def test_inceleme_bekleyen_guncel_pr_acilir(self):
        self.raw["mergeStateStatus"] = "BLOCKED"
        self.raw["statusCheckRollup"] = [{"name": "lint", "conclusion": "SUCCESS"}]
        with patch.object(pr_karar, "behind_base", return_value=False) as behind:
            kod, _, hata = self.ac()
        self.assertEqual(kod, 0, hata)
        behind.assert_called_once_with("karacaismail/metaops", "main", "a" * 40)
        self.assertEqual(len(self.fake.writes()), 1)

    def test_bekleyen_ci(self):
        self.raw["statusCheckRollup"] = [{"name": "lint", "status": "IN_PROGRESS"}]
        self.ret("T-6", "Denetim sürüyor")

    def test_hazir_pr_acilir_ve_yakin_eslesme_sayilmaz(self):
        self.kayit(pr=PR + "0")
        kod, cikti, _ = self.ac("--json")
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(cikti), {"sonuc": "acildi", "is": "AJA-6401"})
        yazma, = self.fake.writes()
        self.assertEqual(yazma["method"], "POST")
        self.assertTrue(yazma["body"]["description"].endswith(
            f"pr-isi: {PR}\nadim: qa\npr-head: {self.raw['headRefOid']}\ndevir-araci: v1"))
        self.assertEqual(yazma["body"]["parentId"], "issue-uuid-1")

    def test_depo_adi_buyuk_harfe_duyarli_degil(self):
        self.kayit(pr="KaracaIsmail/MetaOps#71")
        self.ret("T-8", "AJA-6400")

    def test_eski_tur_ci_kaydi(self):
        self.raw["statusCheckRollup"] = [{"context": "lint", "state": "ERROR"}]
        self.ret("T-6", "lint")

    def test_nedenli_tekrar_isi_acilir(self):
        self.kayit(durum="done")
        self.fake.get_responses[YOL][1][0]["description"] += "\npr-head: " + "b" * 40
        kod, _, _ = self.ac("--neden", "qa-tekrari")
        self.assertEqual(kod, 0)
        yazma, = self.fake.writes()
        self.assertTrue(yazma["body"]["description"].endswith("neden: qa-tekrari"))

    def test_github_hatasi(self):
        kod, _, hata = self.ac(github_hatasi=SystemExit(1))
        self.assertEqual(kod, 2)
        self.assertIn("GitHub", hata)
        self.assertEqual(self.fake.writes(), [])

    def test_gecersiz_neden_apiye_gitmez(self):
        kod, _, _ = self.ac("--neden", "")
        self.assertEqual(kod, 2)
        self.assertEqual(self.fake.requests, [])

    def test_karar_sozlesmesi(self):
        for ad in ("gh", "PR_FIELDS", "load_settings", "decide"):
            self.assertTrue(hasattr(pr_karar, ad), ad)


class ConflictWithoutNetwork(unittest.TestCase):
    def test_conflict_blocks_new_review_work(self):
        raw = {
            "number": 71, "headRefOid": "a" * 40, "baseRefName": "main", "state": "OPEN",
            "isDraft": False, "mergeable": "CONFLICTING", "mergeStateStatus": "DIRTY",
            "labels": [], "statusCheckRollup": [],
        }
        for step in ("qa", "secops", "committer"):
            with self.subTest(step=step), patch.object(
                devir, "Paperclip"
            ) as paperclip, patch.object(
                pr_karar, "gh", return_value=raw
            ), redirect_stderr(io.StringIO()) as error:
                api = paperclip.return_value
                api.oku.return_value = []
                result = devir.main([
                    "ac", "--pr", PR, "--adim", step, "--kime", "b", "--baslik", "İnceleme",
                    "--aciklama", __file__, "--ust", "AJA-1234", "--sirket", SIRKET,
                ])
                self.assertEqual(result, 1)
                self.assertIn("T-6", error.getvalue())
                self.assertIn("ProPR sonucunu bekleyin.", error.getvalue())
                self.assertNotIn("git merge", error.getvalue())
                api.istek.assert_not_called()


class RepeatWithoutNetwork(unittest.TestCase):
    def test_repeat_needs_a_new_head(self):
        head = "a" * 40
        for old_head, expected in ((None, 1), (head, 1), ("b" * 40, 0)):
            with self.subTest(old_head=old_head), patch.object(
                devir, "Paperclip"
            ) as paperclip, patch.object(devir, "pr_hazirlik_karari", return_value={
                "rule": "K-10", "head": head,
            }), redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                api = paperclip.return_value
                description = f"pr-isi: {PR}\nadim: qa\n"
                if old_head:
                    description += f"pr-head: {old_head}\n"
                api.oku.side_effect = [
                    [{"status": "done", "identifier": "AJA-6400", "description": description}],
                    {"id": "parent", "companyId": SIRKET},
                ]
                api.istek.return_value = {"identifier": "AJA-6401"}
                result = devir.main([
                    "ac", "--pr", PR, "--adim", "qa", "--kime", "b", "--baslik", "QA",
                    "--aciklama", __file__, "--ust", "AJA-1234", "--sirket", SIRKET,
                    "--neden", "qa-tekrari",
                ])
                self.assertEqual(result, expected)
                if expected:
                    api.istek.assert_not_called()
                else:
                    self.assertIn(f"pr-head: {head}", api.istek.call_args.args[2]["description"])
