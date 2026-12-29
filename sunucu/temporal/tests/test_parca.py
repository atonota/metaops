import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "isci"))

import kuyruk
import plane
from test_plane import ORNEK, SahtePlane, ice_aktarilmis, proje


class AltIsler(SahtePlane):
    def __call__(self, method, path, body=None):
        if path.endswith("/issues/") and method == "POST":
            n = len(self.isler) + 1
            child = dict(body, id=str(n), sequence_id=n)
            self.isler[str(n)] = child
            return child
        if method == "GET" and path.rstrip("/").endswith("/ilk"):
            return self.isler["ilk"]
        return super().__call__(method, path, body)


class ParcaTest(unittest.TestCase):
    def setUp(self):
        self.api = AltIsler([ice_aktarilmis(ORNEK["ID-57"], "ilk", "s-calisiyor")])
        self.p = proje(self.api)
        self.p._prlar = lambda k: []
        self.plan = kuyruk.sonuc_oku('TQ_SONUC: BOL ["Alan kontrolü ve testi","Kayıt bağlantısı ve testi"]')

    def test_alt_isler_bitmeden_ana_is_baslamaz(self):
        self.assertEqual(self.plan["tur"], "bol")
        self.p.sonuc_yaz("ilk", self.plan, "02")
        self.p.sonuc_yaz("ilk", self.plan, "02")
        self.assertEqual(len(self.api.isler), 3)
        self.assertEqual(self.api.isler["2"]["parent"], "ilk")
        self.api.isler["2"]["name"] = "Yeni ad"
        self.api.isler["3"]["name"] = "Diğer ad"
        self.assertEqual(self.p.gorev_al("02")["plane_id"], "2")
        self.assertIsNone(self.p.gorev_al("03"))
        self.p.durum_yap("2", plane.BITTI)
        self.assertEqual(self.p.gorev_al("03")["plane_id"], "3")
        self.p.durum_yap("3", plane.BITTI)
        self.assertEqual(self.p.gorev_al("02")["plane_id"], "ilk")

    def test_bozuk_plan_veya_acik_pr_icin_alt_is_acilmaz(self):
        for plan in [{"tur": "bol", "ayrinti": '["aynı görev 1","aynı görev 1"]'}, self.plan]:
            self.p._prlar = lambda k, plan=plan: ["OPEN"] if plan is self.plan else []
            self.p.sonuc_yaz("ilk", plan, "02")
            self.assertEqual(len(self.api.isler), 1)
            self.assertEqual(self.api.isler["ilk"]["state"], "s-engel")
            self.p.durum_yap("ilk", plane.CALISIYOR)

    def test_baglanti_kesilirse(self):
        self.p._prlar = lambda k: None
        with self.assertRaises(ConnectionError):
            self.p.sonuc_yaz("ilk", self.plan, "02")
        self.assertFalse(self.api.guncellemeler)
        self.p._prlar = lambda k: []

        def yanit_kaybi(method, path, body=None):
            answer = self.api(method, path, body)
            if method == "POST":
                raise TimeoutError
            return answer

        self.p.istek = yanit_kaybi
        with self.assertRaises(TimeoutError):
            self.p.sonuc_yaz("ilk", self.plan, "02")
        self.p.istek = self.api
        self.p.sonuc_yaz("ilk", self.plan, "02")
        self.assertEqual(len(self.api.isler), 3)
