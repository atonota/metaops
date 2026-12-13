"""Devir notu kapısının sahte Paperclip ile kabul testleri."""
import test_devir


NOT = """### Devir notu

- Biten adımlar yazıldı.
- Kalan adımlar yazıldı.
- Dal ve commit yazıldı.
- Test sonucu yazıldı.
- Sıradaki tek adım yazıldı.
"""


class DevirNotuTestleri(test_devir.DevirTestBase):
    def yorumlari_ayarla(self, yorumlar, olaylar=()):
        self.fake.requests.clear()
        self.is_kaydi("a", list(olaylar))
        yol = f"/api/issues/{test_devir.ISSUE_ID}/comments"
        self.fake.get_responses[yol] = (200, yorumlar)

    def ret_bekle(self):
        sonuc = self.devret("b")
        metin = self.cikti(sonuc).casefold()
        self.assertEqual(sonuc.returncode, 1, metin)
        self.assertIn("devir notu", metin)
        self.assertEqual(self.fake.writes(), [])
        return metin

    def test_notsuz_devir_reddedilir_ve_mesaj_bes_bilgiyi_sayar(self):
        self.yorumlari_ayarla([])
        metin = self.ret_bekle()
        for bilgi in ("biten", "kalan", "dal ve commit", "test sonucu", "sıradaki tek adım"):
            with self.subTest(bilgi=bilgi):
                self.assertIn(bilgi, metin)

    def test_sahibin_devir_notu_varsa_devir_gecer(self):
        self.yorumlari_ayarla([
            {"authorAgentId": "a", "body": NOT},
            {"authorAgentId": "a", "body": "Test sonucu ayrıca paylaşıldı."},
        ])
        sonuc = self.devret("b")
        self.assertEqual(sonuc.returncode, 0, self.cikti(sonuc))
        self.assertEqual(len(self.fake.writes()), 1)

    def test_baska_ajanin_notu_sayilmaz(self):
        self.yorumlari_ayarla([{"authorAgentId": "b", "body": NOT}])
        self.ret_bekle()

    def test_yorumun_ortasindaki_baslik_sayilmaz(self):
        self.yorumlari_ayarla([
            {"authorAgentId": "a", "body": "Örnek metin\n\n" + NOT},
        ])
        self.ret_bekle()

    def test_son_devirden_onceki_not_sayilmaz(self):
        for saat in (2, 48):
            with self.subTest(saat=saat):
                self.yorumlari_ayarla(
                    [
                        {"authorAgentId": "a", "body": NOT, "createdAt": test_devir.zaman(saat + 3)},
                        {"authorAgentId": "a", "body": NOT, "createdAt": test_devir.zaman(saat + 1)},
                        {
                            "authorAgentId": "a",
                            "body": "Sonraki turda çalıştım ama devir notu yazmadım.",
                            "createdAt": test_devir.zaman(saat - 1),
                        },
                    ],
                    [
                        test_devir.devir_olayi("c", "a", saat),
                        test_devir.devir_olayi("a", "c", saat + 2),
                        test_devir.devir_olayi("d", "a", saat + 4),
                    ],
                )
                self.ret_bekle()

    def test_ilk_sahibin_onceki_turdaki_notu_sayilmaz(self):
        for olaylar in (
            [test_devir.devir_olayi("a", "c", 2), test_devir.devir_olayi("c", "a", 1)],
            [test_devir.devir_olayi("a", "c", 2)],
            [test_devir.devir_olayi("a", "c", 4), test_devir.devir_olayi("c", "d", 2)],
        ):
            with self.subTest(olay_sayisi=len(olaylar)):
                self.yorumlari_ayarla(
                    [{"authorAgentId": "a", "body": NOT, "createdAt": test_devir.zaman(3)}],
                    olaylar,
                )
                self.ret_bekle()

    def test_devir_gecmisi_varken_tarihsiz_ya_da_ayni_andaki_not_sayilmaz(self):
        devir = test_devir.devir_olayi("c", "a", 2)
        for yorum in (
            {"authorAgentId": "a", "body": NOT},
            {"authorAgentId": "a", "body": NOT, "createdAt": devir["createdAt"]},
        ):
            with self.subTest(created_at=yorum.get("createdAt")):
                self.yorumlari_ayarla([yorum], [devir])
                self.ret_bekle()

    def test_son_devirden_sonraki_not_gecer(self):
        self.yorumlari_ayarla(
            [{"authorAgentId": "a", "body": NOT, "createdAt": test_devir.zaman(1)}],
            [test_devir.devir_olayi("c", "a", 2)],
        )
        sonuc = self.devret("b")
        self.assertEqual(sonuc.returncode, 0, self.cikti(sonuc))
        self.assertEqual(len(self.fake.writes()), 1)

    def test_baslik_sonundaki_bosluk_notu_gecersiz_kilmaz(self):
        for baslik in ("### Devir notu ", "### Devir notu   \t\r"):
            with self.subTest(baslik=repr(baslik)):
                self.yorumlari_ayarla([
                    {"authorAgentId": "a", "body": NOT.replace("### Devir notu", baslik, 1)},
                ])
                sonuc = self.devret("b")
                self.assertEqual(sonuc.returncode, 0, self.cikti(sonuc))
                self.assertEqual(len(self.fake.writes()), 1)
