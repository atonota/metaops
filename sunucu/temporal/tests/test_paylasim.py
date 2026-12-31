import json
import os
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "isci"))
import plane
import kilit
import plane_etkinlik
from temporalio.exceptions import ApplicationError
from test_plane import SahtePlane


class PayTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.yol = Path(tmp.name, "paylar.json")
        self.yol.write_text(json.dumps([1, 2]))
        env = patch.dict(os.environ, TQ_PLANE_PAY="1/6", TQ_KILIT=tmp.name, TQ_PAYLAR=str(self.yol))
        env.start()
        self.addCleanup(env.stop)
        self.is_ = dict(id="i", sequence_id=2, state="s-todo", name="İş", updated_at="rev")
        self.api = SahtePlane([self.is_])

    def call(self, method, path, body=None):
        if method == "GET" and path.endswith("/issues/i/"):
            return self.api.isler["i"]
        return self.api(method, path, body)

    def gorev(self):
        p = plane.Proje(self.call, "a", "p", "corecore")
        p.pay_acik = lambda pay: pay == 2
        return p.gorev_al("02")

    def reddet(self, verb, code=429):
        call = self.call
        request = plane.http_istek("https://plane.test", "test", tarama=True)

        def limit(method, path, body=None):
            if method == verb:
                self.call = call
                with patch("urllib.request.urlopen", side_effect=HTTPError(path, code, "error", {}, None)):
                    return request(method, path, body)
            return call(method, path, body)

        self.call = limit

    def test_yorum_siniri_ayrilan_gorevi_kaybetmez(self):
        self.reddet("POST")
        with self.assertLogs("plane", level="WARNING"):
            self.assertEqual(self.gorev()["plane_id"], "i")
        self.assertIsNone(self.gorev())
        self.assertEqual(len(self.api.guncellemeler), 1)
        self.assertEqual(self.api.isler["i"]["state"], "s-calisiyor")

    def test_reddedilen_durum_degisikligi_gorev_baslatmaz(self):
        self.reddet("PATCH", 403)
        with self.assertRaises(HTTPError):
            self.gorev()
        self.assertEqual(self.api.isler["i"]["state"], "s-todo")
        self.assertFalse(self.api.yorumlar)

    def test_istek_siniri_rezervasyonu_reddederse_yeniden_tara(self):
        self.reddet("PATCH")
        with self.assertRaises(plane.TaramaBekliyor):
            self.gorev()
        self.assertEqual(self.api.isler["i"]["state"], "s-todo")
        self.assertFalse(self.api.yorumlar)

    def test_ortak_sira_ayni_dakikada_tum_hakki_tuketmez(self):
        with patch("kilit.time.time", return_value=1000):
            with ThreadPoolExecutor(max_workers=8) as pool:
                delays = sorted(pool.map(lambda _: kilit.okuma_sirasi(), range(80)))
        self.assertEqual(delays[:8], [0.0] * 8)
        self.assertEqual(sum(t < 60 for t in delays), 47)
        self.assertEqual(len(set(delays[8:])), 72)
        with patch("kilit.time.time", return_value=1200):
            self.assertEqual(kilit.okuma_sirasi(), 0)

    def test_kapanis_yorumu_sinir_sonrasi_ikinci_kez_yazilmaz(self):
        self.api.isler["i"].update(sequence_id=1, state="s-bekliyor")
        call = self.call

        def limit(method, path, body=None):
            if method == "GET" and "/comments/" in path:
                author = call("GET", "/api/v1/users/me/")["id"]
                return {"results": [{"created_by": author, "comment_html": html}
                                    for _, html in self.api.yorumlar]}
            return call(method, path, body)

        self.call = limit
        self.reddet("PATCH")

        def scan():
            return plane.Proje(self.call, "a", "p", "corecore", lambda _: ["CLOSED"]).gorev_al("02")

        with self.assertRaises(plane.TaramaBekliyor):
            scan()
        self.assertEqual(len(self.api.yorumlar), 1)
        self.assertIsNone(scan())
        self.assertEqual(len(self.api.yorumlar), 1)
        self.assertEqual(self.api.isler["i"]["state"], "s-engel")

    def test_saat_geri_alininca_kuyruk_kilitlenmez(self):
        with patch("kilit.time.time", return_value=1000):
            kilit.okuma_sirasi()
        with patch("kilit.time.time", return_value=1):
            self.assertEqual(kilit.okuma_sirasi(), 0)

    def test_uzun_okuma_beklemesi_ertelenir_kilitli_dogrulama_beklemez(self):
        request = plane.http_istek("https://plane.test", "test", tarama=True)
        with patch.object(plane, "okuma_sirasi", return_value=181), patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(plane.TaramaBekliyor):
                request("GET", "/issues/?per_page=100")
            urlopen.assert_not_called()
            urlopen.return_value.__enter__.return_value.read.return_value = b"{}"
            self.assertEqual(request("GET", "/issues/i/"), {})

    def test_okuma_siniri_ertelemeye_donusur_izin_hatasi_donusmez(self):
        with (patch.dict(os.environ, TQ_PLANE_PROJE="corecore", TQ_PLANE_ANAHTAR="test",
                         TQ_PLANE_URL="https://plane.test"),
              patch.object(plane, "anahtar_oku", return_value="test"),
              patch("urllib.request.urlopen") as urlopen):
            urlopen.side_effect = HTTPError("/", 429, "limit", {}, None)
            with self.assertRaises(ApplicationError) as raised:
                plane_etkinlik.plane_gorev_al("corecore", "02")
            self.assertEqual(raised.exception.type, "PlaneScanDeferred")
            self.assertFalse(raised.exception.non_retryable)
            urlopen.side_effect = HTTPError("/", 403, "denied", {}, None)
            with self.assertRaises(HTTPError):
                plane_etkinlik.plane_gorev_al("corecore", "02")
            self.assertEqual(urlopen.call_count, 2)

    def test_baska_pay_ve_eski_bilgi(self):
        self.assertIsNone(plane.Proje(self.call, "a", "p", "corecore").gorev_al("02"))
        os.utime(self.yol, (0, 0))
        self.assertIsNone(self.gorev())
        self.yol.write_text("[1]")
        self.assertIsNone(self.gorev())
        self.yol.write_text("[1, 2]")
        self.assertEqual(self.gorev()["gorev"]["kimlik"], "CC-P2")

    def test_iki_isci_tek_kayit(self):
        barrier = threading.Barrier(2)
        def liste(*args):
            snapshot = dict(self.is_)
            barrier.wait(timeout=3)
            return [snapshot]
        with patch.object(plane.Proje, "isler", liste), ThreadPoolExecutor(2) as pool:
            jobs = list(pool.map(lambda _: self.gorev(), range(2)))
        self.assertEqual(sum(bool(x) for x in jobs), 1)
        self.assertEqual(len(self.api.guncellemeler), 1)
