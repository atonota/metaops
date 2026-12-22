"""Tests for the Turkish progress page of the task queue."""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pano"))

import pano  # noqa: E402

TR = timezone(timedelta(hours=3))
SIMDI = datetime(2026, 12, 22, 13, 40, tzinfo=TR)


def durum(**ek):
    d = {
        "toplam": 269,
        "bekleyen": 184,
        "calisan": ["AJA-38", "AJA-2287"],
        "sayilar": {"gereksiz": 66, "pr": 9, "engel": 5},
        "sonuclar": {
            "AJA-1762": {"tur": "pr", "ayrinti": "https://github.com/atonota/corecore/pull/447", "hesap": "04"},
            "AJA-466": {"tur": "pr", "ayrinti": "https://github.com/karacaismail/frappesetup/pull/244", "hesap": "04"},
            "AJA-2200": {"tur": "engel", "ayrinti": "Canlı sunucu denemesi gerekiyor.", "hesap": "02"},
            "AJA-1409": {"tur": "gereksiz", "ayrinti": "Karar zaten kayıtlı.", "hesap": "02"},
        },
        "hesaplar": ["02", "03", "04", "agy-opus", "agy-gemini"],
        "dolu_hesaplar": [],
        "duraklatma_nedeni": None,
        "durdur_istendi": False,
    }
    d.update(ek)
    return d


BASLIKLAR = {"AJA-1762": "Vergi kabul denemesi", "AJA-38": "Panel testi", "AJA-2200": "MVP kalemleri"}

ARAMA = {
    "items": [
        {
            "html_url": "https://github.com/atonota/corecore/pull/447",
            "state": "open",
            "pull_request": {"merged_at": None},
        },
        {
            "html_url": "https://github.com/karacaismail/frappesetup/pull/244",
            "state": "closed",
            "pull_request": {"merged_at": "2026-12-22T12:00:00Z"},
        },
        {
            "html_url": "https://github.com/atonota/corecore/pull/9",
            "state": "closed",
            "pull_request": {"merged_at": None},
        },
    ]
}


class TarihTest(unittest.TestCase):
    def test_turkce_tarih(self):
        self.assertEqual(pano.tarih_yaz(SIMDI), "22 Aralık 2026 Salı, 13:40")


class PrDurumuTest(unittest.TestCase):
    def test_uc_durum(self):
        d = pano.pr_durumlari(ARAMA)
        self.assertEqual(d["https://github.com/atonota/corecore/pull/447"], "acik")
        self.assertEqual(d["https://github.com/karacaismail/frappesetup/pull/244"], "birlesti")
        self.assertEqual(d["https://github.com/atonota/corecore/pull/9"], "kapandi")

    def test_bos_arama(self):
        self.assertEqual(pano.pr_durumlari({}), {})


class SayfaTest(unittest.TestCase):
    def sayfa(self, d=None, prler=None):
        return pano.sayfa(d or durum(), BASLIKLAR, pano.pr_durumlari(ARAMA) if prler is None else prler, SIMDI)

    def test_ilerleme_cumlesi(self):
        h = self.sayfa()
        self.assertIn("269 görevden 80 görev bitti.", h)
        self.assertIn("22 Aralık 2026 Salı, 13:40", h)
        self.assertIn("Kuyruk çalışıyor.", h)

    def test_kalan_gorev_acik_yazilir(self):
        h = self.sayfa()
        # Remaining work is running plus waiting tasks.
        self.assertIn("Kalan görev sayısı 186. Bunlardan 2 görev çalışıyor ve 184 görev sırada bekliyor.", h)

    def test_biten_ve_kalan_kutulari(self):
        h = self.sayfa()
        self.assertIn("<b>80</b>Biten", h)
        self.assertIn("<b>186</b>Kalan", h)
        self.assertLess(h.index("<b>186</b>Kalan"), h.index("Çalışıyor</li>"))

    def test_ci_duzeltme_basligi(self):
        d = durum(calisan=["AJA-1762-ci"])
        h = self.sayfa(d)
        self.assertIn("AJA-1762-ci</span> CI düzeltmesi: Vergi kabul denemesi", h)

    def test_pr_durumlari_gorunur(self):
        h = self.sayfa()
        self.assertIn("Birleşti", h)
        self.assertIn("Açık", h)
        self.assertIn('href="https://github.com/atonota/corecore/pull/447"', h)
        self.assertIn("Vergi kabul denemesi", h)

    def test_engel_nedeni_gorunur(self):
        h = self.sayfa()
        self.assertIn("Canlı sunucu denemesi gerekiyor.", h)
        self.assertIn("MVP kalemleri", h)

    def test_kapsam_disi_sayisi(self):
        d = durum()
        d["sayilar"]["kapsam_disi"] = 7
        h = self.sayfa(d)
        self.assertIn("<b>7</b>Kapsam dışı", h)
        self.assertIn("269 görevden 87 görev bitti.", h)

    def test_calisan_gorevler(self):
        self.assertIn("Panel testi", self.sayfa())

    def test_durma_nedeni(self):
        h = self.sayfa(durum(duraklatma_nedeni="kota"))
        self.assertIn("Kuyruk durdu.", h)
        self.assertIn("kotası doldu", h)

    def test_kacis(self):
        d = durum()
        d["sonuclar"]["AJA-2200"]["ayrinti"] = "<script>alert(1)</script>"
        h = self.sayfa(d)
        self.assertNotIn("<script>alert", h)
        self.assertIn("&lt;script&gt;", h)

    def test_yalniz_github_baglantisi(self):
        d = durum()
        d["sonuclar"]["AJA-1762"]["ayrinti"] = "javascript:alert(1)"
        h = self.sayfa(d)
        self.assertNotIn('href="javascript', h)

    def test_github_okunamazsa_uyari(self):
        h = self.sayfa(prler=None or {})
        self.assertIn("Bilinmiyor", h)

    def test_sayfa_kendini_yeniler_ve_kucuk_yazi_yok(self):
        h = self.sayfa()
        self.assertIn('http-equiv="refresh" content="60"', h)
        self.assertIn("Outfit", h)
        self.assertNotRegex(h, r"font-size:\s*(?:1[0-3]|[0-9])px")

    def test_uzun_neden_satira_sarilir(self):
        # Long links in reasons must wrap, or a 320 px phone scrolls sideways.
        self.assertRegex(pano.CSS, r"\.liste \.soluk \{[^}]*overflow-wrap: anywhere")

    def test_sorgu_hatasi_sayfasi(self):
        h = pano.hata_sayfasi("bağlantı yok", SIMDI)
        self.assertIn("Kuyruğun durumu okunamadı.", h)
        self.assertIn("bağlantı yok", h)


if __name__ == "__main__":
    unittest.main()
