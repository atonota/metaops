"""Tests for the Turkish progress page of the task queue."""

import os
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "taskx"))

import taskx  # noqa: E402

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
            "html_url": "https://github.com/atonota/corecore/pull/500",
            "state": "closed",
            "pull_request": {"merged_at": "2026-12-22T12:30:00Z"},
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
        self.assertEqual(taskx.tarih_yaz(SIMDI), "22 Aralık 2026 Salı, 13:40")


class PrDurumuTest(unittest.TestCase):
    def test_uc_durum(self):
        d = taskx.pr_durumlari(ARAMA)
        self.assertEqual(d["https://github.com/atonota/corecore/pull/447"], "acik")
        self.assertEqual(d["https://github.com/karacaismail/frappesetup/pull/244"], "birlesti")
        self.assertEqual(d["https://github.com/atonota/corecore/pull/9"], "kapandi")

    def test_bos_arama(self):
        self.assertEqual(taskx.pr_durumlari({}), {})


def kart(h, ad):
    m = re.search(r'data-kart="%s".*?<b>(\d+)</b>' % ad, h, re.S)
    return int(m.group(1)) if m else None


class SayfaTest(unittest.TestCase):
    def sayfa(self, d=None, prler=None):
        return taskx.sayfa(d or durum(), BASLIKLAR, taskx.pr_durumlari(ARAMA) if prler is None else prler, SIMDI)

    def test_ilerleme_cumlesi(self):
        h = self.sayfa()
        self.assertIn("269 görevden 80 göreve bakıldı.", h)
        self.assertIn("Bunlardan 1 görev teslim edildi.", h)
        self.assertNotIn("görev bitti.", h)
        self.assertIn("22 Aralık 2026 Salı, 13:40", h)
        self.assertIn("Kuyruk çalışıyor.", h)

    def test_kalan_cumlesi_yok(self):
        # The owner asked to remove this sentence; the cards show the same numbers.
        self.assertNotIn("Kalan görev sayısı", self.sayfa())

    def test_genel_durum_kartlari(self):
        h = self.sayfa()
        self.assertEqual(kart(h, "toplam"), 269)
        self.assertEqual(kart(h, "bakildi"), 80)
        self.assertNotIn('data-kart="biten"', h)
        self.assertEqual(kart(h, "kalan"), 186)
        self.assertEqual(kart(h, "calisan"), 2)
        self.assertEqual(kart(h, "sirada"), 184)
        self.assertLess(h.index('data-kart="kalan"'), h.index('data-kart="calisan"'))

    def test_teslim_kartlari(self):
        # The owner asked to show "looked at" and "delivered" apart (22 Aralık 2026).
        # Only a merged PR is a delivery. An open PR still waits for a merge.
        d = durum()
        d["sayilar"]["kapsam_disi"] = 7
        h = self.sayfa(d)
        self.assertIn("Teslim durumu", h)
        self.assertEqual(kart(h, "teslim"), 1)
        self.assertEqual(kart(h, "bekliyor"), 8)
        self.assertEqual(kart(h, "gereksiz"), 66)
        self.assertEqual(kart(h, "kapsam_disi"), 7)
        self.assertIsNone(kart(h, "pr"))
        self.assertIn("269 görevden 87 göreve bakıldı.", h)
        self.assertNotIn("Biten görevlerin sonucu", h)

    def test_kapanan_pr_teslim_sayilmaz(self):
        d = durum()
        d["sonuclar"]["AJA-9"] = {"tur": "pr", "ayrinti": "https://github.com/atonota/corecore/pull/9", "hesap": "02"}
        h = self.sayfa(d)
        self.assertEqual(kart(h, "teslim"), 1)
        self.assertEqual(kart(h, "kapandi"), 1)
        self.assertEqual(kart(h, "bekliyor"), 7)

    def test_teslim_seridi(self):
        h = self.sayfa()
        self.assertIn('class="serit"', h)
        self.assertIn("Teslim edildi: 1 görev", h)
        self.assertIn("Henüz bakılmadı: 189 görev", h)
        # The owner asked to remove the text list under the strip; the cards show the same numbers.
        serit_sonrasi = h[h.index('class="serit"'):]
        self.assertNotIn('class="veri"', serit_sonrasi[: serit_sonrasi.index('class="kartlar"')])

    def test_sonuc_kartlari_bitene_esit(self):
        d = durum()
        d["sayilar"]["yeni_tur"] = 3
        h = self.sayfa(d)
        anahtarlar = ("teslim", "bekliyor", "kapandi", "gereksiz", "kapsam_disi", "engel", "hata", "diger")
        toplam = sum(kart(h, k) or 0 for k in anahtarlar)
        self.assertEqual(toplam, kart(h, "bakildi"))
        self.assertEqual(kart(h, "diger"), 3)

    def test_birlesen_yalniz_kuyrugun_prlari(self):
        self.assertEqual(taskx.birlesen_sayisi(durum()["sonuclar"], taskx.pr_durumlari(ARAMA)), 1)

    def test_yuzde_tek_yerde_ve_sinirli(self):
        self.assertEqual(taskx.yuzde_hesapla(80, 269), 30)
        self.assertEqual(taskx.yuzde_hesapla(300, 269), 100)
        self.assertEqual(taskx.yuzde_hesapla(1, 0), 0)
        h = self.sayfa()
        self.assertIn('aria-label="Yüzde 30 bakıldı"', h)

    def test_grafiklerin_metin_karsiligi(self):
        h = self.sayfa()
        self.assertIn("Claude 02: 2 görev", h)
        self.assertIn("Birleşme bekliyor: 8 görev", h)

    def test_bozuk_kayit_sayfayi_bozmaz(self):
        d = durum(calisan_ayrinti=[{"kimlik": "AJA-38", "hesap": 5, "basladi": 7}])
        d["sonuclar"]["AJA-1762"] = {"tur": "pr", "ayrinti": None, "hesap": 4}
        d["sonuclar"]["AJA-2200"] = {"tur": "engel", "ayrinti": None}
        h = taskx.sayfa(d, ["liste"], taskx.pr_durumlari(ARAMA), SIMDI)
        self.assertIn("TaskX", h)

    def test_satir_sonlu_adres_baglanti_olmaz(self):
        d = durum()
        d["sonuclar"]["AJA-1762"]["ayrinti"] = "https://github.com/atonota/corecore/pull/447\nx"
        self.assertNotIn('href="https://github.com/atonota/corecore/pull/447', self.sayfa(d))

    def test_yenileme_okurken_durur(self):
        h = self.sayfa()
        self.assertIn("details[open]", h)
        self.assertIn('id="yenileme"', h)
        self.assertIn("Otomatik yenilemeyi durdur", h)
        self.assertIn('<noscript><meta http-equiv="refresh" content="60"></noscript>', h)

    def test_ana_ekranda_cekerek_yenileme(self):
        h = self.sayfa()
        self.assertIn('id="cekme"', h)
        self.assertIn("display-mode: standalone", taskx.CEKME_JS)
        self.assertIn("navigator.standalone", taskx.CEKME_JS)
        self.assertIn("location.reload()", taskx.CEKME_JS)
        self.assertIn("'%s'" % taskx.betik_ozeti(taskx.CEKME_JS), taskx.CSP)
        self.assertIn('<meta name="apple-mobile-web-app-title" content="TaskX">', h)
        # The pull indicator follows the motion tokens and honours reduced motion.
        self.assertRegex(taskx.CSS, r"\.cekme \{[^}]*transition: transform var\(--sure-cekme\) var\(--egri\)")
        self.assertRegex(taskx.CSS, r"prefers-reduced-motion: reduce\) \{[^}]*\.cekme \{ transition-duration: 1ms")

    def test_hata_sayfasinda_da_cekerek_yenileme(self):
        self.assertIn('id="cekme"', taskx.hata_sayfasi("x", SIMDI))

    def test_csp_ozetle_ve_dar(self):
        self.assertNotIn("script-src 'self' 'unsafe-inline'", taskx.CSP)
        for betik in (taskx.KLAVYE_JS, taskx.GRAFIK_JS, taskx.YENILEME_JS):
            self.assertIn("'%s'" % taskx.betik_ozeti(betik), taskx.CSP)
        for parca in ("base-uri 'none'", "form-action 'none'", "frame-ancestors 'none'", "font-src 'self'"):
            self.assertIn(parca, taskx.CSP)

    def test_outfit_yazi_tipi_sunulur(self):
        self.assertIn("@font-face", taskx.CSS)
        self.assertIn("/static/outfit-latin-ext.woff2", taskx.CSS)
        self.assertTrue(taskx.statik_dosya("/static/outfit-latin.woff2"))
        self.assertTrue(taskx.statik_dosya("/static/echarts.min.js?v=1"))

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

    def test_engel_nedeni_acilir_bolumde(self):
        h = self.sayfa()
        self.assertIn("<details", h)
        self.assertIn("Canlı sunucu denemesi gerekiyor.", h)
        self.assertIn("MVP kalemleri", h)

    def test_calisan_gorev_hesabi_ve_suresi(self):
        d = durum(calisan_ayrinti=[{"kimlik": "AJA-38", "hesap": "agy-opus", "basladi": "2026-12-22T13:28:00+03:00"}])
        h = self.sayfa(d)
        self.assertIn("Panel testi", h)
        self.assertIn("Antigravity Opus", h)
        self.assertIn("12 dakikadır çalışıyor", h)

    def test_tek_kuyrukta_sureler_yalniz_ilgili_gorevde_gorunur(self):
        sureler = {
            "AJA-38": {"kodlama_sn": 11, "test_bekleme_sn": 0, "asama": "kodlama"},
            "AJA-1762": {"kodlama_sn": 22, "test_bekleme_sn": 15, "asama": "birlesme"},
            "AJA-2200": {"kodlama_sn": 33, "test_bekleme_sn": None, "asama": "engel"},
        }
        h = taskx.sayfa(durum(), BASLIKLAR, {}, SIMDI, sureler=sureler)
        for baslik, sn in (
            ("Panel testi", 11),
            ("Vergi kabul denemesi", 22),
            ("MVP kalemleri", 33),
        ):
            satir = h.rsplit(baslik, 1)[1].split("</dl>", 1)[0]
            self.assertIn(f"<dd>{sn} saniye</dd>", satir)

    def test_calisan_gorevler_ayrintisiz(self):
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
        h = self.sayfa(prler={})
        self.assertIn("Bilinmiyor", h)

    def test_sayfa_kendini_yeniler_ve_kucuk_yazi_yok(self):
        h = self.sayfa()
        self.assertIn('http-equiv="refresh" content="60"', h)
        self.assertIn("Outfit", h)
        self.assertNotRegex(h, r"font-size:\s*(?:1[0-3]|[0-9])px")
        self.assertNotRegex(h, r"font-size:\s*0?\.[0-7]\d*rem")

    def test_grafikler_ve_hareket_tercihi(self):
        h = self.sayfa()
        self.assertIn('<script src="/static/echarts.min.js" defer></script>', h)
        self.assertIn('id="grafik-verisi"', h)
        self.assertIn("prefers-reduced-motion", h)
        for ad in ("grafik-ilerleme", "grafik-dagilim", "grafik-hesap", "grafik-saat"):
            self.assertIn('id="%s"' % ad, h)

    def test_pastel_tokenlar_ve_vurgu_cizgisi_yok(self):
        self.assertIn("--pastel-nane", taskx.CSS)
        self.assertNotRegex(taskx.CSS, r"border-(?:left|right|top|bottom)\s*:\s*[2-9]px")

    def test_uzun_neden_satira_sarilir(self):
        # Long links in reasons must wrap, or a 320 px phone scrolls sideways.
        self.assertRegex(taskx.CSS, r"\.neden \{[^}]*overflow-wrap: anywhere")

    def test_sorgu_hatasi_sayfasi(self):
        h = taskx.hata_sayfasi("bağlantı yok", SIMDI)
        self.assertIn("location.reload()", h)
        self.assertIn("Kuyruğun durumu okunamadı.", h)
        self.assertIn("bağlantı yok", h)


