# SPDX-License-Identifier: MIT
"""idpass deneme ortamının yalıtım kurallarını denetler (IP-B58, IP-B37).

Testler yalnız dosyaları okur. Sunucuya bağlanmaz.
Çalıştırma: python3 -I -B -m unittest discover -s sunucu/idpass-deneme/tests
"""
import pathlib
import re
import unittest

KOK = pathlib.Path(__file__).resolve().parents[1]
CANLI = KOK.parent / "idpass-pass"
COMPOSE = (KOK / "compose.yaml").read_text(encoding="utf-8")
CANLI_COMPOSE = (CANLI / "compose.yaml").read_text(encoding="utf-8")
ORNEK = (KOK / "secret.env.example").read_text(encoding="utf-8")
KUR = (KOK / "kur.sh").read_text(encoding="utf-8")
KURAL = (KOK / "izleme" / "kurallar.yml").read_text(encoding="utf-8")
PROM = (KOK / "izleme" / "prometheus.yml.sablon").read_text(encoding="utf-8")
AM = (KOK / "izleme" / "alertmanager.yml").read_text(encoding="utf-8")


class YalitimTest(unittest.TestCase):
    def test_proje_adi_canlidan_ayri(self):
        self.assertIn("name: idpass-deneme\n", COMPOSE)
        self.assertNotIn("name: idpass-pass\n", COMPOSE)

    def test_butun_portlar_yalniz_yerel_adreste_ve_canlidan_farkli(self):
        portlar = re.findall(r'^\s*-\s*"([^"]+:\d+:\d+)"\s*$', COMPOSE, re.M)
        self.assertTrue(portlar)
        for port in portlar:
            self.assertTrue(port.startswith("127.0.0.1:"), port)
        canli = set(re.findall(r'"127\.0\.0\.1:(\d+):', CANLI_COMPOSE))
        self.assertFalse(canli & {p.split(":")[1] for p in portlar})

    def test_adres_canli_adres_degil(self):
        self.assertNotIn("pass.idpass.dev", COMPOSE)
        self.assertRegex(COMPOSE, r"KC_HOSTNAME: https://[a-z0-9-]+\.tail[0-9a-f]+\.ts\.net:8447\n")

    def test_canli_birim_ve_sir_dosyasi_kullanilmaz(self):
        self.assertNotIn("/opt/idpass-pass", COMPOSE + KUR)
        self.assertNotIn("idpass-pass_db", COMPOSE)
        self.assertIn("/opt/idpass-deneme", KUR)

    def test_e_posta_yalniz_deneme_posta_kutusuna_gider(self):
        self.assertIn("axllent/mailpit:", COMPOSE)
        self.assertNotIn("resend", (COMPOSE + KUR + ORNEK).lower())
        self.assertIn('"host": "mailpit"', KUR)

    def test_imajlar_sabit_surumlu(self):
        for imaj in re.findall(r"^\s*image:\s*(\S+)", COMPOSE, re.M):
            self.assertNotRegex(imaj, r":latest$")
            self.assertIn(":", imaj)

    def test_ornek_sir_dosyasinda_gercek_deger_yok(self):
        for satir in ORNEK.splitlines():
            if "=" in satir and not satir.startswith("#"):
                ad, deger = satir.split("=", 1)
                if ad.endswith(("PASSWORD", "PAROLA")):
                    self.assertEqual(deger, "degistirin", ad)


class OlcumVeUyariTest(unittest.TestCase):
    def test_kullanici_olay_olcumu_acik(self):
        for parca in ("user-event-metrics", "--metrics-enabled=true", "--event-metrics-user-enabled=true",
                      "--event-metrics-user-tags=realm,clientId",
                      "--event-metrics-user-events=login,code_to_token,refresh_token"):
            self.assertIn(parca, COMPOSE, parca)

    def test_canli_ozellikleri_korunur(self):
        self.assertIn("update-email,recovery-codes", COMPOSE)

    def test_hata_orani_kurali(self):
        self.assertIn('error!=""', KURAL)
        self.assertIn("> 0.5", KURAL)
        self.assertIn(">= 20", KURAL)
        self.assertIn("[10m]", KURAL)

    def test_erisim_kurali(self):
        self.assertRegex(KURAL, r'up\{job="keycloak"\} == 0')
        self.assertIn("for: 2m", KURAL)

    def test_uyari_servis_ve_surum_tasir_kisisel_veri_tasimaz(self):
        self.assertIn("service: idpass-deneme", PROM)
        self.assertIn("version: __IDPASS_REV__", PROM)
        # Uyarı metni ve gruplama yalnız servis, sürüm ve realm etiketlerini kullanır.
        etiketler = set(re.findall(r"\$labels\.(\w+)", KURAL)) | set(re.findall(r"by \(([^)]*)\)", KURAL)[0].replace(" ", "").split(","))
        self.assertLessEqual(etiketler, {"service", "version", "realm"})
        self.assertNotRegex(AM, r"\.CommonLabels\.(username|email|ip|user)")

    def test_uyari_deneme_posta_kutusuna_gider(self):
        self.assertIn("smarthost: mailpit:1025", AM)
        self.assertIn("nobetci@deneme.test", AM)
        self.assertIn("send_resolved: true", AM)


if __name__ == "__main__":
    unittest.main()
