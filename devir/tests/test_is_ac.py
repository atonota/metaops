import io
import json
import os
import sys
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
            "number": 71, "headRefOid": "abc", "baseRefName": "main", "state": "OPEN",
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
        self.ret("T-6", "git merge origin/main")

    def test_kirmizi_ci(self):
        self.raw["statusCheckRollup"] = [{"name": "lint", "conclusion": "FAILURE"}]
        self.ret("T-6", "lint")

    def test_inceleme_bekleyen_guncel_pr_acilir(self):
        self.raw["mergeStateStatus"] = "BLOCKED"
        self.raw["statusCheckRollup"] = [{"name": "lint", "conclusion": "SUCCESS"}]
        with patch.object(pr_karar, "behind_base", return_value=False) as behind:
            kod, _, hata = self.ac()
        self.assertEqual(kod, 0, hata)
        behind.assert_called_once_with("karacaismail/metaops", "main", "abc")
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
            f"pr-isi: {PR}\nadim: qa\ndevir-araci: v1"))
        self.assertEqual(yazma["body"]["parentId"], "issue-uuid-1")

    def test_depo_adi_buyuk_harfe_duyarli_degil(self):
        self.kayit(pr="KaracaIsmail/MetaOps#71")
        self.ret("T-8", "AJA-6400")

    def test_eski_tur_ci_kaydi(self):
        self.raw["statusCheckRollup"] = [{"context": "lint", "state": "ERROR"}]
        self.ret("T-6", "lint")

    def test_nedenli_tekrar_isi_acilir(self):
        self.kayit(durum="done")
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


class DevirHazirlikTest(DevirTestBase):
    def setUp(self):
        super().setUp()
        self.is_kaydi("a", [])
        self.fake.get_responses["/api/issues/AJA-1234"][1]["description"] = (
            f"pr-isi: {PR}\nadim: gelistirme"
        )
        self.raw = {
            "number": 71, "headRefOid": "abc", "baseRefName": "main", "state": "OPEN",
            "isDraft": False, "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN",
            "labels": [], "statusCheckRollup": [{"name": "lint", "conclusion": "SUCCESS"}],
        }

    def devir(self, alici="b", *, geride=False):
        hata = io.StringIO()
        ortam = {"PAPERCLIP_API_URL": self.fake.url, "PAPERCLIP_API_KEY": "sahte"}
        with patch.dict(os.environ, ortam), patch.object(
            pr_karar, "gh", return_value=self.raw
        ) as github, patch.object(
            pr_karar, "behind_base", return_value=geride
        ), redirect_stdout(io.StringIO()), redirect_stderr(hata):
            kod = devir.main(["AJA-1234", "--kime", alici, "--yorum", self.yorum])
        return kod, hata.getvalue(), github

    def ret(self, ayrinti, alici="b", *, geride=False):
        kod, hata, _ = self.devir(alici, geride=geride)
        self.assertEqual(kod, 1, hata)
        self.assertIn("T-6", hata)
        self.assertIn(ayrinti, hata)
        self.assertEqual(self.fake.writes(), [])

    def test_kirmizi_ci_qa_ve_incelemeye_devredilmez(self):
        self.raw["statusCheckRollup"][0]["conclusion"] = "FAILURE"
        self.ret("lint")
        self.ret("lint", "c")

    def test_cakisma_qa_devri_reddedilir(self):
        self.raw["mergeable"] = "CONFLICTING"
        self.ret("git merge origin/main")

    def test_blocked_ve_denetim_yoksa_nedeni_yazar(self):
        self.raw["mergeStateStatus"] = "BLOCKED"
        self.raw["statusCheckRollup"] = []
        self.ret("denetim yok")

    def test_blocked_ve_geride_dal_qa_ekibine_devredilmez(self):
        self.raw["mergeStateStatus"] = "BLOCKED"
        self.ret("Dal güncel değil.", geride=True)

    def test_blocked_ve_geride_dal_committer_ekibine_devredilir(self):
        self.raw["mergeStateStatus"] = "BLOCKED"
        kod, hata, github = self.devir("c", geride=True)
        self.assertEqual(kod, 0, hata)
        github.assert_called_once()
        yazma, = self.fake.writes()
        self.assertEqual(yazma["method"], "PATCH")
        self.assertEqual(yazma["body"]["assigneeAgentId"], "c")

    def test_clean_ve_denetim_yoksa_qa_devri_reddedilir(self):
        self.raw["statusCheckRollup"] = []
        self.ret("denetim yok")

    def test_girintili_pr_satiri_denetlenir(self):
        self.fake.get_responses["/api/issues/AJA-1234"][1]["description"] = (
            f"  pr-isi: {PR}\nadim: gelistirme"
        )
        self.raw["statusCheckRollup"][0]["conclusion"] = "FAILURE"
        self.ret("lint")

    def test_yesil_ve_guncel_pr_qa_ekibine_devredilir(self):
        self.raw["mergeStateStatus"] = "BLOCKED"
        kod, hata, github = self.devir()
        self.assertEqual(kod, 0, hata)
        github.assert_called_once()
        yazma, = self.fake.writes()
        self.assertEqual(yazma["method"], "PATCH")
        self.assertEqual(yazma["body"]["assigneeAgentId"], "b")

    def test_po_devrinde_github_okunmaz(self):
        kod, hata, github = self.devir("d")
        self.assertEqual(kod, 0, hata)
        github.assert_not_called()
