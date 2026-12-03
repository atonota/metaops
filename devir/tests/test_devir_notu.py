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
    def yorumlari_ayarla(self, yorumlar):
        self.is_kaydi("a", [])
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