class ListePenceresiTest(unittest.TestCase):
    # The owner asked (22 Aralık 2026): a tap on a card opens its task list in a window.
    # Each task in the list opens like an accordion.
    def sayfa(self):
        d = durum()
        d["sonuclar"]["AJA-1409"]["bitti"] = "2026-12-22T09:00:00Z"
        return taskx.sayfa(d, BASLIKLAR, taskx.pr_durumlari(ARAMA), SIMDI)

    def pencere(self, h, ad):
        bas = h.index('<dialog id="liste-%s"' % ad)
        return h[bas : h.index("</dialog>", bas)]

    def test_kart_dugmedir_ve_pencereyi_gosterir(self):
        h = self.sayfa()
        self.assertRegex(h, r'<button type="button" class="kart pastel-seftali"[^>]*data-kart="engel"[^>]*'
                            r'aria-haspopup="dialog" aria-controls="liste-engel"')
        self.assertIn('<dialog id="liste-engel"', h)

    def test_bos_kart_dugme_degildir(self):
        h = self.sayfa()
        self.assertIn('<li class="kart pastel-gul" data-kart="hata"', h)
        self.assertNotIn('<dialog id="liste-hata"', h)

    def test_pencerede_akordeon_ogeler(self):
        p = self.pencere(self.sayfa(), "engel")
        self.assertIn('aria-labelledby="liste-engel-baslik"', p)
        self.assertIn("Engelde: 5 görev", p)
        self.assertIn("<details", p)
        self.assertIn("AJA-2200", p)
        self.assertIn("MVP kalemleri", p)
        self.assertIn("Canlı sunucu denemesi gerekiyor.", p)
        self.assertIn('aria-label="Kapat"', p)

    def test_pr_penceresinde_baglanti_ve_durum(self):
        h = self.sayfa()
        p = self.pencere(h, "bekliyor")
        self.assertIn('href="https://github.com/atonota/corecore/pull/447"', p)
        self.assertIn("Açık", p)
        self.assertIn("https://github.com/karacaismail/frappesetup/pull/244", self.pencere(h, "teslim"))

    def test_pencere_betigi_ve_guvenlik(self):
        h = self.sayfa()
        self.assertIn(taskx.LISTE_JS, h)
        self.assertIn(taskx.betik_ozeti(taskx.LISTE_JS), taskx.CSP)
        self.assertIn("dialog[open]", taskx.YENILEME_JS)
        self.assertIn("dialog[open]", taskx.CEKME_JS)

    def test_telefonda_alttan_acilir(self):
        css = taskx.CSS
        self.assertIn(".pencere {", css)
        self.assertIn("env(safe-area-inset-bottom)", css)
        self.assertIn("overscroll-behavior: contain", css)
        az = css[css.index("@media (prefers-reduced-motion: reduce)") :]
        self.assertIn(".pencere.kapaniyor", az[: az.index("\n}")])


