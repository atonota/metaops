import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "taskx"))

import hiz

import taskx


class OlcumTest(unittest.TestCase):
    def setUp(self):
        gecici = tempfile.TemporaryDirectory()
        self.addCleanup(gecici.cleanup)
        self.db = Path(gecici.name, "hiz.db")
        self.an = datetime(2026, 12, 29, 0, 30, tzinfo=taskx.TR)

    def satir(self, kimlik, dakika):
        return {
            "kimlik": kimlik,
            "proje": "corecore",
            "an": (self.an - timedelta(minutes=dakika)).isoformat(),
        }

    def test_saat_siniri_ve_tekillik(self):
        veri = [
            self.satir("CC-1", 30),
            self.satir("CC-1", 30),
            self.satir("CC-2", 60),
            self.satir("CC-3", 1440),
            self.satir("CC-4", -2),
            self.satir("CC-5", 31),
        ]
        o = hiz.olc(self.db, self.an, veri, 652)
        self.assertEqual((o["son_saat"], o["son_gun"]), (2, 3))
        self.assertEqual(len(o["saatler"]), 24)
        self.assertEqual(
            o["saatler"][0], {"an": "2026-12-28T23:00:00+03:00", "adet": 2}
        )
        self.assertEqual(o["saatler"][-1]["adet"], 1)

    def test_ayni_dakika_tekrar_ve_sonraki_duzeltme(self):
        hiz.olc(self.db, self.an, [], 651)
        for _ in range(2):
            hiz.olc(self.db, self.an, [self.satir("CC-1", 50)], 652)
        o = hiz.olc(self.db, self.an + timedelta(minutes=1), [], 653)
        self.assertEqual((o["baslangic"], o["ana_dal"], o["son_saat"]), (652, 653, 0))
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        self.assertEqual(
            db.execute("select ana_dal,son_saat from olcum order by an").fetchall(),
            [(652, 1), (653, 0)],
        )
        self.assertEqual(
            db.execute("select count(*),sum(adet) from saat").fetchone(), (24, 0)
        )

    def test_hatali_zamani_sifir_kaydetme(self):
        with self.assertRaises(ValueError):
            hiz.olc(self.db, self.an, [dict(self.satir("CC-1", 15), an="hata")], 652)
        self.assertFalse(self.db.exists())

    def test_eksik_kaynagi_yazma(self):
        plane = {
            ad: {"A": {"durum": "Done", "bitti": self.an.isoformat()}}
            for ad, _, _ in taskx.PROJELER
        }
        ozet = {"sayilar": {"ana_dal": 655}, "toplam": 1161}
        for hata, gh, arsiv in [
            (["eksik"], None, []),
            ([], "PR", []),
            ([], None, None),
        ]:
            taskx.olcum_ekle(ozet, self.db, self.an, plane, arsiv, [], hata, gh)
            self.assertIsNone(ozet["hiz"])
            self.assertFalse(self.db.exists())
        taskx.olcum_ekle(
            ozet, self.db, self.an, plane, [], taskx.bitis_olaylari(plane, []), [], None
        )
        self.assertEqual(ozet["hiz"]["son_saat"], 3)
        plane["corecore"]["A"]["durum"] = None
        taskx.olcum_ekle(ozet, self.db, self.an, plane, [], [], [], None)
        self.assertIsNone(ozet["hiz"])
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("select son_saat from olcum").fetchone(), (3,))
        db.close()

    def test_eksik_plane_sayfasi(self):
        with patch.object(taskx, "_plane_istek", return_value={}):
            with self.assertRaises(ValueError):
                taskx._plane_hepsi("/")
        satir = {"state": "yeni", "external_id": "CC-1"}
        with patch.object(taskx, "_plane_hepsi", side_effect=[[], [], [satir]]):
            with self.assertRaises(ValueError):
                taskx._plane_proje("x", "corecore", "CC", "p")

    def test_arsivden_acilan_web_gorevi(self):
        arsiv = [{"proje": "corecore web", "kimlik": "CW-P7", "bitti": self.an.isoformat()}]
        olaylar = taskx.bitis_olaylari({}, arsiv)
        self.assertEqual(hiz.olc(self.db, self.an, olaylar, 652)["son_saat"], 1)
        acik = {"corecore-web": {"CW-P7": {"durum": "Todo"}}}
        self.assertEqual(taskx.bitis_olaylari(acik, arsiv), [])
