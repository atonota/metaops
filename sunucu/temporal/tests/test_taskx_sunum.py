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
    def test_overview_separates_time_windows_from_code_statuses(self):
        summary = {
            "projeler": [],
            "hareket": {},
            "toplam": 10,
            "sayilar": {"ana_dal": 6, "sirada": 2, "engelli": 1, "iptal": 1},
            "yuzde": 60,
            "hiz": {
                "an": "2026-12-30T14:00:00+03:00",
                "baslangic": 4,
                "ana_dal": 6,
                "son_saat": 3,
                "son_gun": 8,
                "saatler": [{"an": "2026-12-30T13:00:00+03:00", "adet": 3}],
            },
        }
        content = taskx._toplam_karti(summary)
        speed, code = content.split('<section class="ilerleme toplam"')
        self.assertIn("Plane’de biten görevler", speed)
        self.assertIn("3 görev", speed)
        self.assertIn("<h3>30 Aralık 2026 Çarşamba</h3>", speed)
        self.assertNotIn("<h4>", speed)
        legacy = taskx._saatlik_gecmis(summary["hiz"]["saatler"])
        self.assertIn("<h4>30 Aralık 2026 Çarşamba</h4>", legacy)
        self.assertNotIn("Başlangıçta", speed)
        self.assertIn("Başlangıçta 4 görevin kodu ana daldaydı.", code)
        self.assertNotIn("Son 60 dakika", code)
        before_groups = code.split('class="gruplar"', 1)[0]
        self.assertIn("PR, kodu ana dala ekleme isteğidir.", before_groups)
        self.assertIn("idpass için yayına hazırlık", before_groups)
        self.assertEqual(code.count('class="grup"'), 4)
        self.assertIn('data-grup="iptal"', code)
        del summary["hiz"]
        content = taskx._toplam_karti(summary)
        self.assertNotIn("Plane’de biten görevler", content)
        self.assertIn("Kodun ana dala geçişi", content)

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
            self.assertRegex(taskx.GENIS_YOL, r"^/static/wide-[0-9a-f]{16}\.css$")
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
                self.assertEqual(page.getheader("Referrer-Policy"), "no-referrer")
                self.assertIn("noindex", page.getheader("X-Robots-Tag"))
                self.assertIn('href="/?view=overview&amp;format=basic"', html)
                self.assertIn('href="/?view=queues&amp;format=basic"', html)
                self.assertNotIn('href="/?gorunum=', html)
                self.assertEqual(read("/?view=list&status=blocked")[1], html)
                self.assertEqual(read("/?view=overview")[1], html)
                url = json.loads(
                    re.search(r'id="gx-veri">(.+?)</script>', html, re.DOTALL)[1]
                )["bolumler"]["genel"]
                api, body = read(url)
                self.assertRegex(
                    url, r"^/sections/overview\.json\?version=[a-f0-9]{32}$"
                )
                version = url.split("=")[1]
                self.assertEqual(read(f"/bolum/{version}/genel.json")[1], body)
                read(url + "&extra=1", 404)
                read(url.replace("overview", "other"), 404)
                self.assertIn("application/json", api.getheader("Content-Type"))
                self.assertEqual(api.getheader("Cache-Control"), "no-store")
                self.assertIn(name, json.loads(body)["gx-toplam"])
                basic, content = read("/?view=overview&format=basic")
                self.assertEqual(read("/?format=basic&view=overview")[1], content)
                self.assertEqual(
                    read("/?view=overview&format=basic&product=example")[1], content
                )
                self.assertEqual(read("/?gorunum=genel")[1], content)
                self.assertEqual(
                    read("/?product=example&format=basic&view=queues")[1],
                    read("/?gorunum=kuyruk")[1],
                )
                self.assertEqual(read("/?view=list&format=basic")[1], html)
                self.assertEqual(
                    read("/?view=queues&format=basic")[1], read("/?gorunum=kuyruk")[1]
                )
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
        self.assertNotIn('<link rel="stylesheet" href="/static/wide', page)
        self.assertIn("connect-src 'self'", taskx.CSP)
        data = json.loads(re.search(r'id="gx-veri">(.+?)</script>', page, re.DOTALL)[1])
        urls = data["bolumler"]
        self.assertEqual(data["pivotJs"], taskx.PIVOT_JS_YOL)
        self.assertEqual(data["pivotCss"], taskx.PIVOT_CSS_YOL)
        self.assertIn('<div id="gx-pivot" hidden></div>', page)
        self.assertNotIn('<script src="/static/pivot-', page)
        self.assertNotIn('<link rel="stylesheet" href="/static/pivot-', page)
        self.assertEqual(set(urls), {"genel", "kuyruk"})
        self.assertRegex(
            urls["kuyruk"], r"^/sections/queues\.json\?version=[a-f0-9]{32}$"
        )
        info = json.loads(taskx.BOLUMLER.oku(urls["genel"]))
        self.assertEqual(set(info), {"gx-toplam", "gx-urunler"})
        self.assertIn("Yalnız toplam", info["gx-toplam"])
        other = json.loads(taskx.BOLUMLER.oku(urls["kuyruk"]))
        self.assertIn("Yalnız kuyruk", other["gx-kuyruk"])
        self.assertNotIn("Yalnız toplam", other["gx-kuyruk"])
        self.assertIsNone(taskx.BOLUMLER.oku(urls["genel"] + "/extra"))
        self.assertIsNone(taskx.BOLUMLER.oku("/bolum/../taskx.py"))

    def test_idle_accounts_and_queues_remain_valid_link_targets(self):
        now = datetime.fromisoformat("2026-12-30T14:00:00+03:00")
        summary = taskx.ilerleme_topla([], {}, {}, {})
        summary["hareket"] = {"bugun": "2026-12-30", "gorevler": []}
        project = summary["projeler"][0]
        project["kuyruk"] = {
            "sunucular": [
                {"durum": {"hesaplar": ["01", "codex-02"]}},
                {"durum": {"hesaplar": ["01"]}},
            ]
        }
        with patch.object(taskx, "_kuyruk_bolumu", return_value=""):
            page = taskx.plane_sayfa(summary, now)
        data = json.loads(re.search(r'id="gx-veri">(.+?)</script>', page, re.DOTALL)[1])
        options = data["filterOptions"]
        self.assertEqual(options["account"], ["Claude 01", "Codex 02"])
        for number in [1, 2]:
            self.assertIn(f"{project['ad']} Kuyruk {number}", options["queue"])

    def test_sections_are_pinned_to_their_page_and_bounded(self):
        parts = taskx.Bolumler(sinir=2)
        old = parts.sakla({"genel": {"gx-toplam": "önce"}})
        current = parts.sakla({"genel": {"gx-toplam": "şimdi"}})
        self.assertNotEqual(old, current)
        self.assertEqual(json.loads(parts.oku(old["genel"]))["gx-toplam"], "önce")
        parts.sakla({"genel": {"gx-toplam": "sonra"}})
        self.assertIsNone(parts.oku(old["genel"]))
        self.assertEqual(json.loads(parts.oku(current["genel"]))["gx-toplam"], "şimdi")
