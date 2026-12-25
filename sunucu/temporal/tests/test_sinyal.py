"""Tests for the Plane webhook receiver that wakes the queues.

The receiver checks Plane's signature and sends the "yenile" signal. The
Temporal client is a fake, so no server is needed.
"""

import hashlib
import hmac
import http.client
import json
import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sinyal"))

import sinyal  # noqa: E402

SIR = "deneme-siri"
PROJE = "11111111-1111-1111-1111-111111111111"
HEDEFLER = [
    {"proje_kimligi": PROJE, "adres": "temporal:7233", "akis": "agentix-plane-corecore"},
    {"proje_kimligi": PROJE, "adres": "100.83.49.20:7234", "akis": "agentix-plane-corecore"},
]


def govde(event="issue", action="updated", proje=PROJE):
    # Plane v1.5.2 sends the verb of the issue activity: "created", "updated" or "deleted".
    return json.dumps({"event": event, "action": action, "data": {"id": "x", "project": proje}}).encode()


def imza(veri, sir=SIR):
    return hmac.new(sir.encode(), veri, hashlib.sha256).hexdigest()


class KararTest(unittest.TestCase):
    def test_dogru_imza_kabul_edilir(self):
        veri = govde()
        self.assertTrue(sinyal.imza_dogru(SIR, veri, imza(veri)))

    def test_yanlis_imza_reddedilir(self):
        veri = govde()
        self.assertFalse(sinyal.imza_dogru(SIR, veri, imza(veri, "baska")))
        self.assertFalse(sinyal.imza_dogru(SIR, veri, ""))
        self.assertFalse(sinyal.imza_dogru("", veri, imza(veri, "")))

    def test_gorev_olayi_iki_kuyrugu_secer(self):
        self.assertEqual(sinyal.hedefleri_sec(json.loads(govde()), HEDEFLER), HEDEFLER)
        self.assertEqual(sinyal.hedefleri_sec(json.loads(govde(action="created")), HEDEFLER), HEDEFLER)

    def test_baska_olay_ve_proje_kuyrugu_uyandirmaz(self):
        self.assertEqual(sinyal.hedefleri_sec(json.loads(govde(event="cycle")), HEDEFLER), [])
        self.assertEqual(sinyal.hedefleri_sec(json.loads(govde(action="deleted")), HEDEFLER), [])
        self.assertEqual(sinyal.hedefleri_sec(json.loads(govde(proje="22222222-2222-2222-2222-222222222222")), HEDEFLER), [])

    def test_hedef_listesi_bozuksa_baslamaz(self):
        with self.assertRaises(ValueError):
            sinyal.hedefleri_oku('[{"adres": "temporal:7233"}]')
        with self.assertRaises(ValueError):
            sinyal.hedefleri_oku("[]")


class SunucuTest(unittest.TestCase):
    def setUp(self):
        self.gonderilen = []
        self.hata = None

        def gonder(hedef):
            if self.hata:
                raise self.hata
            self.gonderilen.append((hedef["adres"], hedef["akis"]))

        self.sunucu = sinyal.sunucu_kur(("127.0.0.1", 0), SIR, HEDEFLER, gonder)
        threading.Thread(target=self.sunucu.serve_forever, daemon=True).start()
        self.port = self.sunucu.server_address[1]

    def tearDown(self):
        self.sunucu.shutdown()
        self.sunucu.server_close()

    def istek(self, veri, imza_degeri=None, yol="/plane", yontem="POST"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        basliklar = {"Content-Type": "application/json"}
        if imza_degeri is not None:
            basliklar["X-Plane-Signature"] = imza_degeri
        c.request(yontem, yol, body=veri, headers=basliklar)
        r = c.getresponse()
        r.read()
        c.close()
        return r.status

    def test_imzali_gorev_olayi_iki_kuyruga_yenile_gonderir(self):
        veri = govde()
        self.assertEqual(self.istek(veri, imza(veri)), 204)
        self.assertEqual(self.gonderilen, [("temporal:7233", "agentix-plane-corecore"),
                                           ("100.83.49.20:7234", "agentix-plane-corecore")])

    def test_imzasiz_istek_reddedilir_ve_sinyal_gitmez(self):
        veri = govde()
        self.assertEqual(self.istek(veri), 401)
        self.assertEqual(self.istek(veri, imza(veri, "baska")), 401)
        self.assertEqual(self.gonderilen, [])

    def test_ilgisiz_olay_kabul_edilir_ama_sinyal_gitmez(self):
        veri = govde(event="module")
        self.assertEqual(self.istek(veri, imza(veri)), 204)
        self.assertEqual(self.gonderilen, [])

    def test_temporal_hatasi_plane_e_hata_dondurmez(self):
        # Plane turns a webhook off after repeated failures. A queue that is
        # down must not cost the webhook.
        self.hata = RuntimeError("workflow not found")
        veri = govde()
        self.assertEqual(self.istek(veri, imza(veri)), 204)

    def test_baska_yol_ve_yontem_bulunamaz(self):
        veri = govde()
        self.assertEqual(self.istek(veri, imza(veri), yol="/baska"), 404)
        self.assertEqual(self.istek(None, yontem="GET"), 404)

    def test_buyuk_govde_reddedilir(self):
        # The server answers from the length header and never reads the body.
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.putrequest("POST", "/plane")
        c.putheader("Content-Length", str(sinyal.EN_BUYUK_GOVDE + 1))
        c.putheader("X-Plane-Signature", "0" * 64)
        c.endheaders()
        r = c.getresponse()
        r.read()
        c.close()
        self.assertEqual(r.status, 413)
        self.assertEqual(self.gonderilen, [])


if __name__ == "__main__":
    unittest.main()
