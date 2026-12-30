"""End-of-day Plane balances. Dates are local to Türkiye."""

import json
import os
import re
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "taskx"))

import hareket

import taskx


class Gorunum(unittest.TestCase):
    def test_motion_tokens_and_keyboard_indicator(self):
        css = taskx.GORUNUM_CSS
        self.assertRegex(taskx.CSS, r"--egri:\s*cubic-bezier\(\.65, 0, \.35, 1\)")
        self.assertRegex(taskx.CSS, r"--sure-cekme:\s*[1-9]\d*ms")
        self.assertIn("--gx-hareket: var(--sure-cekme) var(--egri)", css)
        self.assertRegex(
            css, r"prefers-reduced-motion: reduce\)[^{]*\{[^}]*--gx-hareket: 1ms"
        )
        transitions = re.findall(r"\btransition(?:-[\w-]+)?\s*:\s*([^;}]+)", css)
        self.assertTrue(transitions)
        for transition in transitions:
            for item in transition.split(","):
                self.assertTrue(item.strip().endswith("var(--gx-hareket)"), item)
        self.assertRegex(
            css,
            r"\[data-klavye\][^{]*:focus-visible\s*\{\s*box-shadow: inset 0 calc\(-1",
        )
        self.assertRegex(
            css, r"forced-colors: active\)[^{]*\{[^}]*outline: 2px solid CanvasText"
        )
        outlines = re.findall(r"\boutline\s*:\s*([^;}]+)", css)
        self.assertEqual([x for x in outlines if x != "none"], ["2px solid CanvasText"])


class Gunler(unittest.TestCase):
    def test_late_reopen_keeps_previous_done_days_and_closes_again(self):
        a = "2026-12-23"
        b = "2026-12-24"
        c = "2026-12-25"
        d = "2026-12-26"
        events = [[b, "Done"], [c, "Todo"], [d, "Done"]]
        data = hareket.donemler(a, "Todo", events)
        self.assertEqual(data["araliklar"], [[a, b], [c, d]])
        self.assertEqual(data["biten"], [b, d])
        self.assertEqual(data["acilan"], [c])
        self.assertTrue(data["kapali"])

    def test_daily_counts_are_distinct_and_use_the_last_state(self):
        a, b = "2026-12-23", "2026-12-24"
        data = hareket.donemler(
            a, "Backlog", [[a, "Done"], [a, "Todo"], [a, "Done"], [b, "Todo"]]
        )
        self.assertEqual(data["araliklar"], [[b, None]])
        self.assertEqual(data["biten"], [a])
        self.assertEqual(data["acilan"], [a, b])
        self.assertFalse(data["kapali"])

    def test_cancelled_is_not_a_completion(self):
        a, b = "2026-12-23", "2026-12-24"
        data = hareket.donemler(a, "Todo", [[b, "Cancelled"]])
        self.assertEqual(data["iptal"], [b])
        self.assertEqual(data["araliklar"], [[a, b]])
        self.assertEqual(data["biten"], [])

    def test_created_closed_and_archived(self):
        a = "2026-12-23"
        data = hareket.donemler(a, "Done", [])
        self.assertEqual(data["biten"], [a])
        self.assertEqual(data["araliklar"], [])

    def test_freshness_and_read_failure(self):
        now = datetime.fromisoformat("2026-12-30T15:00:00+03:00")
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder, "test.json")
            for bad in ["", "{}", "null", '{"an":"hatalı","isler":[]}']:
                src.write_text(bad)
                self.assertIsNone(hareket.oku(src, now))
            src.write_text('{"an":"2026-12-30T14:00:00+03:00","isler":[{}]}')
            self.assertIsNone(hareket.oku(src, now))