class GrafikVerisiTest(unittest.TestCase):
    def veri(self, d=None):
        return taskx.grafik_verisi(d or durum(), taskx.pr_durumlari(ARAMA), SIMDI)

    def test_ilerleme(self):
        self.assertEqual(self.veri()["ilerleme"], {"bakilan": 80, "teslim": 1, "toplam": 269, "yuzde": 30})

    def test_dagilim_sifirlari_atar(self):
        dagilim = self.veri()["dagilim"]
        self.assertEqual([x["ad"] for x in dagilim], ["Teslim edildi", "Birleşme bekliyor", "Gerek kalmadı", "Engelde"])
        self.assertEqual([x["deger"] for x in dagilim], [1, 8, 66, 5])

    def test_hesaplar(self):
        self.assertEqual(
            self.veri()["hesaplar"], [{"ad": "Claude 02", "deger": 2}, {"ad": "Claude 04", "deger": 2}]
        )
        self.assertEqual(taskx.hesap_adi("agy-gemini"), "Antigravity Gemini")

    def test_saatlik(self):
        d = durum()
        d["sonuclar"]["AJA-1409"]["bitti"] = "2026-12-22T13:10:00+03:00"
        d["sonuclar"]["AJA-2200"]["bitti"] = "2026-12-22T09:20:00Z"
        saatlik = self.veri(d)["saatlik"]
        self.assertEqual(len(saatlik["saatler"]), 12)
        self.assertEqual(saatlik["saatler"][-1], "13:00")
        self.assertEqual(saatlik["degerler"][-1], 1)
        self.assertEqual(saatlik["degerler"][saatlik["saatler"].index("12:00")], 1)
        self.assertEqual(sum(saatlik["degerler"]), 2)

    def test_gomulu_json_kacisi(self):
        self.assertNotIn("<", taskx.json_gom({"a": "</script><b>"}))


