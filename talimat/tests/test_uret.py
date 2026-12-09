#!/usr/bin/env python3
"""Talimat üreticisinin testleri. Test yalnız depodaki dosyaları kullanır.

Çalıştırma: python3 -I -B -m unittest discover -s talimat/tests
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import uret  # noqa: E402

BASLIK = "## Kesin kural: commit, PR ve birleştirme"
BEKLEME_BASLIK = "## Bekleme kuralı: turu arka planda bekleyen işle bitirmeyin"
IS_DEVRI_BASLIK = "## İş devri kuralı"
KURAL_3 = '3. Arka planda bekleyen işler için "Bekleme kuralı" bölümüne uyun.'
ESKI_KURAL_3 = "arka planda başlattığınız işleri durdurun"
ORNEK = os.path.join(ROOT, "ornek-yerel.json")
CANLI_KURULUM_BASLIK = "### RM için ek kural: canlı kurulum"
CANLI_KURULUM_YOL = "/kurulum/canli-kurulum-kurali.md"
HAVUZ_AYARI_BASLIK = "### RTE için ek kural: havuz ayarı"
HAVUZ_AYARI_YOL = "/claude-havuz/havuz-ayari-kurali.md"
NOBET_BASLIK = "### RTE için ek kural: nöbet görevi"
NOBET_KOMUT = "python3 -I {metaops}/nobet/nobet.py"
BEKLENEN_SAYI = 47
KURALLAR = os.path.join(os.path.dirname(ROOT), "paperclip", "kurallar")
# Ortak kesin kurallar (AJA-6888). Sıra, kesin_kurallar_ekle.py betiğindeki sıradır.
ORTAK_KESIN_KURALLAR = [
    ("is-sirasi-kurali", "## Kesin kural: iş sırası"),
    ("talep-yolu-kurali", "## Kesin kural: talepler SAFe takımı üzerinden akar"),
    ("p3-bulgu-kurali", "## Kesin kural: P3 bulgusu işi geri göndermez"),
    ("standart-uyumu-kurali", "## Kesin kural: standart uyumu"),
    ("yeni-is-yasagi-kurali", "## Kesin kural: yeni iş açılmaz, PR için ayrı tören işi açılmaz"),
    ("engel-odagi-kurali", "## Kesin kural: önce engel açılır, kök neden çözülür"),
]
URUN_ADLARI_BASLIK = "## Ürün adları ve alan adları"
URUN_ADLARI_METIN = """## Ürün adları ve alan adları

Proje sahibi bu adları 30 Kasım 2026 Pazartesi günü belirledi.

