import gzip
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event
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
        self.assertTrue(ozet["hiz"]["eski"])
        plane["corecore"]["A"]["durum"] = "Done"
        with patch.object(hiz, "olc", side_effect=sqlite3.OperationalError()):
            taskx.olcum_ekle(ozet, self.db, self.an, plane, [], [], [], None)
        self.assertEqual(ozet["hiz"]["son_saat"], 3)
        self.assertEqual(ozet["hiz"]["an"], self.an.isoformat())
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("select son_saat from olcum").fetchone(), (3,))
        db.close()

    def test_eksik_plane_sayfasi(self):
        with (
            patch.object(taskx, "_plane_istek", return_value={}),
            self.assertRaises(ValueError),
        ):
            taskx._plane_hepsi("/")
        satir = {"state": "yeni", "external_id": "CC-1"}
        with (
            patch.object(taskx, "_plane_hepsi", side_effect=[[], [], [satir]]),
            self.assertRaises(ValueError),
        ):
            taskx._plane_proje("x", "corecore", "CC", "p")

    def test_arsivden_acilan_web_gorevi(self):
        arsiv = [
            {"proje": "corecore web", "kimlik": "CW-P7", "bitti": self.an.isoformat()}
        ]
        olaylar = taskx.bitis_olaylari({}, arsiv)
        self.assertEqual(hiz.olc(self.db, self.an, olaylar, 652)["son_saat"], 1)
        acik = {"corecore-web": {"CW-P7": {"durum": "Todo"}}}
        self.assertEqual(taskx.bitis_olaylari(acik, arsiv), [])

    def test_ortak_okuma_ve_yenileme(self):
        with patch.object(taskx, "plane_govdesi", side_effect=["a", "b"]) as oku:
            sayfa = taskx.Sayfa()
            self.assertEqual(sayfa.al(), "a")
            self.assertEqual(sayfa.al(), "a")
            self.assertEqual(sayfa.al(yenile=True), "b")
            self.assertEqual(oku.call_count, 2)

    def test_okuma_sirasinda_bildirim(self):
        sayfa = taskx.Sayfa()
        basladi, devam, bekliyor = Event(), Event(), Event()
        kilit = sayfa.kilit

        class Izle:
            def __enter__(self):
                if kilit.locked():
                    bekliyor.set()
                kilit.acquire()

            def __exit__(self, *exc):
                kilit.release()

        sayfa.kilit = Izle()

        def oku(an):
            if basladi.is_set():
                return "yeni"
            basladi.set()
            self.assertTrue(devam.wait(3))
            return "eski"

        with (
            patch.object(taskx, "plane_govdesi", side_effect=oku),
            ThreadPoolExecutor(2) as havuz,
        ):
            ilk = havuz.submit(sayfa.al)
            self.assertTrue(basladi.wait(3))
            ikinci = havuz.submit(sayfa.al, True)
            self.assertTrue(bekliyor.wait(2))
            devam.set()
            self.assertEqual(ilk.result(), "eski")
            self.assertEqual(ikinci.result(), "yeni")
            self.assertEqual(sayfa.al(), "yeni")

    def test_gzip_uzlasma(self):
        html = b"TaskX" * 10000
        for kabul in ("gzip", "deflate, gzip, br", "GZip; q=0.5"):
            veri, kod = taskx.aktar(html, kabul)
            self.assertEqual(kod, "gzip")
            self.assertEqual(gzip.decompress(veri), html)
            self.assertLess(len(veri), len(html))
        for kabul in ("", "br", "xgzip", "gzip;q=0.00", "gzip; q=0, br"):
            self.assertEqual(taskx.aktar(html, kabul), (html, None))