class BurndownTest(unittest.TestCase):
    def durum(self):
        d = durum(toplam=10, sayilar={"pr": 4})
        d["sonuclar"] = {
            "A1": {"tur": "pr", "bitti": "2026-12-22T10:10:00+03:00"},
            "A2": {"tur": "pr", "bitti": "2026-12-22T11:20:00+03:00"},
            "A3": {"tur": "pr", "bitti": "2026-12-22T12:30:00+03:00"},
            "A4": {"tur": "pr", "bitti": "2026-12-22T13:05:00+03:00"},
        }
        return d

    def test_kalan_saat_saat(self):
        b = taskx.burndown_verisi(self.durum(), SIMDI)
        self.assertEqual(b["saatler"][:4], ["10:00", "11:00", "12:00", "13:00"])
        self.assertEqual(b["kalan"][:4], [9, 8, 7, 6])

    def test_tahmin_son_uc_saatin_hizi(self):
        b = taskx.burndown_verisi(self.durum(), SIMDI)
        # Last 3 hours (11:00-13:59): 3 tasks, so 1 task per hour; 6 left means 6 more hours.
        self.assertEqual(b["hiz"], 1.0)
        self.assertEqual(b["saatler"][-1], "19:00")
        self.assertEqual(b["tahmin"][3], 6)
        self.assertEqual(b["tahmin"][-1], 0)
        self.assertIsNone(b["tahmin"][0])
        self.assertIsNone(b["kalan"][-1])
        self.assertEqual(b["bitis"], "22 Aralık 2026 Salı, 19:40")

    def test_hiz_yoksa_tahmin_yok(self):
        d = durum(toplam=5, sayilar={})
        d["sonuclar"] = {}
        b = taskx.burndown_verisi(d, SIMDI)
        self.assertEqual(b["kalan"], [5])
        self.assertIsNone(b["bitis"])

    def test_tahmin_en_cok_iki_gun(self):
        d = self.durum()
        d["toplam"] = 1000
        b = taskx.burndown_verisi(d, SIMDI)
        self.assertLessEqual(len(b["saatler"]), 4 + 48)

    def test_sayfada_burndown(self):
        h = taskx.sayfa(self.durum(), {}, {}, SIMDI)
        self.assertIn('id="grafik-burndown"', h)
        self.assertIn("Burndown", h)
        self.assertNotIn("Burndown, kalan işin", h)
        # Progress ring and burndown share one card.
        kart = re.search(r'<section class="ilerleme".*?</section>', h, re.S).group(0)
        self.assertIn('id="grafik-ilerleme"', kart)
        self.assertIn('id="grafik-burndown"', kart)
        self.assertIn("Bu hızla bütün görevlere yaklaşık 22 Aralık 2026 Salı, 19:40 sularında bakılmış olur.", h)
        self.assertIn("Son 3 saatte saatte ortalama 1 göreve bakıldı.", h)
        self.assertIn("son 3 saatteki hızın sürmesini varsayar", h)


class StatikTest(unittest.TestCase):
    def test_yol(self):
        self.assertTrue(taskx.statik_dosya("/static/echarts.min.js").endswith("echarts.min.js"))
        self.assertIsNone(taskx.statik_dosya("/static/../taskx.py"))
        self.assertIsNone(taskx.statik_dosya("/static/baska.js"))


class IkonTest(unittest.TestCase):
    def test_ikon_yuklenir(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "check-circle.svg"), "w") as f:
                f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256"><path d="M1"/></svg>')
            taskx.ikonlari_yukle(d)
            try:
                i = taskx.ikon("check-circle")
                self.assertIn('aria-hidden="true"', i)
                self.assertIn('class="ikon"', i)
                self.assertEqual(taskx.ikon("yok-boyle"), "")
            finally:
                taskx.ikonlari_yukle(None)


if __name__ == "__main__":
    unittest.main()