- Geliştirdiğimiz uygulamanın adı "corecore" adıdır. Harflerin hepsi küçüktür.
- Uygulamanın alan adı `corecore.dev` adresidir. Bu adres ürünün ve teknik web sitesinin adresidir.
- `corecore.app` müşteriye dönük tanıtım sitesinin adresidir. Bu site MVP işi değildir. Düzeyi kurumsal düzeydir.
- Bağımsız kimlik ürününün adı "idp pass" adıdır. Kimlik ürününün alan adı `idpass.dev` adresidir.
- Giriş ekranının adresi `login.idpass.dev` adresidir. Program geçidinin adresi `api.idpass.dev` adresidir.
- Eski adlar "Atonota", "AtonotA Login" ve `atonota.net` adlarıdır. Yeni metinde eski adı kullanmayın.
- Tarihsel kayıt belgelerindeki eski ada dokunmayın.
- Kod, klasör, komut ve ortam değişkeni adları için karar yok. Bu adları kendiliğinden değiştirmeyin.
- Ajanlar alan adı satın almaz. Ajanlar DNS kaydı değiştirmez."""
KURAL_16 = (
    "16. Ajanlar `/review`, `/merge` veya `/fix` yorumu yazmaz. "
    "Committer yalnız U-7 koşullarıyla `/ultrafix` yazabilir."
)
YEREL_DESEN = [
    re.compile(r"/Users/"),
    re.compile(r"/home/"),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"),
    re.compile(r"karacaismail"),
]


def parca_dosyalari():
    for klasor in ("sablon", "roller"):
        for kok, _, adlar in os.walk(os.path.join(ROOT, klasor)):
            for ad in adlar:
                yield os.path.join(kok, ad)


class Uretim(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.cikti = cls.tmp.name
        cls.yazilan = uret.uret(uret.yerel_oku(ORNEK), cls.cikti)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def dosyalar(self):
        return sorted(
            os.path.join(self.cikti, ad, "AGENTS.md") for ad in os.listdir(self.cikti)
        )

    def test_47_dosya_uretilir(self):
        self.assertEqual(len(self.yazilan), BEKLENEN_SAYI)
        self.assertEqual(len(self.dosyalar()), BEKLENEN_SAYI)
        for yol in self.dosyalar():
            self.assertTrue(os.path.isfile(yol), yol)

    def test_her_dosyada_urun_adlari_bolumu_var(self):
        for yol in self.dosyalar():
            with open(yol, encoding="utf-8") as fh:
                metin = fh.read()
            self.assertEqual(metin.split("\n").count(URUN_ADLARI_BASLIK), 1, yol)
            self.assertIn(URUN_ADLARI_METIN + "\n", metin, yol)

    def test_uretilen_talimatlarda_eski_propr_gorevi_kalmaz(self):
        eski_hukum = re.compile(
            r"ProPR çakışma çözmez|çakışmayı siz çözün|yazar çakışmayı yerelde|"
            r"/review` (?:yorumu yazar|yazın)|/review incelemesi QA'dan önce",
            re.IGNORECASE,
        )
        eski_hukumlu_dosyalar = []
        for yol in self.dosyalar():
            with open(yol, encoding="utf-8") as fh:
                metin = fh.read()
            if eski_hukum.search(metin):
                eski_hukumlu_dosyalar.append(yol)
        self.assertEqual(eski_hukumlu_dosyalar, [])

    def test_is_akisinda_tek_cakisma_sahibi_var(self):
        with open(os.path.join(ROOT, "sablon", "is-akisi.md"), encoding="utf-8") as fh:
            metin = fh.read()
        self.assertIn("Çakışmaları yalnız ProPR çözer.", metin)
        self.assertIn("Kabul testi", metin)
        self.assertIn("aynı ölçüm", metin)

    def test_her_dosyada_commit_basligi_var(self):
        for yol in self.dosyalar():
            with open(yol, encoding="utf-8") as fh:
                satirlar = fh.read().split("\n")
            self.assertIn(BASLIK, satirlar, yol)

    def test_doldurulmamis_degisken_kalmaz(self):
        for yol in self.dosyalar():
            with open(yol, encoding="utf-8") as fh:
                metin = fh.read()
            self.assertNotIn("{{", metin, yol)
            self.assertNotIn("}}", metin, yol)

    def test_dosya_bicimi(self):
        for yol in self.dosyalar():
            with open(yol, "rb") as fh:
                ham = fh.read()
            self.assertNotIn(b"\r", ham, yol)
            self.assertTrue(ham.endswith(b"\n"), yol)
            self.assertFalse(ham.endswith(b"\n\n"), yol)

    def test_ornek_degerler_yerlesir(self):
        with open(ORNEK, encoding="utf-8") as fh:
            ornek = json.load(fh)["degiskenler"]
        yol = self.dosyalar()[0]
        with open(yol, encoding="utf-8") as fh:
            metin = fh.read()
        self.assertIn(ornek["METAOPS_DIZINI"] + "/birlestirme/pr_karar.py", metin)

    def test_16_kural_u7_istisnasini_tasir(self):
        # Kural dosyasındaki T-11 ve U-7 kurallarının şablondaki karşılığıdır.
        for yol in self.dosyalar():
            with open(yol, encoding="utf-8") as fh:
                satirlar = fh.read().split("\n")
            bolum = satirlar[satirlar.index(BASLIK):]
            kural = [s for s in bolum if s.startswith("16. ")][:1]
            self.assertEqual(kural, [KURAL_16], yol)


    def test_ortak_kesin_kurallar_her_dosyanin_sonunda_bir_kez_gecer(self):
        # uret.py çıktısı ortak kuralları silmez (AJA-6888, AJA-7225).
        beklenen = []
        for ad, baslik in ORTAK_KESIN_KURALLAR:
            with open(os.path.join(ROOT, "sablon", ad + ".md"), encoding="utf-8") as fh:
                metin = fh.read().rstrip("\n")
            self.assertEqual(metin.split("\n")[0], baslik, ad)
            beklenen.append(metin)
        son = "\n\n" + "\n\n".join(beklenen) + "\n"
        for yol in self.dosyalar():
            with open(yol, encoding="utf-8") as fh:
                metin = fh.read()
            for _, baslik in ORTAK_KESIN_KURALLAR:
                self.assertEqual(metin.split("\n").count(baslik), 1, (yol, baslik))
            self.assertTrue(metin.endswith(son), yol)

    def test_bekleme_kurali_basligi_tam_bir_kez_gecer(self):
        # Canlı talimat dosyalarındaki "Bekleme kuralı" bölümünün şablondaki karşılığıdır.
        for yol in self.dosyalar():
            with open(yol, encoding="utf-8") as fh:
                metin = fh.read()
            self.assertEqual(metin.split("\n").count(BEKLEME_BASLIK), 1, yol)
            self.assertEqual(metin.count("## Bekleme kuralı"), 1, yol)

    def test_is_devri_3_kurali_bekleme_kuralina_gonderir(self):
        uygulayici = 0
        for yol in self.dosyalar():
            with open(yol, encoding="utf-8") as fh:
                metin = fh.read()
            self.assertFalse(ESKI_KURAL_3 in metin, yol)
            satirlar = metin.split("\n")
            if KURAL_3 not in satirlar:
                continue
            uygulayici += 1
            self.assertEqual(satirlar.count(KURAL_3), 1, yol)
            self.assertLess(satirlar.index(IS_DEVRI_BASLIK), satirlar.index(KURAL_3), yol)
        self.assertEqual(uygulayici, 16)

    def _rol_bolumu(self, baslik, yol_eki, sahip):
        with open(ORNEK, encoding="utf-8") as fh:
            metaops = json.load(fh)["degiskenler"]["METAOPS_DIZINI"]
        for yol in self.dosyalar():
            with open(yol, encoding="utf-8") as fh:
                metin = fh.read()
            anahtar = os.path.basename(os.path.dirname(yol))
            satirlar = metin.split("\n")
            if anahtar != sahip:
                self.assertNotIn(baslik, satirlar, yol)
                self.assertNotIn(yol_eki, metin, yol)
                continue
            self.assertEqual(satirlar.count(baslik), 1, yol)
            bolum = "\n".join(satirlar[satirlar.index(BASLIK):])
            self.assertIn(baslik, bolum, yol)
            self.assertIn(metaops + yol_eki, metin, yol)

    def test_review_tavani_gelistirici_qa_ve_committerda(self):
        # R-1 ve R-2 (AJA-7073): iki takımın geliştirici, QA ve Committer ajanları bu bölümü taşır.
        baslik = "## Review tur tavanı: R-1 ve R-2"
        tasiyan = set()
        for yol in self.dosyalar():
            with open(yol, encoding="utf-8") as fh:
                metin = fh.read()
            if baslik in metin.split("\n"):
                self.assertIn("/birlestirme/pr_karar.py review", metin, yol)
                tasiyan.add(os.path.basename(os.path.dirname(yol)))
        for takim in ("team-a", "team-b"):
            for rol in ("qa", "committer", "backend-developer", "backend-developer-2",
                        "frontend-developer", "frontend-developer-2", "full-stack-developer",
                        "full-stack-developer-2", "ux-developer"):
                self.assertIn("%s-%s" % (takim, rol), tasiyan)
        self.assertNotIn("team-a-po", tasiyan)

    def test_rm_kurulumu_urun_dagitimindan_ayrilir(self):
        for yol in self.dosyalar():
            with open(yol, encoding="utf-8") as fh:
                metin = fh.read()
            self.assertIn("metaops çalışan kopyalarını", metin, yol)
            self.assertIn("Hüseyin Cengiz ürün sunucusuna dağıtım yapar.", metin, yol)
            self.assertNotIn("RM birleşmiş kaynağı onaylı canlı ortama kurar.", metin, yol)
            self.assertNotIn("Canlıya çıkış için kullanıcı onayını bekleyin.", metin, yol)

    def test_canli_kurulum_bolumu_yalniz_rm_dosyasinda(self):
        self._rol_bolumu(CANLI_KURULUM_BASLIK, CANLI_KURULUM_YOL, "team-safe-rm")

    def test_havuz_ayari_bolumu_yalniz_rte_dosyasinda(self):
        self._rol_bolumu(HAVUZ_AYARI_BASLIK, HAVUZ_AYARI_YOL, "team-safe-rte")

    def test_nobet_bolumu_yalniz_rte_dosyasinda(self):
        # AJA-4279: nöbet görevi yalnız RTE talimatında durur.
        with open(ORNEK, encoding="utf-8") as fh:
            metaops = json.load(fh)["degiskenler"]["METAOPS_DIZINI"]
        for yol in self.dosyalar():
            with open(yol, encoding="utf-8") as fh:
                metin = fh.read()
            satirlar = metin.split("\n")
            if os.path.basename(os.path.dirname(yol)) != "team-safe-rte":
                self.assertNotIn(NOBET_BASLIK, satirlar, yol)
                self.assertNotIn("nobet/nobet.py", metin, yol)
                self.assertNotIn("hepsi-dolu.bildirildi", metin, yol)
                continue
            self.assertEqual(satirlar.count(NOBET_BASLIK), 1, yol)
            # Bölüm "Bekleme kuralı" bölümünün ekidir. Sonraki "## " başlığında biter.
            bas = satirlar.index(NOBET_BASLIK)
            self.assertLess(satirlar.index(BEKLEME_BASLIK), bas, yol)
            son = next(i for i in range(bas + 1, len(satirlar)) if satirlar[i].startswith("## "))
            self.assertEqual(
                [s for s in satirlar[satirlar.index(BEKLEME_BASLIK) + 1:bas] if s.startswith("## ")], [], yol
            )
            bolum = "\n".join(satirlar[bas:son])
            self.assertIn(NOBET_KOMUT.format(metaops=metaops), bolum, yol)
            self.assertIn('"DİKKAT"', bolum, yol)
            # Tek kart kuralı: kartı havuz açar, RTE ikinci kartı açmaz.
            self.assertIn("durum/hepsi-dolu.bildirildi", bolum, yol)
            self.assertIn("yeni kart açmaz", bolum, yol)
            self.assertIn("durum/01.olcum", bolum, yol)
            self.assertIn("yalnız okur", bolum, yol)
            self.assertIn("Zamanlanmış iş kurmayın.", bolum, yol)


class ParcaGuvenligi(unittest.TestCase):
    def test_ortak_kesin_kurallar_kural_dosyasiyla_ayni(self):
        # Şablon ile paperclip/kurallar aynı metni taşır. Biri değişirse öteki de değişir.
        for ad, _ in ORTAK_KESIN_KURALLAR:
            with open(os.path.join(ROOT, "sablon", ad + ".md"), "rb") as fh:
                sablon = fh.read()
            with open(os.path.join(KURALLAR, ad + ".md"), "rb") as fh:
                kural = fh.read()
            self.assertEqual(sablon, kural, ad)

    def test_her_rol_ortak_kesin_kurallari_sonda_tasir(self):
        beklenen = [{"ortak": ad} for ad, _ in ORTAK_KESIN_KURALLAR]
        for rol in uret.rolleri_oku():
            self.assertEqual(rol["bolumler"][-len(beklenen):], beklenen, rol["anahtar"])

    def test_sablon_ve_rollerde_yerel_bilgi_yok(self):
        bulunan = []
        for yol in parca_dosyalari():
            with open(yol, encoding="utf-8") as fh:
                metin = fh.read()
            for desen in YEREL_DESEN:
                if desen.search(metin):
                    bulunan.append((os.path.relpath(yol, ROOT), desen.pattern))
        self.assertEqual(bulunan, [])

    def test_rol_bolumleri_var(self):
        roller = uret.rolleri_oku()
        self.assertEqual(len(roller), BEKLENEN_SAYI)
        for rol in roller:
            for bolum in rol["bolumler"]:
                yol = uret.bolum_yolu(rol, bolum)
                self.assertTrue(os.path.isfile(yol), (rol["anahtar"], bolum))
                if "ek" in bolum:
                    self.assertTrue(os.path.isfile(uret.ek_yolu(bolum)), (rol["anahtar"], bolum))


class Korumalar(unittest.TestCase):
    def test_doldurulmamis_degiskende_durur(self):
        with self.assertRaises(uret.UretimHatasi):
            uret.doldur("Yol: {{YOK}}", {"TAKIM": "Team A"})

    def test_canli_klasore_yazmaz(self):
        with tempfile.TemporaryDirectory() as canli:
            yerel = uret.yerel_oku(ORNEK)
            yerel["canli_dizin"] = canli
            with self.assertRaises(uret.UretimHatasi):
                uret.uret(yerel, os.path.join(canli, "cikti"))
            self.assertEqual(os.listdir(canli), [])


class FarkRaporu(unittest.TestCase):
    def test_ayni_ve_farkli_yazar(self):
        with tempfile.TemporaryDirectory() as tmp:
            cikti = os.path.join(tmp, "cikti")
            canli = os.path.join(tmp, "canli")
            yerel = uret.yerel_oku(ORNEK)
            uret.uret(yerel, cikti)
            anahtarlar = sorted(os.listdir(cikti))
            ilk, ikinci = anahtarlar[0], anahtarlar[1]
            yerel["canli_dizin"] = canli
            yerel["ajanlar"] = {ilk: "k1", ikinci: "k2"}
            for anahtar, kimlik in yerel["ajanlar"].items():
                os.makedirs(os.path.join(canli, kimlik, "instructions"))
                with open(os.path.join(cikti, anahtar, "AGENTS.md"), encoding="utf-8") as fh:
                    metin = fh.read()
                if kimlik == "k2":
                    metin += "Fazla satır\n"
                with open(os.path.join(canli, kimlik, "instructions", "AGENTS.md"), "w", encoding="utf-8") as fh:
                    fh.write(metin)
            once = {
                k: os.stat(os.path.join(canli, k, "instructions", "AGENTS.md")).st_mtime_ns
                for k in ("k1", "k2")
            }
            rapor, sayilar = uret.fark_raporu(yerel, cikti, anahtarlar=[ilk, ikinci])
            self.assertEqual(sayilar, {"aynı": 1, "farklı": 1, "eksik": 0})
            self.assertIn(f"{ilk}: aynı", rapor)
            self.assertIn(f"{ikinci}: farklı", rapor)
            self.assertIn("-Fazla satır", rapor)
            sonra = {
                k: os.stat(os.path.join(canli, k, "instructions", "AGENTS.md")).st_mtime_ns
                for k in ("k1", "k2")
            }
            self.assertEqual(once, sonra)


class KomutSatiri(unittest.TestCase):
    def test_komut_cikti_yazar(self):
        with tempfile.TemporaryDirectory() as tmp:
            sonuc = subprocess.run(
                [sys.executable, "-I", "-B", os.path.join(ROOT, "uret.py"),
                 "--yerel", ORNEK, "--cikti", tmp],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(sonuc.returncode, 0, sonuc.stderr)
            self.assertEqual(len(os.listdir(tmp)), BEKLENEN_SAYI)


if __name__ == "__main__":
    unittest.main()
