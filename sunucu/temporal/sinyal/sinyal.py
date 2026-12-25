"""Plane webhook receiver that wakes the Plane queues.

Plane sends an event when a task is created or changed. The receiver checks
Plane's signature and sends the "yenile" signal to the queue workflows of that
project. The queue then looks at Plane once.

There is no timer and no polling. The receiver only reacts to Plane's request.
It never changes Plane or the queue state beyond that one signal.
"""

import asyncio
import hashlib
import hmac
import json
import logging
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOGGER = logging.getLogger("sinyal")

# Plane's issue payload is a few kilobytes. A larger body is not a Plane event.
EN_BUYUK_GOVDE = 1024 * 1024
OLAYLAR = {"issue"}
# Plane v1.5.2 sends the activity verb ("created", "updated", "deleted").
# The short forms are kept for other Plane versions. A deletion never wakes a queue.
EYLEMLER = {"created", "updated", "create", "update"}
SINYAL = "yenile"
BEKLEME_SN = 10


def imza_dogru(sir, govde, gelen):
    """Plane signs the raw body with HMAC-SHA256 and sends the hex digest."""
    if not sir or not gelen:
        return False
    beklenen = hmac.new(sir.encode("utf-8"), govde, hashlib.sha256).hexdigest()
    return hmac.compare_digest(beklenen, gelen.strip().lower())


def hedefleri_oku(metin):
    """Targets are a JSON list of {proje_kimligi, adres, akis}."""
    hedefler = json.loads(metin)
    if not isinstance(hedefler, list) or not hedefler:
        raise ValueError("En az bir hedef gerekli.")
    for h in hedefler:
        if not isinstance(h, dict) or not all(isinstance(h.get(k), str) and h[k] for k in ("proje_kimligi", "adres", "akis")):
            raise ValueError("Her hedefte proje_kimligi, adres ve akis gerekli.")
    return hedefler


def _proje(veri):
    data = veri.get("data") or {}
    proje = data.get("project") or data.get("project_id")
    if isinstance(proje, dict):
        proje = proje.get("id")
    return str(proje) if proje else None


def hedefleri_sec(veri, hedefler):
    """Only a created or changed task of a known project wakes its queues."""
    if veri.get("event") not in OLAYLAR or veri.get("action") not in EYLEMLER:
        return []
    proje = _proje(veri)
    return [h for h in hedefler if h["proje_kimligi"] == proje]


def sunucu_kur(adres, sir, hedefler, gonder):
    """HTTP server for POST /plane. `gonder(hedef)` sends one signal."""

    class Isleyici(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            LOGGER.info("%s %s", self.address_string(), fmt % args)

        def _bitir(self, kod):
            self.send_response(kod)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            self._bitir(404)

        def do_POST(self):
            if self.path != "/plane":
                self._bitir(404)
                return
            try:
                uzunluk = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._bitir(400)
                return
            if uzunluk > EN_BUYUK_GOVDE:
                self._bitir(413)
                return
            govde = self.rfile.read(uzunluk)
            if not imza_dogru(sir, govde, self.headers.get("X-Plane-Signature", "")):
                LOGGER.warning("İmzası tutmayan istek reddedildi.")
                self._bitir(401)
                return
            try:
                veri = json.loads(govde)
            except ValueError:
                self._bitir(400)
                return
            for hedef in hedefleri_sec(veri, hedefler):
                try:
                    gonder(hedef)
                    LOGGER.info("%s sinyali gitti: %s %s", SINYAL, hedef["adres"], hedef["akis"])
                except Exception as hata:  # noqa: BLE001 - a stopped queue must not fail the webhook
                    LOGGER.warning("%s sinyali gitmedi: %s %s: %s", SINYAL, hedef["adres"], hedef["akis"], hata)
            self._bitir(204)

    return ThreadingHTTPServer(adres, Isleyici)


class TemporalGonderici:
    """Keeps one client per Temporal address on a private event loop."""

    def __init__(self, namespace):
        self.namespace = namespace
        self.dongu = asyncio.new_event_loop()
        threading.Thread(target=self.dongu.run_forever, daemon=True).start()
        self.istemciler = {}

    async def _gonder(self, adres, akis):
        from temporalio.client import Client

        if adres not in self.istemciler:
            self.istemciler[adres] = await Client.connect(adres, namespace=self.namespace)
        await self.istemciler[adres].get_workflow_handle(akis).signal(SINYAL)

    def __call__(self, hedef):
        is_ = asyncio.run_coroutine_threadsafe(self._gonder(hedef["adres"], hedef["akis"]), self.dongu)
        is_.result(timeout=BEKLEME_SN)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    with open(os.environ["TQ_SINYAL_SIR"], encoding="utf-8") as f:
        sir = f.read().strip()
    if not sir:
        raise SystemExit("İmza sırrı boş.")
    hedefler = hedefleri_oku(os.environ["TQ_SINYAL_HEDEFLER"])
    gonder = TemporalGonderici(os.environ.get("TQ_NAMESPACE", "agentix"))
    sunucu = sunucu_kur(("0.0.0.0", 8080), sir, hedefler, gonder)
    LOGGER.info("Alıcı dinliyor. Hedef sayısı: %d", len(hedefler))
    sunucu.serve_forever()


if __name__ == "__main__":
    main()
