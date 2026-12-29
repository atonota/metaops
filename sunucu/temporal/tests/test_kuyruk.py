"""Tests for the pure helpers of the Agentix task queue."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isci"))

import kuyruk  # noqa: E402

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
        # 27 Dec 2026: this text was read as "hata". One full account failed four tasks in a
        # row and paused the corecore-web queue.
        s = kuyruk.sonuc_oku("You've hit your monthly spend limit · your weekly limit resets Dec 30 at 10am")
        self.assertEqual(s["tur"], "kota")

    def test_unpaid_subscription_is_an_account_problem(self):
        text = "Claude Code can't use your Claude subscription, usually because a payment is past due · Pay or renew at"
        self.assertEqual(kuyruk.sonuc_oku(text)["tur"], "giris")

    def test_giris_suresi_dolmus(self):
        s = kuyruk.sonuc_oku("Failed to authenticate: this login reached its time limit and cannot be renewed.")
        self.assertEqual(s["tur"], "giris")

    def test_sonucsuz_cikti_hata(self):
        s = kuyruk.sonuc_oku("bir şeyler oldu")
        self.assertEqual(s["tur"], "hata")

    def test_bos_cikti_hata(self):
        self.assertEqual(kuyruk.sonuc_oku("")["tur"], "hata")


class HesapTest(unittest.TestCase):
    def test_01_hesabi_reddedilir(self):
        with self.assertRaises(ValueError):
            kuyruk.hesaplari_dogrula(["02", "01"])

    def test_bilinmeyen_hesap_reddedilir(self):
        with self.assertRaises(ValueError):
            kuyruk.hesaplari_dogrula(["08"])

    def test_butun_hesaplar_her_projede_calisir(self):
        hepsi = ["02", "03", "04", "05", "06", "07", "agy-opus", "agy-gemini", "agy-gemini-2", "codex-02"]
        for proje in (None, "corecore", "corecore-web", "idpass"):
            self.assertEqual(kuyruk.hesaplari_dogrula(hepsi, proje), hepsi)
        for yasak in ("01", "codex-01"):
            with self.assertRaises(ValueError):
                kuyruk.hesaplari_dogrula([yasak], "corecore")

    def test_antigravity_hesaplari(self):
        self.assertEqual(kuyruk.hesaplari_dogrula(["agy-opus", "agy-gemini"]), ["agy-opus", "agy-gemini"])
        self.assertEqual(kuyruk.agy_modeli("agy-gemini"), "gemini-4-carbon-high")
        self.assertEqual(kuyruk.agy_modeli("agy-opus"), "claude-opus-5-5-high")
        self.assertIsNone(kuyruk.agy_modeli("02"))

    def test_izinli_hesaplar(self):
        self.assertEqual(kuyruk.hesaplari_dogrula(["02", "03", "04", "05"]), ["02", "03", "04", "05"])


class SabitPlan(unittest.TestCase):
    def test_fixed_identifiers(self):
        import onayli
        self.assertEqual(len(onayli.PLAN),305)
        self.assertEqual(sum(k.startswith("CC-") for k in onayli.PLAN),172)
        self.assertEqual(sum(k.startswith("ID-") for k in onayli.PLAN),133)

    def test_invalid_edits_and_duplicates(self):
        import onayli, json
        from pathlib import Path
        jobs = json.loads(Path(__file__).with_name("ornek_isler.json").read_text())
        self.assertEqual(len(onayli.liste_dogrula(jobs)),len(jobs))
        for items in [[],jobs*2,[dict(jobs[0],kimlik="CC-999")],[dict(jobs[0],baslik="Başka iş")]]:
            with self.assertRaises(ValueError):
                onayli.liste_dogrula(items)

    def test_retry_cannot_rewrite_or_add(self):
        import akis
        q=akis.KuyrukAkisi()
        q.gorevler=[{"kimlik":"CC-01","baslik":"A"},{"kimlik":"ID-01","baslik":"B"}]
        q.sonuclar={"CC-01":{"tur":"engel"},"ID-01":{"tur":"pr"}}
        self.assertFalse(hasattr(q,"gorev_ekle"))
        self.assertFalse(hasattr(q,"listeyi_guncelle"))
        q.yeniden_dene([{"kimlik":"CC-01","baslik":"hack"},"CC-02","ID-01"])
        self.assertFalse(q.bekleyen)
        q.yeniden_dene(["CC-01","CC-01"])
        q.ci_duzelt(["ID-01","ID-01","ID-01-ci"])
        self.assertEqual(list(q.bekleyen),[1,0])
        self.assertEqual(q.gorevler,[{"kimlik":"CC-01","baslik":"A"},{"kimlik":"ID-01","baslik":"B"}])
        self.assertEqual(q.durum()["toplam"],2)


if __name__ == "__main__":
    unittest.main()
