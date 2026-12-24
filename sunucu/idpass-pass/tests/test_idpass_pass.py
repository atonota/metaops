# SPDX-License-Identifier: MIT
"""pass.idpass.dev dağıtım dosyalarının güvenlik sınırlarını denetler.

Testler yalnız dosyaları okur. Sunucuya bağlanmaz.
Çalıştırma: python3 -I -B -m unittest discover -s sunucu/idpass-pass/tests
"""
import json
import pathlib
import re
import unittest

KOK = pathlib.Path(__file__).resolve().parents[1]
REALM = json.loads((KOK / "realm" / "platform-realm.json").read_text(encoding="utf-8"))
COMPOSE = (KOK / "compose.yaml").read_text(encoding="utf-8")
CADDY = (KOK / "caddy" / "pass.idpass.dev.caddy").read_text(encoding="utf-8")
ORNEK = (KOK / "secret.env.example").read_text(encoding="utf-8")


class RealmTest(unittest.TestCase):
    def test_realm_adi_platform(self):
        self.assertEqual(REALM["realm"], "platform")

    def test_deneme_verisi_yok(self):
        for anahtar in ("users", "clients", "identityProviders", "identityProviderMappers",
                        "organizations", "groups", "smtpServer"):
            self.assertNotIn(anahtar, REALM, anahtar)
        metin = json.dumps(REALM)
        for iz in ("localhost", "idpass-local", "idpass-mail", "deneme", "kurum-saml", "kurum-dizini"):
            self.assertNotIn(iz, metin, iz)

    def test_eposta_olmadan_kayit_ve_sifirlama_kapali(self):
        self.assertIs(REALM["registrationAllowed"], False)
        self.assertIs(REALM["resetPasswordAllowed"], False)

    def test_kaba_kuvvet_korumasi_acik(self):
        self.assertIs(REALM["bruteForceProtected"], True)
        self.assertEqual(REALM["sslRequired"], "external")


class ComposeTest(unittest.TestCase):
    def test_portlar_yalniz_yerel_adreste(self):
        portlar = re.findall(r'^\s*-\s*"([^"]+)"\s*$', COMPOSE.split("ports:", 1)[1].split("volumes:", 1)[0], re.M)
        self.assertEqual(portlar, ["127.0.0.1:18180:8080"])
        self.assertEqual(COMPOSE.count("ports:"), 1)

    def test_canli_modda_calisir(self):
        self.assertIn('command: ["start", ', COMPOSE)
        self.assertNotIn("start-dev", COMPOSE)

    def test_yonetim_adresi_tailscale(self):
        self.assertIn("KC_HOSTNAME: https://pass.idpass.dev\n", COMPOSE)
        self.assertRegex(COMPOSE, r"KC_HOSTNAME_ADMIN: https://[a-z0-9-]+\.tail[0-9a-f]+\.ts\.net:\d+\n")

    def test_deneme_realmi_ice_alinmaz(self):
        self.assertIn("./realm:/opt/keycloak/data/import:ro", COMPOSE)

    def test_sirlar_dosyaya_yazilmaz(self):
        for ad in ("KC_DB_PASSWORD", "KC_BOOTSTRAP_ADMIN_PASSWORD", "POSTGRES_PASSWORD"):
            for satir in COMPOSE.splitlines():
                if satir.strip().startswith(ad + ":"):
                    self.assertRegex(satir, r":\s*\$\{", satir)


class CaddyTest(unittest.TestCase):
    def test_yalniz_genel_adrese_baglanir(self):
        self.assertIn("bind {$PUBLIC_IP}", CADDY)

    def test_yonetim_yollari_kapali(self):
        satir = next(s for s in CADDY.splitlines() if s.strip().startswith("@closed"))
        for yol in ("/admin", "/admin/*", "/realms/master", "/realms/master/*",
                    "/metrics", "/metrics/*", "/health", "/health/*"):
            self.assertIn(" " + yol, satir + " ", yol)
        self.assertIn("respond @closed 404", CADDY)
        self.assertLess(CADDY.index("respond @closed 404"), CADDY.index("reverse_proxy"))

    def test_yerel_keycloaka_yonlendirir(self):
        self.assertIn("reverse_proxy 127.0.0.1:18180", CADDY)


class OrnekTest(unittest.TestCase):
    def test_ornek_dosyada_gercek_sir_yok(self):
        for satir in ORNEK.splitlines():
            if satir.startswith("KC_") and "PASSWORD" in satir:
                self.assertTrue(satir.endswith("=degistirin"), satir)


if __name__ == "__main__":
    unittest.main()
