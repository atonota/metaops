"""TaskX distinguishes Plane completions from the change in main-branch coverage."""

import os
import re
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "taskx"))

import taskx  # noqa: E402


class HizEkrani(unittest.TestCase):
    def setUp(self):
        self.an = datetime(2026, 12, 29, 1, 35, tzinfo=taskx.TR)
        self.ozet = {"projeler": [], "toplam": 700, "sayilar": {"ana_dal": 667}, "yuzde": 95}
        self.hiz = {
            "an": self.an.isoformat(), "baslangic": 652, "ana_dal": 667, "son_saat": 7, "son_gun": 54,
            "saatler": [
                {"an": (self.an.replace(minute=0) - timedelta(hours=i)).isoformat(), "adet": 3 if i == 1 else 2}
                for i in range(1, 25)
            ],
        }

    def sayfa(self):
        return taskx.plane_sayfa(dict(self.ozet, hiz=self.hiz), self.an + timedelta(minutes=2))

    def test_main_change_and_rolling_windows_precede_hourly_detail(self):
        page = self.sayfa()
        summary = page.split("<details", 1)[0]
        self.assertIn("Başlangıçta 652 görevin kodu ana daldaydı.", summary)
        self.assertIn("15 artarak 667 oldu.", summary)
        self.assertIn("Plane’de biten görevler", summary)
        self.assertIn("<dt>Son 60 dakika</dt><dd>7 görev</dd>", summary)
        self.assertIn("<dt>Son 24 saat</dt><dd>54 görev</dd>", summary)
        self.assertIn("<dt>Son 24 saatte saatlik ortalama</dt><dd>2,25 görev</dd>", summary)
        self.assertIn("29 Aralık 2026 Salı, 01:35", summary)
        self.assertIn("Türkiye saati", summary)
        self.assertLess(page.index("Plane’de biten görevler"), page.index('<div class="gruplar">'))

    def test_history_groups_complete_hours_by_local_date_newest_first(self):
        page = self.sayfa()
        history = re.search(r'<details class="hiz-gecmisi">(.*?)</details>', page, re.S).group(1)
        self.assertIn('<summary><span class="odak-ad">Saatlik geçmiş</span>', history)
        self.assertIn("29 Aralık 2026 Salı", history)
        self.assertIn("28 Aralık 2026 Pazartesi", history)
        self.assertEqual(re.findall(r'<time datetime="([^"]+)"', history), [s["an"] for s in self.hiz["saatler"]])
        self.assertIn("00:00</time> ile 01:00 arası</dt><dd>3 görev</dd>", history)
        self.assertIn("23:00</time> ile 00:00 arası</dt><dd>2 görev</dd>", history)

    def test_history_focus_has_no_fill_and_keeps_forced_colors_outline(self):
        self.assertNotRegex(taskx.CSS, r"\[data-klavye\] summary:focus-visible[, ]+[^{]*\{[^}]*--odak-zemin")
        self.assertIn(":where(details:not(.hiz-gecmisi)) > summary:focus-visible", taskx.CSS)
        self.assertRegex(taskx.CSS, r"@media \(forced-colors: active\) \{[^{]*\[data-klavye\] summary:focus-visible"
                                    r"[^{]*\{[^}]*outline: 2px solid CanvasText")

    def test_history_uses_keyboard_focus_and_shared_motion_rules(self):
        page = self.sayfa()
        control = re.search(r'<details class="hiz-gecmisi">(<summary>.*?</summary>)', page, re.S).group(1)
        self.assertIn('class="odak-ad"', control)
        self.assertIn('class="ok"', control)
        self.assertRegex(taskx.CSS, r"\[data-klavye\] summary:focus-visible \.odak-ad \{[^}]*underline")
        self.assertRegex(taskx.CSS, r"\.hiz-gecmisi > summary \{[^}]*min-height: var\(--boy-dokunma\)")
        self.assertRegex(taskx.CSS, r"\.hiz-gecmisi > summary \{[^}]*transition: color var\(--sure-cekme\) var\(--egri\)")
        self.assertRegex(taskx.CSS, r"summary \.ok \{[^}]*transition: transform var\(--sure-grafik\) var\(--egri\)")
        self.assertIn("details[open] > summary .ok", taskx.CSS)
        self.assertIn("details[open]", taskx.YENILEME_JS)
        reduced = taskx.CSS.split("@media (prefers-reduced-motion: reduce) {")[1:]
        self.assertTrue(any(".hiz-gecmisi > summary { transition-duration: 1ms; }" in part.split("\n}")[0]
                            for part in reduced))

    def test_negative_or_unchanged_difference_and_low_hourly_rates(self):
        self.hiz.update(ana_dal=645, son_gun=1, son_saat=0, saatler=[])
        self.ozet["sayilar"]["ana_dal"] = 645
        page = self.sayfa()
        self.assertIn("7 azalarak 645 oldu.", page)
        self.assertIn("0,04 görev", page)
        self.assertIn("Saatlik geçmiş yok.", page)
        self.hiz.update(ana_dal=652, son_gun=0)
        self.ozet["sayilar"]["ana_dal"] = 652
        page = self.sayfa()
        self.assertIn("Bu sayı değişmedi.", page)
        self.assertIn("<dt>Son 60 dakika</dt><dd>0 görev</dd>", page)
        self.assertIn("<dt>Son 24 saatte saatlik ortalama</dt><dd>0 görev</dd>", page)

    def test_failed_read_labels_last_success_and_uses_its_own_time(self):
        self.assertNotIn("Son başarılı ölçüm gösteriliyor.", self.sayfa())
        self.hiz["eski"] = True
        page = self.sayfa()
        notice = re.search(r'<p role="status">(.*?)</p>', page, re.S).group(1)
        self.assertIn("TaskX bu kez ölçüm alamadı.", notice)
        self.assertIn("Son başarılı ölçüm gösteriliyor.", notice)
        self.assertIn('<time datetime="2026-12-29T01:35:00+03:00">29 Aralık 2026 Salı, 01:35</time>', notice)
        self.assertLess(page.index(notice), page.index("Plane’de biten görevler"))
        self.assertIn("<dt>Son 60 dakika</dt><dd>7 görev</dd>", page)
        self.assertIn("Saatlik geçmiş", page)

    def test_absent_key_keeps_old_page_and_missing_measurement_never_means_zero(self):
        self.assertNotIn("Plane’de biten görevler", taskx.plane_sayfa(self.ozet, self.an))
        self.hiz = None
        for total in (700, 0):
            self.ozet["toplam"] = total
            page = self.sayfa()
            self.assertIn('role="status">TaskX bu kez ölçüm alamadı.</p>', page)
            self.assertNotIn("Henüz ölçüm yok.", page)
            self.assertNotIn("Son başarılı ölçüm gösteriliyor.", page)
            self.assertNotIn("Son 60 dakika", page)
            self.assertNotIn("Saatlik geçmiş", page)