class Kayit(unittest.TestCase):
    def setUp(self):
        self.now = datetime.fromisoformat("2026-12-30T03:05:00+03:00")
        self.row = {
            "kimlik": "ID-P62",
            "eklenen": "2026-12-29",
            "arsiv": False,
            "ilk": "Todo",
            "durum": "Done",
            "gecis": [["2026-12-30", "Done"]],
            "yayin": "IP-S2",
        }
        self.data = {"an": "2026-12-30T00:01:00+03:00", "isler": [self.row]}
        self.ozet = taskx.ilerleme_topla(
            [],
            {
                "idpass": {
                    code: {"yayin": "IP-S2", "durum": "Done", "baslik": "Başlık"}
                    for code in ["ID-P62", "ID-P63"]
                }
            },
            {},
            {},
        )

    def test_official_completion_without_activity(self):
        self.row.update(ilk="Done", gecis=[], bitti="2026-12-30")
        data = hareket.birlestir(self.ozet, self.data, self.now, taskx.SEVIYE_ADI)[
            "gorevler"
        ][0]
        self.assertEqual(data["araliklar"], [["2026-12-29", "2026-12-30"]])
        self.assertEqual(data["biten"], ["2026-12-30"])

    def test_only_safe_duration_fields_go_to_the_browser(self):
        p = next(p for p in self.ozet["projeler"] if p["ad"] == "idpass")
        p["yayin"][0]["sureler"] = {
            "asama": ["test"],
            "test_bekleme_sn": float("nan"),
            "kodlama_sn": 12,
            "extra": "gizli-icerik",
        }
        view = hareket.birlestir(self.ozet, self.data, self.now, taskx.SEVIYE_ADI)
        self.ozet["hareket"] = view
        page = taskx.plane_sayfa(self.ozet, self.now)
        self.assertNotIn("gizli-icerik", page)
        self.assertEqual(view["gorevler"][0]["sureler"], {"kodlama_sn": 12})
        json.dumps(view, allow_nan=False)

    def test_stale_yesterday_is_not_today(self):
        view = hareket.birlestir(
            self.ozet, self.data, self.now.replace(day=31), taskx.SEVIYE_ADI
        )
        self.assertTrue(view["eski"])
        self.assertEqual(view["bugun"], "2026-12-31")
        self.assertEqual(view["son_gun"], "2026-12-30")

    def test_cancelled_never_looks_queued(self):
        self.assertEqual(taskx.gorev_durumu("Cancelled", True, False, None), "iptal")
        item = {"durum": "Cancelled", "baslik": "A", "yayin": "IP-S2"}
        self.assertEqual(taskx._yayin_maddesi(item, None, {})["durum"], "iptal")

    def test_new_snapshot_replaces_cached_calendar(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder, "test.json")
            src.write_text("a")
            with (
                patch.dict(os.environ, TQ_HAREKET=str(src)),
                patch.object(
                    taskx, "plane_govdesi", side_effect=lambda _: src.read_text()
                ) as render,
            ):
                page = taskx.Sayfa()
                self.assertEqual(page.al(), "a")
                tmp = src.with_suffix(".tmp")
                tmp.write_text("b")
                tmp.replace(src)
                self.assertEqual(page.al(), "b")
                self.assertEqual(page.al(), "b")
                self.assertEqual(render.call_count, 2)

    def test_reject_ambiguous_or_unfinished_history(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder, "test.json")
            src.write_text(json.dumps(self.data))
            self.assertEqual(hareket.oku(src, self.now), self.data)
            for bad in [
                [self.row, self.row],
                [dict(self.row, durum="Engelli")],
                [dict(self.row, gecis=[["2026-12-28", "Done"]])],
            ]:
                src.write_text(json.dumps(dict(self.data, isler=bad)))
                self.assertIsNone(hareket.oku(src, self.now))

    def test_same_release_separate_tasks_and_stale_warning(self):
        self.data["isler"].append(dict(self.row, kimlik="ID-P63"))
        view = hareket.birlestir(self.ozet, self.data, self.now, taskx.SEVIYE_ADI)
        self.assertEqual([r["kimlik"] for r in view["gorevler"]], ["ID-P62", "ID-P63"])
        self.assertEqual(view["gorevler"][0]["yayin"], "IP-S2")
        self.assertTrue(view["eksik"])
        self.assertIn("00:01", view["uyari"])

    def test_cancelled_and_archived_are_not_queued(self):
        self.data["isler"].extend(
            [
                dict(self.row, kimlik="CC-P5", yayin="", arsiv=True),
                dict(
                    self.row,
                    kimlik="CW-P4",
                    yayin="",
                    durum="Cancelled",
                    gecis=[["2026-12-30", "Cancelled"]],
                ),
            ]
        )
        rows = hareket.birlestir(self.ozet, self.data, self.now, taskx.SEVIYE_ADI)[
            "gorevler"
        ]
        self.assertEqual([r["durum"] for r in rows], ["kabul", "ana_dal", "iptal"])
        self.assertEqual(rows[2]["biten"], [])
