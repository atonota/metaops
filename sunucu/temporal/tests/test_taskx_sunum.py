"""The initial TaskX document must not carry other views' heavy markup."""

import gzip
import json
import os
import re
import sys
import threading
import unittest
from datetime import datetime
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "taskx"))
import taskx


class Dagitim(unittest.TestCase):
    def test_task_controls_do_not_draw_a_decorative_side_stripe(self):
        css = taskx.GORUNUM_CSS + taskx.GENIS_CSS.decode()
        for selector, styles in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if ".gx-kayit" in selector or ".gx-tablo tbody tr" in selector:
                self.assertNotRegex(styles, r"border-(left|inline-start)(-width)?\s*:")
                self.assertNotRegex(styles, r"inset\s+(?!0\s)\S+\s+0\b")

    def test_card_and_dialog_share_motion_and_layout_contract(self):
        css = taskx.GORUNUM_CSS + taskx.GENIS_CSS.decode()
        self.assertIn("grid-auto-rows: 1fr", css)
        self.assertIn(".gx-kayit:hover", css)
        self.assertIn("dialog.showModal()", taskx.GORUNUM_JS)
        self.assertIn("opener.focus(", taskx.GORUNUM_JS)
        self.assertIn("opacity var(--gx-hareket), transform var(--gx-hareket)", css)
        self.assertIn("repeat(6, minmax(var(--boy-dokunma), 1fr))", css)
        self.assertIn('role="tablist"', taskx.GORUNUM_JS)
        self.assertIn('title="${name}">${icon(key)}</button>', taskx.GORUNUM_JS)

    def test_adaptive_routes_and_script_free_links(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), taskx.Isleyici)
        self.addCleanup(server.server_close)
        worker = threading.Thread(
            target=server.serve_forever, args=(0.01,), daemon=True
        )
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)

        def read(path, expected=200):
            con = HTTPConnection(*server.server_address, timeout=3)
            try:
                con.request("GET", path, headers={"Accept-Encoding": "gzip"})
                response = con.getresponse()
                body = response.read()
                self.assertEqual(response.status, expected)
                self.assertEqual(
                    response.getheader("X-Content-Type-Options"), "nosniff"
                )
                if expected == 200:
                    self.assertEqual(response.getheader("Content-Encoding"), "gzip")
                    self.assertEqual(response.getheader("Vary"), "Accept-Encoding")
                    body = gzip.decompress(body)
                return response, body.decode()
            finally:
                con.close()

        store = taskx.Bolumler(sinir=1)
        now = datetime.fromisoformat("2026-12-30T14:00:00+03:00")
        with (
            patch.object(taskx, "BOLUMLER", store),
            patch.dict(os.environ, TQ_KUYRUKLAR="[]", TQ_HIZ_DB="test"),
            patch.object(taskx._SAYFA, "al") as current,
        ):
            css, content = read(taskx.GENIS_YOL)
            self.assertEqual(css.getheader("Content-Type"), "text/css; charset=utf-8")
            self.assertIn("immutable", css.getheader("Cache-Control"))
            self.assertEqual(content.encode(), taskx.GENIS_CSS)
            read("/static/genis-eski.css", 404)
            for url, mime in (
                (taskx.PIVOT_JS_YOL, "text/javascript"),
                (taskx.PIVOT_CSS_YOL, "text/css"),
            ):
                response, body = read(url)
                self.assertEqual(
                    response.getheader("Content-Type"), mime + "; charset=utf-8"
                )
                self.assertIn("immutable", response.getheader("Cache-Control"))
                self.assertTrue(body.strip())
                self.assertNotIn(body, taskx.GORUNUM_JS + taskx.GORUNUM_CSS)
            read("/static/pivot-eski.js", 404)
            read("/static/pivot-eski.css", 404)
            for name in ("Birinci", "İkinci"):
                summary = taskx.ilerleme_topla([], {}, {}, {})
                summary.update(
                    hareket={"bugun": "2026-12-30", "gorevler": []},
                    hatalar=["Kayıt eski"],
                )
                with patch.object(taskx, "_toplam_karti", return_value=name):
                    current.return_value = taskx.plane_sayfa(summary, now)
                page, html = read("/")
                self.assertIn("no-store", page.getheader("Cache-Control"))
                self.assertIn('href="/?gorunum=genel"', html)
                url = json.loads(
                    re.search(r'id="gx-veri">(.+?)</script>', html, re.DOTALL)[1]
                )["bolumler"]["genel"]
                api, body = read(url)
                self.assertIn("application/json", api.getheader("Content-Type"))
                self.assertEqual(api.getheader("Cache-Control"), "no-store")
                self.assertIn(name, json.loads(body)["gx-toplam"])
                basic, content = read("/?gorunum=genel")
                self.assertIn("text/html", basic.getheader("Content-Type"))
                self.assertIn(name, content)
                self.assertIn("Kayıt eski", content)
                self.assertIn("14:00", content)
                self.assertIn("Takvime dön", content)
                if name == "Birinci":
                    before = url
                else:
                    read(before, 404)

    def test_initial_mobile_document_defers_private_sections(self):
        now = datetime.fromisoformat("2026-12-30T14:00:00+03:00")
        summary = taskx.ilerleme_topla([], {}, {}, {})
        summary["hareket"] = {
            "bugun": "2026-12-30",
            "gorevler": [],
            "olcum": now.isoformat(),
        }
        with (
            patch.object(taskx, "_toplam_karti", return_value="<p>Yalnız toplam</p>"),
            patch.object(taskx, "_kuyruk_bolumu", return_value="<p>Yalnız kuyruk</p>"),
        ):
            page = taskx.plane_sayfa(summary, now)
        self.assertNotIn("Yalnız toplam", page)
        self.assertNotIn("Yalnız kuyruk", page)
        self.assertNotIn(taskx.LISTE_JS, page)
        self.assertNotIn('<link rel="stylesheet" href="/static/genis', page)
        self.assertIn("connect-src 'self'", taskx.CSP)
        data = json.loads(re.search(r'id="gx-veri">(.+?)</script>', page, re.DOTALL)[1])
        urls = data["bolumler"]
        self.assertEqual(data["pivotJs"], taskx.PIVOT_JS_YOL)
        self.assertEqual(data["pivotCss"], taskx.PIVOT_CSS_YOL)
        self.assertIn('<div id="gx-pivot" hidden></div>', page)
        self.assertNotIn('<script src="/static/pivot-', page)
        self.assertNotIn('<link rel="stylesheet" href="/static/pivot-', page)
        self.assertEqual(set(urls), {"genel", "kuyruk"})
        info = json.loads(taskx.BOLUMLER.oku(urls["genel"]))
        self.assertEqual(set(info), {"gx-toplam", "gx-urunler"})
        self.assertIn("Yalnız toplam", info["gx-toplam"])
        other = json.loads(taskx.BOLUMLER.oku(urls["kuyruk"]))
        self.assertIn("Yalnız kuyruk", other["gx-kuyruk"])
        self.assertNotIn("Yalnız toplam", other["gx-kuyruk"])
        self.assertIsNone(taskx.BOLUMLER.oku(urls["genel"] + "/extra"))
        self.assertIsNone(taskx.BOLUMLER.oku("/bolum/../taskx.py"))

    def test_sections_are_pinned_to_their_page_and_bounded(self):
        parts = taskx.Bolumler(sinir=2)
        old = parts.sakla({"genel": {"gx-toplam": "önce"}})
        current = parts.sakla({"genel": {"gx-toplam": "şimdi"}})
        self.assertNotEqual(old, current)
        self.assertEqual(json.loads(parts.oku(old["genel"]))["gx-toplam"], "önce")
        parts.sakla({"genel": {"gx-toplam": "sonra"}})
        self.assertIsNone(parts.oku(old["genel"]))
        self.assertEqual(json.loads(parts.oku(current["genel"]))["gx-toplam"], "şimdi")
