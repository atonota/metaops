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

    def test_realm_dosyasinda_kayit_ve_sifirlama_kapali_baslar(self):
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

    def test_hatali_giris_ve_eski_olay_bildirimi_gitmez(self):
        # Hatalı giriş e-postası dışarıdan tetiklenebilir. E-posta kotasını tüketir.
        # Eski olay adları yeni adlarla birlikte gelir. Kalırsa her değişiklik iki e-posta gönderir.
        satir = next(s for s in COMPOSE.splitlines() if "KC_SPI_EVENTS_LISTENER__EMAIL__EXCLUDE_EVENTS:" in s)
        degerler = satir.split(":", 1)[1].strip().split(",")
        self.assertEqual(sorted(degerler), ["LOGIN_ERROR", "REMOVE_TOTP", "UPDATE_PASSWORD", "UPDATE_TOTP"])
        self.assertNotIn("UPDATE_CREDENTIAL", satir)
        self.assertNotIn("REMOVE_CREDENTIAL", satir)
        self.assertNotIn("INCLUDE_EVENTS", COMPOSE)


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

    def test_ornek_dosyada_gercek_eposta_siri_yok(self):
        satirlar = dict(s.split("=", 1) for s in ORNEK.splitlines() if s.startswith("SMTP_"))
        self.assertEqual(satirlar["SMTP_USER"], "degistirin")
        self.assertEqual(satirlar["SMTP_PASSWORD"], "degistirin")
        self.assertTrue(satirlar["SMTP_HOST"].endswith(".test"), satirlar["SMTP_HOST"])


class SmtpBetikTest(unittest.TestCase):
    AYARLA = (KOK / "smtp-ayarla.sh").read_text(encoding="utf-8")
    DENE = (KOK / "smtp-dene.sh").read_text(encoding="utf-8")

    def test_parola_komut_satirina_yazilmaz(self):
        self.assertIn("password: env.SMTP_PASSWORD", self.AYARLA)
        self.assertIn("update realms/platform --config \"$cfg\" -f -", self.AYARLA)
        for betik in (self.AYARLA, self.DENE):
            self.assertNotIn("--password", betik)
            self.assertNotIn("smtpServer.password", betik)
            self.assertIn('KC_CLI_PASSWORD="$KC_BOOTSTRAP_ADMIN_PASSWORD"', betik)

    def test_betikler_sunucuyu_yeniden_baslatmaz(self):
        for betik in (self.AYARLA, self.DENE):
            for yasak in ("restart", "compose up", "compose down", "docker stop", "docker rm"):
                self.assertNotIn(yasak, betik, yasak)

    def test_kayit_eposta_olmadan_acilmaz(self):
        betik = (KOK / "kayit-ac.sh").read_text(encoding="utf-8")
        denetim = betik.index("smtpServer")
        acma = betik.index("registrationAllowed=true")
        self.assertLess(denetim, acma)
        self.assertIn("resetPasswordAllowed=true", betik)
        self.assertIn("exit 1", betik[denetim:acma])
        self.assertNotIn("--password", betik)
        for yasak in ("restart", "compose up", "compose down", "docker stop"):
            self.assertNotIn(yasak, betik, yasak)

    def test_deneme_kullanicisi_silinir(self):
        gonder = self.DENE.index("execute-actions-email")
        sil = self.DENE.index('delete "users/$id"')
        self.assertLess(gonder, sil)
        self.assertIn("|| sonuc=$?", self.DENE)


class BildirimBetikTest(unittest.TestCase):
    BETIK = (KOK / "bildirim-ac.sh").read_text(encoding="utf-8")

    def test_once_hatali_giris_ayarini_ve_epostayi_denetler(self):
        ayar = self.BETIK.index("KC_SPI_EVENTS_LISTENER__EMAIL__EXCLUDE_EVENTS")
        smtp = self.BETIK.index("smtpServer(host)")
        yaz = self.BETIK.index("update realms/platform")
        self.assertLess(ayar, yaz)
        self.assertLess(smtp, yaz)
        self.assertGreaterEqual(self.BETIK[:yaz].count("exit 1"), 2)

    def test_hatali_giris_ayari_listede_aranir(self):
        self.assertIn('tr "," "\\n" | grep -qx LOGIN_ERROR', self.BETIK)

    def test_var_olan_dinleyiciler_korunur(self):
        self.assertIn('--fields eventsListeners', self.BETIK)
        self.assertIn('(.eventsListeners // []) as $l', self.BETIK)
        self.assertIn('$l + ["email"]', self.BETIK)
        self.assertNotIn("eventsListeners=", self.BETIK)

    def test_sunucuyu_yeniden_baslatmaz_ve_parola_yazmaz(self):
        self.assertIn('KC_CLI_PASSWORD="$KC_BOOTSTRAP_ADMIN_PASSWORD"', self.BETIK)
        self.assertNotIn("--password", self.BETIK)
        for yasak in ("restart", "compose up", "compose down", "docker stop", "docker rm"):
            self.assertNotIn(yasak, self.BETIK, yasak)


if __name__ == "__main__":
    unittest.main()
