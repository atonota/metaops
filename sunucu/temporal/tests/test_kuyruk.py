"""Tests for the pure helpers of the Agentix task queue."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isci"))

import kuyruk  # noqa: E402

PROJE = "proje-1"


def gorev(kimlik, baslik, oncelik="high", durum="todo", ust=None, proje=PROJE, no=1):
    return {
        "id": "id-" + kimlik,
        "identifier": kimlik,
        "title": baslik,
        "description": "Açıklama " + kimlik,
        "priority": oncelik,
        "status": durum,
        "parentId": ust,
        "projectId": proje,
        "issueNumber": no,
    }


class SonucOkuTest(unittest.TestCase):
    def test_pr_satiri(self):
        s = kuyruk.sonuc_oku("iş bitti\nTQ_SONUC: PR https://github.com/atonota/corecore/pull/7\n")
        self.assertEqual(s, {"tur": "pr", "ayrinti": "https://github.com/atonota/corecore/pull/7"})

    def test_gereksiz_satiri(self):
        s = kuyruk.sonuc_oku("TQ_SONUC: GEREKSIZ PR 80 zaten birleşti")
        self.assertEqual(s, {"tur": "gereksiz", "ayrinti": "PR 80 zaten birleşti"})

    def test_engel_satiri(self):
        s = kuyruk.sonuc_oku("deneme\nPROPR_BLOCKED: Sunucu anahtarı yok.\n")
        self.assertEqual(s, {"tur": "engel", "ayrinti": "Sunucu anahtarı yok."})

    def test_son_sonuc_satiri_gecerli(self):
        s = kuyruk.sonuc_oku("TQ_SONUC: GEREKSIZ eski\nTQ_SONUC: PR https://x/pull/2")
        self.assertEqual(s["tur"], "pr")

    def test_kapsam_disi_satiri(self):
        s = kuyruk.sonuc_oku("TQ_SONUC: KAPSAM_DISI atonota/metaops deposunu istiyor")
        self.assertEqual(s, {"tur": "kapsam_disi", "ayrinti": "atonota/metaops deposunu istiyor"})

    def test_kota_mesaji(self):
        s = kuyruk.sonuc_oku("You've hit your limit · resets 5pm (Europe/Istanbul)")
        self.assertEqual(s["tur"], "kota")

    def test_antigravity_kota_mesaji(self):
        self.assertEqual(kuyruk.sonuc_oku("Error: RESOURCE_EXHAUSTED: quota exceeded")["tur"], "kota")

    def test_giris_suresi_dolmus(self):
        s = kuyruk.sonuc_oku("Failed to authenticate: this login reached its time limit and cannot be renewed.")
        self.assertEqual(s["tur"], "giris")

    def test_sonucsuz_cikti_hata(self):
        s = kuyruk.sonuc_oku("bir şeyler oldu")
        self.assertEqual(s["tur"], "hata")

    def test_bos_cikti_hata(self):
        self.assertEqual(kuyruk.sonuc_oku("")["tur"], "hata")


class SinifTest(unittest.TestCase):
    def test_surec_isi(self):
        for baslik in (
            "Committer: frappesetup PR 129 incelemesi ve birleştirme (AJA-4848)",
            "QA: G-27 press_tr MCP sunucusu PR 111 (AJA-2499)",
            "corecore PR 91 ve 81 kırmızı denetimlerini düzeltin (K-03, AJA-6117)",
            "K-18 kaydı: corecore PR 76 yazar ya da kabul kaydı doğrulanamadı (AJA-6158)",
        ):
            self.assertEqual(kuyruk.sinif(baslik), "surec", baslik)

    def test_ertelenen_is(self):
        for baslik in (
            "Karar sorusu: idp pass kendi hesap ekranını sunacak mı?",
            "Keycloakify P9: hesap sayfası Single-Page ile",
            "AI kredisi sayacı: gizlensin mi?",
        ):
            self.assertEqual(kuyruk.sinif(baslik), "ertelenen", baslik)

    def test_gelistirme_isi(self):
        for baslik in (
            "G-175: corecore.dev geliştirici belgeleri",
            "Bitişik rakamdaki kart numarasını gizle (AJA-84 devamı)",
            "Liste 3: satır yüksekliği, telefon kartı ve dar tablo",
        ):
            self.assertEqual(kuyruk.sinif(baslik), "gelistirme", baslik)


class GorevSecTest(unittest.TestCase):
    def test_yalniz_projenin_acik_gelistirme_yapraklari(self):
        dokum = [
            gorev("AJA-1", "Üst görev", no=1),
            gorev("AJA-2", "Alt geliştirme işi", ust="id-AJA-1", no=2),
            gorev("AJA-3", "Committer: PR 12 incelemesi", no=3),
            gorev("AJA-4", "Başka projenin işi", proje="proje-2", no=4),
            gorev("AJA-5", "Biten iş", durum="done", no=5),
            gorev("AJA-6", "idp pass giriş ekranı", no=6),
        ]
        secilen = kuyruk.gorev_sec(dokum, PROJE)
        self.assertEqual([g["kimlik"] for g in secilen], ["AJA-2"])

    def test_oncelik_sirasi_sonra_numara(self):
        dokum = [
            gorev("AJA-10", "Düşük iş", oncelik="low", no=10),
            gorev("AJA-11", "Kritik iş", oncelik="critical", no=11),
            gorev("AJA-12", "Yüksek iş B", oncelik="high", no=12),
            gorev("AJA-9", "Yüksek iş A", oncelik="high", no=9),
        ]
        secilen = kuyruk.gorev_sec(dokum, PROJE)
        self.assertEqual([g["kimlik"] for g in secilen], ["AJA-11", "AJA-9", "AJA-12", "AJA-10"])

    def test_cikti_alanlari(self):
        g = kuyruk.gorev_sec([gorev("AJA-2", "İş", no=2)], PROJE)[0]
        self.assertEqual(set(g), {"kimlik", "baslik", "aciklama", "oncelik"})

    def test_dosyadan_okur(self):
        with tempfile.TemporaryDirectory() as d:
            yol = os.path.join(d, "dokum.json")
            with open(yol, "w", encoding="utf-8") as f:
                json.dump([gorev("AJA-2", "İş", no=2)], f)
            self.assertEqual(len(kuyruk.gorev_dosyasi_oku(yol, PROJE)), 1)


class IstemTest(unittest.TestCase):
    def test_istem_kurallari_tasir(self):
        metin = kuyruk.istem_yaz({"kimlik": "AJA-2", "baslik": "İş", "aciklama": "Ayrıntı", "oncelik": "high"})
        self.assertIn("AJA-2", metin)
        self.assertIn("Ayrıntı", metin)
        self.assertIn("TQ_SONUC: PR", metin)
        self.assertIn("TQ_SONUC: GEREKSIZ", metin)
        self.assertIn("PROPR_BLOCKED:", metin)
        self.assertIn("gh pr merge", metin)
        self.assertIn("--no-verify", metin)

    def test_istem_yalniz_corecore(self):
        metin = kuyruk.istem_yaz({"kimlik": "AJA-2", "baslik": "İş", "aciklama": "", "oncelik": "high"})
        self.assertIn("Yalnız atonota/corecore deposunda çalış.", metin)
        self.assertIn("TQ_SONUC: KAPSAM_DISI", metin)
        self.assertNotIn("atonota/safeboard", metin)

    def test_istem_ci_bekler_ve_duzeltir(self):
        metin = kuyruk.istem_yaz({"kimlik": "AJA-2", "baslik": "İş", "aciklama": "", "oncelik": "high"})
        self.assertIn("gh pr checks", metin)
        self.assertIn("--watch", metin)
        self.assertIn("en çok 3 tur", metin)
        self.assertIn("onay-kapisi", metin)
        self.assertIn("PROPR_BLOCKED: CI düşüyor.", metin)

    def test_duzeltme_istemi(self):
        g = {"kimlik": "AJA-2-ci", "baslik": "İş", "aciklama": "", "oncelik": "high",
             "duzelt_pr": "https://github.com/atonota/corecore/pull/447"}
        metin = kuyruk.istem_yaz(g)
        self.assertIn("https://github.com/atonota/corecore/pull/447", metin)
        self.assertIn("gh pr checkout", metin)
        self.assertNotIn("Yeni dal aç", metin)
        self.assertIn("gh pr checks", metin)

    def test_duzeltme_gorevleri(self):
        sonuclar = {
            "AJA-1": {"tur": "pr", "ayrinti": "https://github.com/a/b/pull/1"},
            "AJA-2": {"tur": "pr", "ayrinti": "https://github.com/a/b/pull/2"},
            "AJA-3": {"tur": "gereksiz", "ayrinti": "x"},
            "AJA-1-ci": {"tur": "pr", "ayrinti": "https://github.com/a/b/pull/1"},
        }
        basliklar = {"AJA-2": "İkinci iş"}
        gorevler = kuyruk.duzeltme_gorevleri(sonuclar, {"https://github.com/a/b/pull/2"}, basliklar)
        # Only PRs in the allowed repository get a fix task.
        self.assertEqual(kuyruk.duzeltme_gorevleri(sonuclar, {"https://github.com/a/b/pull/2"}, basliklar, depo="x/y"), [])
        self.assertEqual(
            gorevler,
            [{"kimlik": "AJA-2-ci", "baslik": "İkinci iş", "aciklama": "", "oncelik": "high",
              "duzelt_pr": "https://github.com/a/b/pull/2"}],
        )

    def test_duzeltme_gorevi_iki_kez_eklenmez(self):
        sonuclar = {
            "AJA-1": {"tur": "pr", "ayrinti": "https://github.com/a/b/pull/1"},
            "AJA-1-ci": {"tur": "engel", "ayrinti": "x"},
        }
        self.assertEqual(kuyruk.duzeltme_gorevleri(sonuclar, {"https://github.com/a/b/pull/1"}, {}), [])

    def test_dal_adi_kucuk_harf(self):
        metin = kuyruk.istem_yaz({"kimlik": "AJA-2", "baslik": "İş", "aciklama": "", "oncelik": "high"})
        self.assertIn("tq/aja-2-", metin)


class HesapTest(unittest.TestCase):
    def test_01_hesabi_reddedilir(self):
        with self.assertRaises(ValueError):
            kuyruk.hesaplari_dogrula(["02", "01"])

    def test_bilinmeyen_hesap_reddedilir(self):
        with self.assertRaises(ValueError):
            kuyruk.hesaplari_dogrula(["06"])

    def test_antigravity_hesaplari(self):
        self.assertEqual(kuyruk.hesaplari_dogrula(["agy-opus", "agy-gemini"]), ["agy-opus", "agy-gemini"])
        self.assertEqual(kuyruk.agy_modeli("agy-gemini"), "gemini-4-carbon-high")
        self.assertEqual(kuyruk.agy_modeli("agy-opus"), "claude-opus-5-5-high")
        self.assertIsNone(kuyruk.agy_modeli("02"))

    def test_izinli_hesaplar(self):
        self.assertEqual(kuyruk.hesaplari_dogrula(["02", "03", "04", "05"]), ["02", "03", "04", "05"])


if __name__ == "__main__":
    unittest.main()


class EngelTest(unittest.TestCase):
    def test_engel_istemi_onceki_engeli_ve_karar_kuralini_tasir(self):
        g = {"kimlik": "AJA-5", "baslik": "İş", "aciklama": "Ayrıntı", "oncelik": "high", "engel": "PR #78 birleşmedi."}
        istem = kuyruk.istem_yaz(g)
        self.assertIn("Önceki engel: PR #78 birleşmedi.", istem)
        self.assertIn("D-10", istem)
        self.assertIn("gh pr checkout", istem)
        self.assertIn("Sunucuya bağlanma", istem)

    def test_duzeltme_gorevinde_de_engel_eki_var(self):
        g = {"kimlik": "AJA-5-ci", "baslik": "İş", "duzelt_pr": "https://github.com/atonota/corecore/pull/1", "engel": "Kararsız test."}
        istem = kuyruk.istem_yaz(g)
        self.assertIn("gh pr checkout https://github.com/atonota/corecore/pull/1", istem)
        self.assertIn("Önceki engel: Kararsız test.", istem)

    def test_engelsiz_istemde_ek_yok(self):
        self.assertNotIn("Önceki engel", kuyruk.istem_yaz({"kimlik": "AJA-5", "baslik": "İş"}))

    def test_pillow_uyarisi_engel_sayilmaz(self):
        self.assertIn("GHSA-rr9w-vmjp-9cg9", kuyruk.ORTAK_KURALLAR)

    def test_yeniden_denenecek_gorevler(self):
        sonuclar = {
            "AJA-1": {"tur": "engel", "ayrinti": "Bekliyor."},
            "AJA-2": {"tur": "hata", "ayrinti": "Çöktü."},
            "AJA-3": {"tur": "pr", "ayrinti": "https://x/pull/3"},
            "AJA-4": {"tur": "gereksiz", "ayrinti": "Zaten var."},
        }
        self.assertEqual(
            kuyruk.yeniden_denenecekler(sonuclar),
            [{"kimlik": "AJA-1", "engel": "Bekliyor."}, {"kimlik": "AJA-2", "engel": "Çöktü."}],
        )


class YalnizCorecoreTest(unittest.TestCase):
    # Owner, 22 Aralık 2026: tasks develop only corecore; no other development or task.
    def test_istem_yalniz_corecore_gelistirmesine_izin_verir(self):
        for g in ({"kimlik": "AJA-5", "baslik": "İş"}, {"kimlik": "AJA-5", "baslik": "İş", "engel": "Bekliyor."}):
            istem = kuyruk.istem_yaz(g)
            self.assertIn("Yalnız corecore yazılımını geliştir.", istem)
            self.assertIn("süreç, hesap, sunucu", istem)
            self.assertIn("TQ_SONUC: KAPSAM_DISI", istem)


class ListeFarkiTest(unittest.TestCase):
    def test_disaridakiler_cikar_eksik_backend_eklenir(self):
        durum = {"bekleyen_kimlikler": ["AJA-1", "AJA-2", "AJA-5-ci"], "bilinen": ["AJA-1", "AJA-2", "AJA-5", "AJA-5-ci", "AJA-6"]}
        hepsi = [
            {"kimlik": "AJA-7", "baslik": "Sonra", "aciklama": "", "oncelik": "high"},
            {"kimlik": "AJA-8", "baslik": "Önce", "aciklama": "", "oncelik": "low"},
            {"kimlik": "AJA-9", "baslik": "Dışarı", "aciklama": "", "oncelik": "high"},
            {"kimlik": "AJA-1", "baslik": "Var", "aciklama": "", "oncelik": "high"},
        ]
        siniflar = {
            "AJA-1": {"karar": "backend", "mvp": "mvp"},
            "AJA-2": {"karar": "disari", "mvp": "mvp"},
            "AJA-5": {"karar": "disari", "mvp": "mvp"},
            "AJA-7": {"karar": "backend", "mvp": "sonra"},
            "AJA-8": {"karar": "backend", "mvp": "mvp"},
            "AJA-9": {"karar": "disari", "mvp": "mvp"},
        }
        cikar, ekle = kuyruk.liste_farki(durum, hepsi, siniflar)
        self.assertEqual(cikar, ["AJA-2", "AJA-5-ci"])
        self.assertEqual([g["kimlik"] for g in ekle], ["AJA-8", "AJA-7"])

    def test_sinifi_olmayan_bekleyen_cikar(self):
        cikar, ekle = kuyruk.liste_farki({"bekleyen_kimlikler": ["AJA-3"], "bilinen": ["AJA-3"]}, [], {})
        self.assertEqual((cikar, ekle), (["AJA-3"], []))
