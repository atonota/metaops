"""TaskX: read-only Turkish progress app for the Agentix task queue.

When metrics are enabled, observer file events refresh one shared page.
Only local aggregate counts are persisted. The page cannot change the queue.

The page works without JavaScript. With JavaScript, ECharts draws the charts.
ECharts and the Phosphor icons are served from this container; the page makes
no request to another site.
"""

import asyncio
import base64
import gzip
import hashlib
import html
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.parse
import urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python -I
import hareket as takvim_hareketi
import hiz

TR = timezone(timedelta(hours=3))  # Türkiye has no daylight saving time.
AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
GUNLER = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
GITHUB_RE = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")

DURMA_NEDENI = {
    "kota": "Bütün hesapların kotası doldu ya da girişi düştü.",
    "teslim": "Yerel kayıt gönderilemedi. Yeni iş dağıtımı durdu.",
    "ardisik_hata": "Üst üste birkaç görev hata ile bitti.",
    "elle": "Kuyruk elle duraklatıldı.",
    "plane": "Kuyruk Plane'e ulaşamadı.",
}
PR_ETIKETI = {"birlesti": "Birleşti", "acik": "Açık", "kapandi": "Kapandı", "bilinmiyor": "Bilinmiyor"}
PR_RENGI = {"birlesti": "nane", "acik": "limon", "kapandi": "gri", "bilinmiyor": "gri"}
PR_IKONU = {"birlesti": "git-merge", "acik": "git-pull-request", "kapandi": "x-circle", "bilinmiyor": "git-pull-request"}

# Result type, label, pastel colour and icon. The order is the chart order.
SONUC_TURLERI = (
    ("pr", "PR açıldı", "gok", "git-pull-request"),
    ("gereksiz", "Gerek kalmadı", "gri", "recycle"),
    ("kapsam_disi", "Kapsam dışı", "lavanta", "prohibit"),
    ("yerel", "Yerel kod", "limon", "git-pull-request"),
    ("engel", "Engelde", "seftali", "warning-circle"),
    ("hata", "Hata", "gul", "x-circle"),
)

CSS = """
@font-face { font-family: Outfit; font-style: normal; font-display: swap; font-weight: 100 900;
  src: url(/static/outfit-latin-ext.woff2) format('woff2');
  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329,
    U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0, U+2113, U+2C60-2C7F, U+A720-A7FF; }
@font-face { font-family: Outfit; font-style: normal; font-display: swap; font-weight: 100 900;
  src: url(/static/outfit-latin.woff2) format('woff2');
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329,
    U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }
:root {
  --yuzey: #f7f5f0; --yuzey-kart: #ffffff; --murekkep: #1d2433; --soluk: #4d5566; --cizgi: #e6e1d6;
  --pastel-nane: #dff3ea; --koyu-nane: #1f6b52;
  --pastel-lavanta: #ebe6f8; --koyu-lavanta: #5b4a9e;
  --pastel-seftali: #fde7da; --koyu-seftali: #9a4a1c;
  --pastel-gok: #dcebf8; --koyu-gok: #245d8f;
  --pastel-limon: #faf2cf; --koyu-limon: #6f5400;
  --pastel-gul: #f9e1e5; --koyu-gul: #9b2c3e;
  --pastel-gri: #eceae4; --koyu-gri: #4d5566;
  --pastel-erik: #f6e3f3; --koyu-erik: #a03a8f;
  --pastel-kum: #f1ede1; --koyu-kum: #8a8168;
  --odak-zemin: #fde7a6;
  --yazi: Outfit, system-ui, -apple-system, "Segoe UI", sans-serif;
  --boy-govde: max(16px, 1rem); --boy-kucuk: max(14px, 0.9375rem); --boy-alt: 1.125rem;
  --boy-baslik: 1.625rem; --boy-sayi: 1.75rem;
  /* The vw limit acts only with enlarged text on a narrow screen: the room goes to the text. */
  --bosluk-1: min(0.5rem, 2.5vw); --bosluk-2: min(1rem, 5vw); --bosluk-3: min(1.5rem, 7.5vw); --bosluk-4: min(2.5rem, 12.5vw);
  --yaricap: 16px; --yaricap-hap: 999px;
  --golge: 0 1px 2px rgba(29, 36, 51, 0.06), 0 6px 20px rgba(29, 36, 51, 0.06);
  --sure-sutun: 11rem; --hiz-sutun: 13rem; --hiz-gun: 18rem;
  --boy-ikon: 1.5rem; --boy-grafik: 260px; --boy-grafik-ilerleme: 220px;
  --boy-grafik-yazi: 14px; --boy-grafik-buyuk: 32px; --kalinlik-halka: 18px; --yaricap-cubuk: 8px;
  --zemin-ikon: rgba(255, 255, 255, 0.7); --bosluk-hap: 0.125rem 0.75rem;
  --sure-grafik: 600ms; --sure-cekme: 200ms; --sure-pencere: 280ms;
  --perde: rgba(29, 36, 51, 0.45); --boy-dokunma: 44px; --pencere-yukseklik: 88dvh; --pencere-genislik: 40rem; --egri: cubic-bezier(.65, 0, .35, 1);
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--yuzey); color: var(--murekkep); font-family: var(--yazi);
  font-size: var(--boy-govde); line-height: 1.55; }
main { max-width: 64rem; margin: 0 auto; padding: var(--bosluk-3) var(--bosluk-2) var(--bosluk-4); }
h1 { font-size: var(--boy-baslik); line-height: 1.2; margin: 0; }
h2 { font-size: var(--boy-alt); margin: var(--bosluk-4) 0 var(--bosluk-2); display: flex; align-items: center;
  gap: var(--bosluk-1); }
h3 { font-size: var(--boy-govde); margin: 0 0 var(--bosluk-1); }
p { margin: 0 0 var(--bosluk-2); }
.soluk { color: var(--soluk); font-size: var(--boy-kucuk); }
.ikon { width: var(--boy-ikon); height: var(--boy-ikon); flex: none; vertical-align: middle; }
.ust { display: flex; flex-direction: column; gap: var(--bosluk-1); margin-bottom: var(--bosluk-3); }
.zaman { display: flex; align-items: center; gap: var(--bosluk-1); }
.bant { display: flex; align-items: center; gap: var(--bosluk-2); padding: var(--bosluk-2); border-radius: var(--yaricap);
  font-weight: 600; }
.bant .ikon { width: 2rem; height: 2rem; }
.bant p { margin: 0; }
.bant .neden { font-weight: 400; }
.pastel-nane { background: var(--pastel-nane); color: var(--murekkep); }
.pastel-nane .ikon { color: var(--koyu-nane); }
.pastel-lavanta { background: var(--pastel-lavanta); }
.pastel-lavanta .ikon { color: var(--koyu-lavanta); }
.pastel-seftali { background: var(--pastel-seftali); }
.pastel-seftali .ikon { color: var(--koyu-seftali); }
.pastel-gok { background: var(--pastel-gok); }
.pastel-gok .ikon { color: var(--koyu-gok); }
.pastel-limon { background: var(--pastel-limon); }
.pastel-limon .ikon { color: var(--koyu-limon); }
.pastel-gul { background: var(--pastel-gul); }
.pastel-gul .ikon { color: var(--koyu-gul); }
.pastel-gri { background: var(--pastel-gri); }
.pastel-gri .ikon { color: var(--koyu-gri); }
.pastel-erik { background: var(--pastel-erik); }
.pastel-erik .ikon { color: var(--koyu-erik); }
.pastel-kum { background: var(--pastel-kum); }
.pastel-kum .ikon { color: var(--koyu-kum); }
.ilerleme { display: grid; gap: var(--bosluk-2); align-items: center; background: var(--yuzey-kart);
  border-radius: var(--yaricap); box-shadow: var(--golge); padding: var(--bosluk-2); margin-top: var(--bosluk-3); }
.ilerleme .grafik { height: var(--boy-grafik-ilerleme); }
.ilerleme .bd .grafik { height: var(--boy-grafik); }
.ilerleme .halka { text-align: center; }
.ilerleme .halka p, .ilerleme .bd-metin p:last-of-type { margin-bottom: 0; }
.ilerleme .bd { min-width: 0; }
.serit { display: flex; gap: 2px; height: 1.5rem; margin: var(--bosluk-2) 0; overflow: hidden; }
.serit > span { flex-basis: 0; min-width: 4px; }
.serit-nane { background: var(--koyu-nane); } .serit-lavanta { background: var(--koyu-lavanta); } .serit-seftali { background: var(--koyu-seftali); } .serit-gok { background: var(--koyu-gok); } .serit-limon { background: var(--koyu-limon); } .serit-gul { background: var(--koyu-gul); } .serit-gri { background: var(--koyu-gri); }
.serit-erik { background: var(--koyu-erik); } .serit-kum { background: var(--koyu-kum); }
.serit-bos { background: var(--pastel-gri); }
.serit > span:first-child { border-radius: var(--yaricap-cubuk) 0 0 var(--yaricap-cubuk); }
.serit > span:last-child { border-radius: 0 var(--yaricap-cubuk) var(--yaricap-cubuk) 0; }
.serit > span:only-child { border-radius: var(--yaricap-cubuk); }
.cubuk { height: 0.75rem; background: var(--pastel-gri); }
.cubuk > span { display: block; height: 100%; background: var(--koyu-nane); }
.kartlar { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(9rem, 100%), 1fr)); gap: var(--bosluk-2);
  margin: 0; padding: 0; list-style: none; }
.kart { border-radius: var(--yaricap); padding: var(--bosluk-2); display: flex; flex-direction: column;
  gap: var(--bosluk-1); }
.kart-ikon { display: inline-flex; width: 2.5rem; height: 2.5rem; align-items: center; justify-content: center;
  border-radius: var(--yaricap-hap); background: var(--zemin-ikon); }
.kart b { font-size: var(--boy-sayi); line-height: 1.1; }
.grafikler { display: grid; gap: var(--bosluk-2); grid-template-columns: 1fr; }
.panel { background: var(--yuzey-kart); border-radius: var(--yaricap); box-shadow: var(--golge);
  padding: var(--bosluk-2); min-width: 0; }
.panel .grafik { height: var(--boy-grafik); }
.grafik { overflow: hidden; }
.liste { list-style: none; margin: 0; padding: 0; background: var(--yuzey-kart); border-radius: var(--yaricap);
  box-shadow: var(--golge); }
.liste > li { padding: var(--bosluk-2); display: flex; gap: var(--bosluk-2); align-items: flex-start; }
.liste > li + li { border-top: 1px solid var(--cizgi); }
.liste .govde { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: var(--bosluk-1); }
.liste .satir { display: flex; flex-wrap: wrap; align-items: center; gap: var(--bosluk-1); }
.sureler { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, var(--sure-sutun)), 1fr));
  gap: var(--bosluk-1) var(--bosluk-2); margin: 0; }
.sureler dt { color: var(--soluk); font-size: var(--boy-kucuk); }
.sureler dd { margin: 0; font-weight: 600; font-variant-numeric: tabular-nums; overflow-wrap: break-word; }
.kimlik { font-weight: 600; }
.hap { display: inline-flex; align-items: center; gap: 0.375rem; padding: var(--bosluk-hap);
  border-radius: var(--yaricap-hap); font-size: var(--boy-kucuk); font-weight: 600; }
.hap .ikon { width: 1.125rem; height: 1.125rem; }
.neden { overflow-wrap: anywhere; color: var(--soluk); font-size: var(--boy-kucuk); }
details { background: var(--yuzey-kart); border-radius: var(--yaricap); box-shadow: var(--golge); }
details + details { margin-top: var(--bosluk-1); }
summary { cursor: pointer; padding: var(--bosluk-2); border-radius: var(--yaricap); display: flex; gap: var(--bosluk-1); align-items: flex-start;
  list-style: none; }
summary::-webkit-details-marker { display: none; }
summary .ok { margin-left: auto; transition: transform var(--sure-grafik) var(--egri); }
details[open] > summary .ok { transform: rotate(180deg); }
details .icerik { padding: 0 var(--bosluk-2) var(--bosluk-2); }
.bos { background: var(--yuzey-kart); border-radius: var(--yaricap); padding: var(--bosluk-2); box-shadow: var(--golge); }
a { color: var(--koyu-gok); text-underline-offset: 0.2em; display: inline-flex; align-items: center; gap: 0.25rem; }
a .ikon { width: 1.125rem; height: 1.125rem; }
.kart small { color: var(--soluk); font-size: var(--boy-kucuk); }
.veri { box-shadow: none; background: transparent; margin-top: var(--bosluk-1); }
.veri summary { padding: var(--bosluk-1) 0; color: var(--soluk); font-size: var(--boy-kucuk); }
.veri ul { margin: 0; padding-left: var(--bosluk-3); }
.dugme { font: inherit; font-size: var(--boy-kucuk); color: var(--murekkep); background: var(--pastel-gri); border: 0;
  border-radius: var(--yaricap-hap); padding: var(--bosluk-1) var(--bosluk-2); cursor: pointer; display: inline-flex;
  align-items: center; gap: var(--bosluk-1); min-height: 44px; }
.dugme[aria-pressed="true"] { background: var(--pastel-limon); }
a:focus, summary:focus, .dugme:focus { outline: none; }
[data-klavye] a:focus-visible, [data-klavye] :where(details:not(.hiz-gecmisi)) > summary:focus-visible,
[data-klavye] .dugme:focus-visible {
  background: var(--odak-zemin); text-decoration-thickness: 3px; }
@media (forced-colors: active) {
  [data-klavye] a:focus-visible, [data-klavye] summary:focus-visible, [data-klavye] .dugme:focus-visible,
  [data-klavye] button.kart:focus-visible {
    outline: 2px solid CanvasText; }
}
.kart-oge { display: flex; }
.kart-oge > .kart { flex: 1; }
button.kart { font: inherit; color: inherit; text-align: left; border: 0; width: 100%; cursor: pointer;
  min-height: var(--boy-dokunma); -webkit-tap-highlight-color: transparent;
  transition: box-shadow var(--sure-cekme) var(--egri), transform var(--sure-cekme) var(--egri); }
button.kart:hover { box-shadow: var(--golge); }
button.kart:active { transform: scale(0.98); }
button.kart:focus { outline: none; }
.kart .ac { display: inline-flex; align-items: center; gap: 0.25rem; margin-top: auto; color: var(--soluk);
  font-size: var(--boy-kucuk); font-weight: 600; }
.kart .ac .ikon { width: 1.125rem; height: 1.125rem; }
[data-klavye] button.kart:focus-visible { background: var(--odak-zemin); }
html:has(dialog[open]) { overflow: hidden; }
.pencere { position: fixed; inset: auto 0 0 0; margin: 0; width: 100%; max-width: 100%;
  max-height: var(--pencere-yukseklik); padding: 0; border: 0; border-radius: var(--yaricap) var(--yaricap) 0 0;
  background: var(--yuzey); color: var(--murekkep); box-shadow: var(--golge); flex-direction: column; }
.pencere[open] { display: flex; animation: pencere-ac var(--sure-pencere) var(--egri); }
.pencere.kapaniyor { animation: pencere-kapa var(--sure-pencere) var(--egri) forwards; }
.pencere[data-surukleniyor] { animation: none; }
.pencere::backdrop { background: var(--perde); }
@keyframes pencere-ac { from { transform: translateY(100%); } to { transform: none; } }
@keyframes pencere-kapa { from { transform: none; } to { transform: translateY(100%); } }
@keyframes pencere-ac-masa { from { opacity: 0; transform: scale(0.96); } to { opacity: 1; transform: none; } }
@keyframes pencere-kapa-masa { from { opacity: 1; transform: none; } to { opacity: 0; transform: scale(0.96); } }
.pencere-ust { padding: 0 var(--bosluk-2) var(--bosluk-1); touch-action: none; }
.tutamak { display: block; width: 2.5rem; height: 5px; margin: var(--bosluk-1) auto; border-radius: var(--yaricap-hap);
  background: var(--cizgi); }
.pencere-baslik { display: flex; align-items: center; gap: var(--bosluk-1); }
.pencere-baslik h2 { margin: 0; flex: 1; font-size: var(--boy-alt); }
.pencere-ust p { margin: var(--bosluk-1) 0 0; }
.kapat { min-width: var(--boy-dokunma); justify-content: center; padding: var(--bosluk-1); }
.pencere-govde { overflow-y: auto; overscroll-behavior: contain; -webkit-overflow-scrolling: touch;
  padding: var(--bosluk-1) var(--bosluk-2) calc(var(--bosluk-3) + env(safe-area-inset-bottom)); }
.pencere-govde summary { min-height: var(--boy-dokunma); }
.pencere-govde .kimlik-blok { min-width: 0; overflow-wrap: break-word; }
.pencere-govde .satir { display: flex; flex-wrap: wrap; align-items: center; gap: var(--bosluk-1); }
.cekme { position: fixed; top: max(var(--bosluk-1), env(safe-area-inset-top)); left: 50%; z-index: 10;
  display: flex; align-items: center; gap: var(--bosluk-1); padding: var(--bosluk-1) var(--bosluk-2);
  border-radius: var(--yaricap-hap); background: var(--yuzey-kart); box-shadow: var(--golge);
  font-size: var(--boy-kucuk); font-weight: 600; pointer-events: none;
  transform: translate(-50%, -160%); transition: transform var(--sure-cekme) var(--egri); }
.cekme[data-surukleniyor] { transition: none; }
.cekme .ikon { color: var(--koyu-gok); }
@media (prefers-reduced-motion: reduce) {
  .cekme { transition-duration: 1ms; }
  summary .ok { transition-duration: 1ms; }
  .pencere, .pencere[open], .pencere.kapaniyor, button.kart { animation-duration: 1ms; transition-duration: 1ms; }
}
@media (min-width: 720px) {
  .ust { flex-direction: row; align-items: flex-end; justify-content: space-between; }
  .ilerleme { grid-template-columns: 240px 1fr; }
  .ilerleme .bd-metin { grid-column: 1 / -1; }
  .grafikler { grid-template-columns: 1fr 1fr; }
  .grafikler .genis { grid-column: 1 / -1; }
  .pencere { inset: 0; margin: auto; width: min(var(--pencere-genislik), calc(100% - 4rem)); height: fit-content;
    max-height: 80vh; border-radius: var(--yaricap); }
  .pencere[open] { animation-name: pencere-ac-masa; }
  .pencere.kapaniyor { animation-name: pencere-kapa-masa; }
  .tutamak { display: none; }
  .pencere-ust { padding-top: var(--bosluk-2); touch-action: auto; }
}
"""

# Keyboard focus mode opens only with Tab or Shift+Tab and closes with a pointer.
KLAVYE_JS = """
document.addEventListener('keydown', function (e) {
  if (e.key === 'Tab') document.documentElement.setAttribute('data-klavye', '');
});
['pointerdown', 'touchstart'].forEach(function (t) {
  document.addEventListener(t, function () { document.documentElement.removeAttribute('data-klavye'); },
    { passive: true });
});
"""

# Charts read their colours and timing from the CSS tokens above.
GRAFIK_JS = """
document.addEventListener('DOMContentLoaded', function () {
  if (!window.echarts) return;
  var veri = JSON.parse(document.getElementById('grafik-verisi').textContent);
  var css = getComputedStyle(document.documentElement);
  function t(ad) { return css.getPropertyValue(ad).trim(); }
  var azHareket = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var sure = parseInt(t('--sure-grafik'), 10) || 600;
  var boy = parseInt(t('--boy-grafik-yazi'), 10) || 14;
  var halka = parseInt(t('--kalinlik-halka'), 10) || 18;
  var kose = parseInt(t('--yaricap-cubuk'), 10) || 8;
  /* 'cubicInOut' is the same curve as the --egri token: cubic-bezier(.65, 0, .35, 1). */
  var ortak = { animation: !azHareket, animationDuration: sure, animationDurationUpdate: sure,
    animationEasing: 'cubicInOut', animationEasingUpdate: 'cubicInOut',
    textStyle: { fontFamily: t('--yazi'), fontSize: boy, color: t('--murekkep') } };
  var yazi = { fontFamily: t('--yazi'), fontSize: boy, color: t('--soluk') };
  var ipucu = { textStyle: yazi, transitionDuration: azHareket ? 0 : sure / 1000,
    extraCssText: 'transition-timing-function:' + t('--egri') + ';' };
  var grafikler = [];
  function ciz(id, secenek) {
    var kutu = document.getElementById(id);
    if (!kutu) return;
    kutu.textContent = '';
    var g = echarts.init(kutu, null, { renderer: 'svg' });
    g.setOption(Object.assign({}, ortak, secenek));
    grafikler.push(g);
  }
  var yuzde = veri.ilerleme.yuzde;
  ciz('grafik-ilerleme', { series: [{ type: 'gauge', startAngle: 220, endAngle: -40, min: 0, max: 100,
    progress: { show: true, width: halka, roundCap: true, itemStyle: { color: t('--koyu-nane') } },
    axisLine: { roundCap: true, lineStyle: { width: halka, color: [[1, t('--pastel-gri')]] } },
    pointer: { show: false }, axisTick: { show: false }, splitLine: { show: false }, axisLabel: { show: false },
    anchor: { show: false }, title: { offsetCenter: [0, '28%'], fontSize: boy, color: t('--soluk') },
    detail: { valueAnimation: !azHareket, offsetCenter: [0, '-4%'], fontSize: parseInt(t('--boy-grafik-buyuk'), 10) || 32,
      fontWeight: 600,
      color: t('--murekkep'), formatter: '%{value}' },
    data: [{ value: yuzde, name: 'bakıldı' }] }] });
  var renk = function (ad) { return t('--koyu-' + ad); };
  ciz('grafik-dagilim', { tooltip: Object.assign({ trigger: 'item' }, ipucu),
    legend: { bottom: 0, textStyle: yazi, itemWidth: boy, itemHeight: boy },
    series: [{ type: 'pie', radius: ['46%', '70%'], center: ['50%', '42%'], avoidLabelOverlap: true,
      itemStyle: { borderColor: t('--yuzey-kart'), borderWidth: 3, borderRadius: kose },
      label: { show: true, formatter: '{c}', fontSize: boy, color: t('--murekkep') },
      data: veri.dagilim.map(function (x) { return { name: x.ad, value: x.deger, itemStyle: { color: renk(x.renk) } }; })
    }] });
  ciz('grafik-hesap', { grid: { left: 8, right: 40, top: 8, bottom: 8, containLabel: true },
    xAxis: { type: 'value', minInterval: 1, axisLabel: yazi, splitLine: { lineStyle: { color: t('--cizgi') } } },
    yAxis: { type: 'category', inverse: true, axisLabel: yazi, axisTick: { show: false },
      data: veri.hesaplar.map(function (x) { return x.ad; }) },
    series: [{ type: 'bar', barMaxWidth: 22, itemStyle: { color: renk('lavanta'), borderRadius: [0, kose, kose, 0] },
      label: { show: true, position: 'right', fontSize: boy, color: t('--murekkep') },
      data: veri.hesaplar.map(function (x) { return x.deger; }) }] });
  ciz('grafik-saat', { grid: { left: 8, right: 8, top: 24, bottom: 8, containLabel: true },
    tooltip: Object.assign({ trigger: 'axis' }, ipucu),
    xAxis: { type: 'category', data: veri.saatlik.saatler, axisLabel: yazi, axisTick: { show: false } },
    yAxis: { type: 'value', minInterval: 1, axisLabel: yazi, splitLine: { lineStyle: { color: t('--cizgi') } } },
    series: [{ type: 'bar', barMaxWidth: 26, itemStyle: { color: renk('gok'), borderRadius: [kose, kose, 0, 0] },
      label: { show: true, position: 'top', fontSize: boy, color: t('--murekkep'),
        formatter: function (p) { return p.value ? p.value : ''; } },
      data: veri.saatlik.degerler }] });
  var bd = veri.burndown;
  ciz('grafik-burndown', { grid: { left: 8, right: 16, top: 40, bottom: 8, containLabel: true },
    tooltip: Object.assign({ trigger: 'axis', formatter: function (ps) {
      var i = ps[0].dataIndex, s = bd.etiketler[i];
      ps.forEach(function (p) { if (p.value != null) s += '<br>' + p.seriesName + ': ' + p.value + ' görev'; });
      return s; } }, ipucu),
    legend: { top: 0, textStyle: yazi, itemWidth: 2 * boy, itemHeight: boy },
    xAxis: { type: 'category', boundaryGap: false, data: bd.saatler, axisLabel: yazi, axisTick: { show: false } },
    yAxis: { type: 'value', min: 0, minInterval: 1, axisLabel: yazi, splitLine: { lineStyle: { color: t('--cizgi') } } },
    series: [
      { name: 'Kalan', type: 'line', data: bd.kalan, connectNulls: false, symbolSize: 8,
        lineStyle: { width: 3, color: renk('gok') }, itemStyle: { color: renk('gok') },
        areaStyle: { color: t('--pastel-gok') } },
      { name: 'Tahmin', type: 'line', data: bd.tahmin, connectNulls: false, symbol: 'none',
        lineStyle: { width: 3, type: 'dashed', color: renk('seftali') }, itemStyle: { color: renk('seftali') } }
    ] });
  /* Resize each chart with its own box, so a rotated phone never scrolls sideways. */
  if (window.ResizeObserver) {
    var izleyici = new ResizeObserver(function () { grafikler.forEach(function (g) { g.resize(); }); });
    grafikler.forEach(function (g) { izleyici.observe(g.getDom()); });
  }
  window.addEventListener('resize', function () { grafikler.forEach(function (g) { g.resize(); }); });
});
"""

# Reload every minute, but never while the reader is reading or using the keyboard.
# The button stops and starts the reload (WCAG 2.2.1).
YENILEME_JS = """
(function () {
  var dugme = document.getElementById('yenileme');
  var dur = false;
  if (dugme) {
    dugme.hidden = false;
    dugme.addEventListener('click', function () {
      dur = !dur;
      dugme.setAttribute('aria-pressed', dur ? 'true' : 'false');
      dugme.lastChild.textContent = dugme.closest('#gx')
        ? (dur ? 'Yenilemeyi başlat' : 'Yenilemeyi durdur')
        : (dur ? 'Otomatik yenilemeyi başlat' : 'Otomatik yenilemeyi durdur');
    });
  }
  setInterval(function () {
    if (dur || document.hidden) return;
    var acik = document.querySelectorAll(
      'details[open], dialog[open], #gx-ac[aria-expanded=true], #gx .gx-sira-ac[aria-expanded=true]'
    );
    for (var i = 0; i < acik.length; i++) {
      if (!acik[i].closest('[hidden], details:not([open])') && acik[i].getClientRects().length) return;
    }
    if (document.documentElement.hasAttribute('data-klavye')) return;
    var etkin = document.activeElement;
    if (etkin && etkin !== document.body && etkin !== dugme &&
        (etkin.isContentEditable || !etkin.matches(
          '#gx [role=tab], #gx details:not([open]) > summary, #gx button[type=button], ' +
          '#gx h2[tabindex], #gx h3[tabindex], #gx .gx-tablo, #gx a[href], ' +
          '#gx-pivot input[type=radio], #gx-pivot-scroll'
        ))) return;
    location.reload();
  }, 60000);
})();
"""


# Pull to refresh for the iPhone home-screen app. Safari's own gesture does not
# work there. The browser tab keeps Safari's gesture, so this runs only standalone.
CEKME_JS = """
(function () {
  var ayri = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) ||
    window.navigator.standalone === true;
  var kutu = document.getElementById('cekme');
  if (!ayri || !kutu) return;
  var yazi = kutu.lastChild, esik = 100, bas = null, fark = 0;
  function konum(px) { kutu.style.transform = 'translate(-50%, calc(-160% + ' + px + 'px))'; }
  document.addEventListener('touchstart', function (e) {
    if (window.scrollY > 0 || e.touches.length !== 1 || document.querySelector('dialog[open]')) { bas = null; return; }
    bas = e.touches[0].clientY; fark = 0;
  }, { passive: true });
  document.addEventListener('touchmove', function (e) {
    if (bas === null) return;
    fark = e.touches[0].clientY - bas;
    kutu.setAttribute('data-surukleniyor', '');
    if (fark <= 0) { kutu.style.transform = ''; return; }
    konum(Math.min(fark, esik) * 0.9);
    yazi.textContent = fark > esik ? 'Yenilemek için bırakın' : 'Yenilemek için çekin';
  }, { passive: true });
  function bitir() {
    if (bas === null) return;
    bas = null;
    kutu.removeAttribute('data-surukleniyor');
    if (fark > esik) {
      yazi.textContent = 'Yenileniyor';
      konum(esik * 0.9);
      location.reload();
    } else {
      kutu.style.transform = '';
    }
  }
  document.addEventListener('touchend', bitir);
  document.addEventListener('touchcancel', bitir);
})();
"""


def betik_ozeti(betik):
    """CSP hash of an inline script."""
    return "sha256-" + base64.b64encode(hashlib.sha256(betik.encode("utf-8")).digest()).decode("ascii")


# ---- Icons and static files ----------------------------------------------

_IKONLAR = {}
STATIK_KLASOR = os.environ.get("TQ_STATIK", "/app/static")
STATIK_IZINLI = {
    "echarts.min.js": "application/javascript; charset=utf-8",
    "outfit-latin.woff2": "font/woff2",
    "outfit-latin-ext.woff2": "font/woff2",
}


def ikonlari_yukle(klasor):
    """Load Phosphor duotone icons (<name>.svg) from a folder. None clears them."""
    _IKONLAR.clear()
    if not klasor or not os.path.isdir(klasor):
        return
    for ad in os.listdir(klasor):
        if ad.endswith(".svg"):
            with open(os.path.join(klasor, ad), encoding="utf-8") as f:
                _IKONLAR[ad[:-4]] = f.read().strip()


def ikon(ad):
    svg = _IKONLAR.get(ad)
    if not svg:
        return ""
    return svg.replace("<svg ", '<svg class="ikon" aria-hidden="true" focusable="false" ', 1)


def statik_dosya(yol):
    """Path of an allowed static file, or None."""
    yol = urllib.parse.urlsplit(yol).path
    if not yol.startswith("/static/"):
        return None
    ad = yol[len("/static/"):]
    if ad not in STATIK_IZINLI:
        return None
    return os.path.join(STATIK_KLASOR, ad)


ikonlari_yukle(os.environ.get("TQ_IKONLAR", "/app/ikonlar"))

# ---- Data helpers ---------------------------------------------------------


def tarih_yaz(an):
    an = an.astimezone(TR)
    return "%d %s %d %s, %02d:%02d" % (an.day, AYLAR[an.month - 1], an.year, GUNLER[an.weekday()], an.hour, an.minute)


def hesap_adi(hesap):
    hesap = None if hesap is None else str(hesap)
    if hesap and hesap.isdigit():
        return "Claude %s" % hesap
    return {"agy-opus": "Antigravity Opus", "agy-gemini": "Antigravity Gemini", "agy-gemini-2": "Antigravity 2", "codex-02": "Codex 02"}.get(hesap, hesap or "Bilinmiyor")


def _zaman_oku(metin):
    if not isinstance(metin, str):
        return None
    try:
        an = datetime.fromisoformat(metin)
    except (TypeError, ValueError):
        return None
    return an if an.tzinfo else an.replace(tzinfo=timezone.utc)


def pr_durumlari(arama):
    """Map each PR address to birlesti, acik or kapandi from a GitHub search answer."""
    sonuc = {}
    for oge in (arama or {}).get("items", []):
        url = oge.get("html_url")
        if not url:
            continue
        if (oge.get("pull_request") or {}).get("merged_at"):
            sonuc[url] = "birlesti"
        elif oge.get("state") == "open":
            sonuc[url] = "acik"
        else:
            sonuc[url] = "kapandi"
    return sonuc


def yuzde_hesapla(biten, toplam):
    if not toplam:
        return 0
    return max(0, min(100, round(100 * biten / toplam)))


def birlesen_sayisi(sonuclar, prler):
    """Merged PRs among the PRs the queue opened. Other merged PRs are not counted."""
    return sum(1 for v in sonuclar.values() if v.get("tur") == "pr" and prler.get(v.get("ayrinti") or "") == "birlesti")


def teslim_dagilimi(sayilar, sonuclar, prler):
    """Split the looked-at tasks by delivery. Only a merged PR counts as delivered.

    Each row is (key, label, colour, icon, count, note). The counts add up to the
    looked-at total, because PR tasks are split into merged, waiting and closed.
    """
    birlesen = kapanan = 0
    for v in sonuclar.values():
        if v.get("tur") != "pr":
            continue
        kod = prler.get(v.get("ayrinti") or "")
        if kod == "birlesti":
            birlesen += 1
        elif kod == "kapandi":
            kapanan += 1
    bekleyen = max(0, int(sayilar.get("pr", 0)) - birlesen - kapanan)
    satirlar = [
        ("teslim", "Teslim edildi", "nane", "git-merge", birlesen, "PR birleşti."),
        ("bekliyor", "Birleşme bekliyor", "gok", "git-pull-request", bekleyen, "PR açık."),
        ("kapandi", "PR kapandı", "gul", "x-circle", kapanan, "PR birleşmeden kapandı."),
    ]
    notlar = {"gereksiz": "Çoğu daha önce yapılmıştı.", "kapsam_disi": "Başka depoya ait."}
    for tur, etiket, renk, ikon_adi in SONUC_TURLERI[1:]:
        satirlar.append((tur, etiket, renk, ikon_adi, int(sayilar.get(tur, 0)), notlar.get(tur, "")))
    if _diger(sayilar):
        satirlar.append(("diger", "Diğer", "gri", "list-checks", _diger(sayilar), ""))
    return satirlar


def _diger(sayilar):
    bilinen = {tur for tur, _, _, _ in SONUC_TURLERI}
    return sum(n for tur, n in sayilar.items() if tur not in bilinen)


HIZ_PENCERESI_SAAT = 3
TAHMIN_SINIRI_SAAT = 48


def burndown_verisi(d, simdi):
    """Remaining tasks hour by hour, and a straight projection at the last 3 hours' speed.

    The value of an hour is the number of tasks left at the end of that hour (or now,
    for the current hour). The projection assumes the recent speed stays the same.
    """
    simdi = simdi.astimezone(TR)
    toplam = int(d.get("toplam") or 0)
    bitisler = []
    zamansiz = 0
    for v in (d.get("sonuclar") or {}).values():
        an = _zaman_oku(v.get("bitti"))
        if an is None:
            zamansiz += 1
        else:
            bitisler.append(an.astimezone(TR))
    bu_saat = simdi.replace(minute=0, second=0, microsecond=0)
    ilk = min(bitisler).replace(minute=0, second=0, microsecond=0) if bitisler else bu_saat
    gecmis = []
    saat = ilk
    while saat <= bu_saat:
        gecmis.append(saat)
        saat += timedelta(hours=1)

    def kalan_an(an):
        return toplam - zamansiz - sum(1 for b in bitisler if b < an)

    kalan = [kalan_an(min(s + timedelta(hours=1), simdi + timedelta(seconds=1))) for s in gecmis]
    simdiki = kalan[-1]
    pencere = simdi - timedelta(hours=HIZ_PENCERESI_SAAT)
    hiz = round(sum(1 for b in bitisler if pencere <= b <= simdi) / HIZ_PENCERESI_SAAT, 1)

    gelecek, tahmin_gelecek = [], []
    bitis = None
    if hiz > 0 and simdiki > 0:
        bitis = simdi + timedelta(hours=simdiki / hiz)
        saat = bu_saat + timedelta(hours=1)
        while len(gelecek) < TAHMIN_SINIRI_SAAT:
            deger = max(0, round(simdiki - hiz * ((saat + timedelta(hours=1)) - simdi).total_seconds() / 3600))
            gelecek.append(saat)
            tahmin_gelecek.append(deger)
            if deger == 0:
                break
            saat += timedelta(hours=1)
    saatler = gecmis + gelecek
    return {
        "saatler": ["%02d:00" % s.hour for s in saatler],
        "etiketler": [tarih_yaz(s) for s in saatler],
        "kalan": kalan + [None] * len(gelecek),
        "tahmin": [None] * (len(gecmis) - 1) + [simdiki] + tahmin_gelecek if gelecek else [None] * len(gecmis),
        "hiz": hiz,
        "simdiki": simdiki,
        "bitis": tarih_yaz(bitis) if bitis else None,
    }


def grafik_verisi(d, prler, simdi):
    sayilar = d.get("sayilar") or {}
    sonuclar = d.get("sonuclar") or {}
    teslim = teslim_dagilimi(sayilar, sonuclar, prler)
    dagilim = [{"ad": etiket, "deger": n, "renk": renk} for _, etiket, renk, _, n, _ in teslim if n]
    hesap_sayisi = {}
    for v in sonuclar.values():
        ad = hesap_adi(v.get("hesap"))
        hesap_sayisi[ad] = hesap_sayisi.get(ad, 0) + 1
    hesaplar = [{"ad": ad, "deger": n} for ad, n in sorted(hesap_sayisi.items(), key=lambda x: (-x[1], x[0]))]

    son_saat = simdi.astimezone(TR).replace(minute=0, second=0, microsecond=0)
    saatler = [son_saat - timedelta(hours=k) for k in range(11, -1, -1)]
    degerler = [0] * 12
    for v in sonuclar.values():
        an = _zaman_oku(v.get("bitti"))
        if an is None:
            continue
        saat = an.astimezone(TR).replace(minute=0, second=0, microsecond=0)
        if saat in saatler:
            degerler[saatler.index(saat)] += 1
    return {
        "ilerleme": {
            "bakilan": sum(sayilar.values()),
            "teslim": teslim[0][4],
            "toplam": int(d.get("toplam") or 0),
            "yuzde": yuzde_hesapla(sum(sayilar.values()), int(d.get("toplam") or 0)),
        },
        "dagilim": dagilim,
        "hesaplar": hesaplar,
        "saatlik": {"saatler": ["%02d:00" % s.hour for s in saatler], "degerler": degerler},
        "burndown": burndown_verisi(d, simdi),
    }


def json_gom(veri):
    """JSON that is safe inside a <script> element."""
    return (
        json.dumps(veri, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


# ---- HTML -----------------------------------------------------------------


def _e(metin):
    return html.escape(str(metin), quote=True)


def _baslik(kimlik, basliklar):
    b = basliklar.get(kimlik)
    if b is None and kimlik.endswith("-ci"):
        ana = basliklar.get(kimlik[:-3])
        b = "CI düzeltmesi: %s" % ana if ana else "CI düzeltmesi"
    return '<span class="kimlik">%s</span>%s' % (_e(kimlik), (" " + _e(b)) if b else "")


# Task list windows. A card opens its list; Escape, the close button, a tap on the
# backdrop or a downward swipe on the top bar closes it. Both directions animate.
LISTE_JS = """
(function () {
  var acan = null;
  function sure(p) {
    var s = getComputedStyle(p).animationDuration || '0s';
    return parseFloat(s) * (s.indexOf('ms') > -1 ? 1 : 1000) || 0;
  }
  function kapat(p) {
    if (!p.open || p.classList.contains('kapaniyor')) return;
    p.removeAttribute('data-surukleniyor');
    p.style.transform = '';
    p.classList.add('kapaniyor');
    var bitti = false;
    function son() {
      if (bitti) return;
      bitti = true;
      p.classList.remove('kapaniyor');
      p.close();
    }
    p.addEventListener('animationend', son, { once: true });
    setTimeout(son, sure(p) + 50);
  }
  document.querySelectorAll('button[aria-controls^="liste-"]').forEach(function (d) {
    d.addEventListener('click', function () {
      var p = document.getElementById(d.getAttribute('aria-controls'));
      if (!p || !p.showModal) return;
      acan = d;
      p.showModal();
      var g = p.querySelector('.pencere-govde');
      if (g) g.scrollTop = 0;
    });
  });
  document.querySelectorAll('dialog.pencere').forEach(function (p) {
    p.addEventListener('cancel', function (e) { e.preventDefault(); kapat(p); });
    p.addEventListener('click', function (e) { if (e.target === p) kapat(p); });
    p.addEventListener('close', function () { if (acan) acan.focus(); });
    var k = p.querySelector('.kapat');
    if (k) k.addEventListener('click', function () { kapat(p); });
    var ust = p.querySelector('.pencere-ust'), bas = null, fark = 0;
    if (!ust) return;
    ust.addEventListener('touchstart', function (e) {
      if (e.touches.length !== 1 || e.target.closest('.kapat')) { bas = null; return; }
      bas = e.touches[0].clientY; fark = 0;
    }, { passive: true });
    ust.addEventListener('touchmove', function (e) {
      if (bas === null) return;
      fark = Math.max(0, e.touches[0].clientY - bas);
      p.setAttribute('data-surukleniyor', '');
      p.style.transform = 'translateY(' + fark + 'px)';
    }, { passive: true });
    function birak() {
      if (bas === null) return;
      bas = null;
      if (fark > 80) { kapat(p); return; }
      p.removeAttribute('data-surukleniyor');
      p.style.transform = '';
    }
    ust.addEventListener('touchend', birak);
    ust.addEventListener('touchcancel', birak);
  });
})();
"""


# The TaskX logo: an X drawn in two strokes, once, when the page opens.
LOGO = (
    '<svg class="logo-isaret" viewBox="0 0 40 40" aria-hidden="true" focusable="false">'
    '<rect class="logo-zemin" width="40" height="40" rx="11"/>'
    '<path class="logo-cizgi logo-cizgi-1" d="M13 13 L27 27" pathLength="1"/>'
    '<path class="logo-cizgi logo-cizgi-2" d="M27 13 L13 27" pathLength="1"/>'
    '</svg><span class="logo-yazi">Task<span>X</span></span>'
)
FAVICON = "data:image/svg+xml," + urllib.parse.quote(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" rx="11" fill="#245d8f"/>'
    '<path d="M13 13 L27 27 M27 13 L13 27" stroke="#ffffff" stroke-width="4.5" stroke-linecap="round"/></svg>'
)


def _gorunum_dosyasi(ad):
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), ad), encoding="utf-8") as dosya:
        return dosya.read()


# The shared controls and optional view loader use one private scope and CSP hash.
GORUNUM_JS = "(function () {\n" + "\n".join(
    _gorunum_dosyasi(ad) for ad in ("gorunum.js", "urls.js", "takvim.js", "gorevler.js", "uyarlama.js", "gezinme.js")
) + "\n})();"
GORUNUM_CSS = _gorunum_dosyasi("gorunum.css") + _gorunum_dosyasi("duzen.css")


def _surumlu_dosya(ad, public_name=None):
    veri = _gorunum_dosyasi(ad).encode("utf-8")
    kok, uzanti = ad.rsplit(".", 1)
    ozet = hashlib.sha256(veri).hexdigest()[:16]
    return f"/static/{public_name or kok}-{ozet}.{uzanti}", veri


GENIS_YOL, GENIS_CSS = _surumlu_dosya("genis.css", "wide")
PIVOT_JS_YOL, PIVOT_JS = _surumlu_dosya("pivot.js")
PIVOT_CSS_YOL, PIVOT_CSS = _surumlu_dosya("pivot.css")
EK_DOSYALAR = {
    GENIS_YOL: (GENIS_CSS, "text/css"),
    PIVOT_JS_YOL: (PIVOT_JS, "text/javascript"),
    PIVOT_CSS_YOL: (PIVOT_CSS, "text/css"),
}


def _iskelet(govde, grafik_veri=None, *, takip=False):
    grafik = ""
    if grafik_veri is not None:
        grafik = (
            '<script type="application/json" id="grafik-verisi">%s</script>'
            '<script src="/static/echarts.min.js" defer></script><script>%s</script>'
            % (json_gom(grafik_veri), GRAFIK_JS)
        )
    if takip:
        grafik += "<script>%s</script>" % GORUNUM_JS
    return (
        '<!doctype html><html lang="tr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
        '<noscript><meta http-equiv="refresh" content="60"></noscript>'
        '<meta name="apple-mobile-web-app-title" content="TaskX">'
        '<meta name="theme-color" content="#f7f5f0">'
        "<title>TaskX</title><link rel=\"icon\" href=\"%s\"><style>%s</style></head><body>"
        '<div class="cekme" id="cekme" role="status" aria-live="polite">%s<span>Yenilemek için çekin</span></div>'
        "<main>%s</main>"
        "<script>%s</script><script>%s</script><script>%s</script><script>%s</script>%s</body></html>"
        % (FAVICON, CSS + (GORUNUM_CSS if takip else ""), ikon("arrow-clockwise"), govde,
           KLAVYE_JS, YENILEME_JS, CEKME_JS, "" if takip else LISTE_JS, grafik)
    )


def _bant(d):
    if d.get("durdur_istendi"):
        return "gul", "stop-circle", "Kuyruk kapanıyor.", "Çalışan görevler bitince kuyruk kapanır."
    neden = d.get("duraklatma_nedeni")
    if neden:
        return "gul", "pause-circle", "Kuyruk durdu.", '%s Kuyruğu "devam" komutu sürdürür.' % DURMA_NEDENI.get(
            neden, neden
        )
    if not d.get("bekleyen") and not d.get("calisan"):
        return "gok", "flag-checkered", "Kuyruk bitti.", "Bütün görevler bitti."
    return "nane", "play-circle", "Kuyruk çalışıyor.", "Ajanlar görevleri sırayla yürütüyor."


def _kart(anahtar, sayi, etiket, renk, ikon_adi, alt="", pencere=False):
    ic = '<span class="kart-ikon">%s</span><b>%d</b><span>%s</span>%s' % (
        ikon(ikon_adi),
        sayi,
        _e(etiket),
        ("<small>%s</small>" % _e(alt)) if alt else "",
    )
    if pencere:
        return (
            '<li class="kart-oge"><button type="button" class="kart pastel-%s" data-kart="%s" '
            'aria-haspopup="dialog" aria-controls="liste-%s">%s<span class="ac">Listeyi aç%s</span></button></li>'
            % (renk, anahtar, anahtar, ic, ikon("caret-right"))
        )
    return '<li class="kart pastel-%s" data-kart="%s">%s</li>' % (renk, anahtar, ic)


def teslim_ogeleri(sonuclar, prler):
    """Group finished tasks by the keys of teslim_dagilimi, newest first."""
    bilinen = {tur for tur, _, _, _ in SONUC_TURLERI}
    gruplar = {}
    for kimlik, v in sonuclar.items():
        tur = v.get("tur")
        if tur == "pr":
            kod = prler.get(v.get("ayrinti") or "")
            anahtar = {"birlesti": "teslim", "kapandi": "kapandi"}.get(kod, "bekliyor")
        else:
            anahtar = tur if tur in bilinen else "diger"
        gruplar.setdefault(anahtar, []).append((kimlik, v))
    for liste in gruplar.values():
        liste.sort(key=lambda x: str(x[1].get("bitti") or ""), reverse=True)
    return gruplar


def _pencere(anahtar, etiket, renk, ikon_adi, sayi, alt, ogeler, basliklar, prler, simdi):
    satirlar = []
    for kimlik, v in ogeler:
        ayrinti = v.get("ayrinti") or ""
        ekler = []
        govde = ""
        if v.get("tur") == "pr" and GITHUB_RE.fullmatch(ayrinti):
            kod = prler.get(ayrinti, "bilinmiyor")
            ekler.append(_hap(PR_ETIKETI[kod], PR_RENGI[kod], PR_IKONU[kod]))
            ekler.append('<a href="%s">PR\'ı aç%s</a>' % (_e(ayrinti), ikon("arrow-square-out")))
        elif ayrinti:
            govde = '<p class="neden">%s</p>' % _e(ayrinti)
        if v.get("hesap"):
            ekler.append(_hap(hesap_adi(v["hesap"]), "lavanta"))
        an = _zaman_oku(v.get("bitti"))
        if an is not None:
            ekler.append('<span class="soluk">%s</span>' % _e(tarih_yaz(an)))
        satirlar.append(
            '<details><summary><span class="kimlik-blok">%s</span><span class="ok">%s</span></summary>'
            '<div class="icerik">%s<div class="satir">%s</div></div></details>'
            % (_baslik(kimlik, basliklar), ikon("caret-down"), govde, "".join(ekler))
        )
    if sayi > len(ogeler):
        satirlar.append('<p class="soluk">%d görevin ayrıntısı kayıtta yok.</p>' % (sayi - len(ogeler)))
    return (
        '<dialog id="liste-%s" class="pencere" aria-labelledby="liste-%s-baslik">'
        '<div class="pencere-ust"><span class="tutamak" aria-hidden="true"></span>'
        '<div class="pencere-baslik"><span class="kart-ikon pastel-%s">%s</span>'
        '<h2 id="liste-%s-baslik">%s: %d görev</h2>'
        '<button type="button" class="dugme kapat" aria-label="Kapat">%s</button></div>%s</div>'
        '<div class="pencere-govde">%s</div></dialog>'
        % (
            anahtar, anahtar, renk, ikon(ikon_adi), anahtar, _e(etiket), sayi, ikon("x"),
            ('<p class="soluk">%s</p>' % _e(alt)) if alt else "",
            "".join(satirlar),
        )
    )


def _veri_listesi(satirlar):
    if not satirlar:
        return '<p class="soluk">Henüz veri yok.</p>'
    return '<details class="veri"><summary>Sayıları yazıyla göster</summary><ul>%s</ul></details>' % "".join(
        "<li>%s</li>" % _e(s) for s in satirlar
    )


def _hap(metin, renk, ikon_adi=None):
    return '<span class="hap pastel-%s">%s%s</span>' % (renk, ikon(ikon_adi) if ikon_adi else "", _e(metin))


SURE_ASAMALARI = {
    "kodlama": "Kodlama",
    "test": "Test bekliyor",
    "duzeltme": "Düzeltme",
    "birlesme": "Birleşme bekliyor",
    "tamam": "Tamamlandı",
    "engel": "Engel var",
}


def _olcum_yaz(sn):
    if type(sn) is not int or sn < 0:
        return "Ölçüm yok"
    saat, kalan = divmod(sn, 3600)
    dakika, saniye = divmod(kalan, 60)
    birimler = ((saat, "saat"), (dakika, "dakika"), (saniye, "saniye"))
    return " ".join(f"{n} {birim}" for n, birim in birimler if n) or "0 saniye"


def _gorev_sureleri(kayit):
    if not isinstance(kayit, dict) or not kayit:
        return ""
    asama = kayit.get("asama")
    satirlar = [
        ("Kodlama", _olcum_yaz(kayit.get("kodlama_sn"))),
        ("Test bekleme", _olcum_yaz(kayit.get("test_bekleme_sn"))),
    ]
    if isinstance(asama, str) and asama in SURE_ASAMALARI:
        satirlar.append(("Son aşama", SURE_ASAMALARI[asama]))
    icerik = "".join(
        f"<div><dt>{ad}</dt><dd>{deger}</dd></div>" for ad, deger in satirlar
    )
    return f'<dl class="sureler">{icerik}</dl>'


def _sure_yaz(basladi, simdi, ayrintili=False):
    an = _zaman_oku(basladi)
    if an is None:
        return ""
    if ayrintili:
        gecen = _olcum_yaz(max(0, int((simdi - an).total_seconds())))
        return f"Görev {gecen} önce başladı."
    dk = max(0, int((simdi - an).total_seconds() // 60))
    if dk >= 60:
        return "%d saat %d dakikadır çalışıyor" % (dk // 60, dk % 60)
    return "%d dakikadır çalışıyor" % dk


def sayfa(d, basliklar, prler, simdi, sureler=None):
    sureler = sureler or {}
    if not isinstance(basliklar, dict):
        basliklar = {}
    toplam = int(d.get("toplam") or 0)
    sayilar = d.get("sayilar") or {}
    bakilan = sum(sayilar.values())
    yuzde = yuzde_hesapla(bakilan, toplam)
    sonuclar = d.get("sonuclar") or {}
    gv = grafik_verisi(d, prler, simdi)
    calisan = d.get("calisan") or []
    calisan_sayisi = len(calisan)
    bekleyen = int(d.get("bekleyen") or 0)
    kalan = calisan_sayisi + bekleyen
    teslim = teslim_dagilimi(sayilar, sonuclar, prler)
    teslim_sayisi = teslim[0][4]
    bakilmayan = max(0, toplam - bakilan)
    serit = [(etiket, renk, n) for _, etiket, renk, _, n, _ in teslim if n]
    if bakilmayan:
        serit.append(("Henüz bakılmadı", "bos", bakilmayan))
    serit_html = '<div class="serit" aria-hidden="true">%s</div>' % "".join(
        '<span class="serit-%s" style="flex-grow:%d" title="%s: %d görev"></span>' % (r_, n, _e(e), n)
        for e, r_, n in serit
    )
    renk, ikon_adi, durum_metni, durum_ayrinti = _bant(d)
    bos_grafik = '<p class="soluk">Grafik bu tarayıcıda çizilemedi. Sayılar aşağıdaki listededir.</p>'
    bd = gv["burndown"]
    if bd["bitis"]:
        bd_metin = (
            "<p>Şu an %d göreve bakılmadı. Son 3 saatte saatte ortalama %s göreve bakıldı.</p>"
            "<p>Bu hızla bütün görevlere yaklaşık %s sularında bakılmış olur.</p>"
            '<p class="soluk">Bu tahmin son 3 saatteki hızın sürmesini varsayar. '
            "Hesapların kotası dolarsa ya da kuyruk durursa bitiş gecikir.</p>"
            % (bd["simdiki"], ("%g" % bd["hiz"]).replace(".", ","), _e(bd["bitis"]))
        )
    else:
        bd_metin = "<p>Şu an %d göreve bakılmadı. Son 3 saatte hiçbir göreve bakılmadı. Bu yüzden bitiş tahmini yok.</p>" % bd["simdiki"]
    bd_satir = [
        "%s: %d göreve bakılmadı" % (e, k) for e, k in zip(bd["etiketler"], bd["kalan"]) if k is not None
    ]

    p = [
        '<header class="ust"><div><h1 class="marka">%s</h1>'
        '<p class="soluk">TaskX, Agentix görev kuyruğunu izler. Kuyruk corecore ve idpass ürünlerini geliştirir.</p></div>'
        '<div><p class="soluk zaman">%sSon okuma: %s. Sayfa her dakika kendini yeniler.</p>'
        '<button type="button" class="dugme" id="yenileme" aria-pressed="false" hidden>%s'
        "<span>Otomatik yenilemeyi durdur</span></button></div></header>"
        % (LOGO, ikon("clock"), _e(tarih_yaz(simdi)), ikon("pause-circle")),
        '<div class="bant pastel-%s" role="status">%s<p>%s <span class="neden">%s</span></p></div>'
        % (renk, ikon(ikon_adi), _e(durum_metni), _e(durum_ayrinti)),
        '<section class="ilerleme" aria-label="İlerleme ve burndown">'
        '<div class="halka"><div class="grafik" id="grafik-ilerleme" role="img" aria-label="Yüzde %d bakıldı">'
        '<div class="cubuk"><span style="width:%d%%"></span></div></div>'
        "<p><b>%d görevden %d göreve bakıldı.</b></p><p>Bunlardan %d görev teslim edildi.</p></div>"
        '<div class="bd"><h3>Burndown: saat saat bakılmayan görev</h3>'
        '<div class="grafik" id="grafik-burndown" role="img" aria-label="Saat saat bakılmayan görev ve bitiş tahmini">%s</div>'
        "</div>"
        '<div class="bd-metin">%s%s</div></section>'
        % (yuzde, yuzde, toplam, bakilan, teslim_sayisi, bos_grafik, bd_metin, _veri_listesi(bd_satir)),
        "<h2>%sGenel durum</h2>" % ikon("list-checks"),
        '<ul class="kartlar">',
        _kart("toplam", toplam, "Toplam", "gri", "list-checks"),
        _kart("bakildi", bakilan, "Bakıldı", "nane", "check-circle"),
        _kart("kalan", kalan, "Kalan", "limon", "hourglass-medium"),
        _kart("calisan", calisan_sayisi, "Çalışıyor", "gok", "circle-notch"),
        _kart("sirada", bekleyen, "Sırada", "lavanta", "queue"),
        "</ul>",
        "<h2>%sTeslim durumu</h2>" % ikon("chart-donut"),
        '<p>Bakılan görev teslim edilmiş sayılmaz. Bir görev yalnız PR\'ı birleşince teslim edilir.</p>',
        serit_html,
        '<ul class="kartlar">',
    ]
    gruplar = teslim_ogeleri(sonuclar, prler)
    pencereler = []
    for anahtar, etiket, r, i, n, alt in teslim:
        if anahtar == "kapandi" and not n:
            continue
        p.append(_kart(anahtar, n, etiket, r, i, alt, pencere=bool(n)))
        if n:
            pencereler.append(
                _pencere(anahtar, etiket, r, i, n, alt, gruplar.get(anahtar, []), basliklar, prler, simdi)
            )
    p.append("</ul>")
    p.extend(pencereler)

    p.append("<h2>%sGrafikler</h2>" % ikon("chart-line-up"))
    dagilim_satir = ["%s: %d görev" % (x["ad"], x["deger"]) for x in gv["dagilim"]]
    hesap_satir = ["%s: %d görev" % (x["ad"], x["deger"]) for x in gv["hesaplar"]]
    saat_satir = [
        "%s: %d görev" % (s, n) for s, n in zip(gv["saatlik"]["saatler"], gv["saatlik"]["degerler"]) if n
    ]
    p.append(
        '<div class="grafikler">'
        '<section class="panel"><h3>Sonuçların dağılımı</h3>'
        '<div class="grafik" id="grafik-dagilim" role="img" aria-label="Bakılan görevlerin teslim durumuna göre dağılımı">%s</div>%s'
        "</section>"
        '<section class="panel"><h3>Hesaplara göre bakılan görev</h3>'
        '<div class="grafik" id="grafik-hesap" role="img" aria-label="Her hesabın baktığı görev sayısı">%s</div>%s'
        "</section>"
        '<section class="panel genis"><h3>Son 12 saatte bakılan görev</h3>'
        '<div class="grafik" id="grafik-saat" role="img" aria-label="Saat saat bakılan görev sayısı">%s</div>%s'
        "</section>"
        "</div>"
        % (bos_grafik, _veri_listesi(dagilim_satir), bos_grafik, _veri_listesi(hesap_satir), bos_grafik,
           _veri_listesi(saat_satir))
    )

    ayrinti = {x.get("kimlik"): x for x in d.get("calisan_ayrinti") or []}
    p.append("<h2>%sŞu an çalışan görevler</h2>" % ikon("cpu"))
    if calisan:
        satirlar = []
        for k in calisan:
            a = ayrinti.get(k, {})
            ekler = []
            if a.get("hesap"):
                ekler.append(_hap(hesap_adi(a["hesap"]), "lavanta"))
            olcum = _gorev_sureleri(sureler.get(k))
            sure = _sure_yaz(a.get("basladi"), simdi, ayrintili=bool(olcum))
            if sure:
                ekler.append('<span class="soluk">%s</span>' % _e(sure))
            satirlar.append(
                f'<li>{ikon("spinner-gap")}<div class="govde"><div>{_baslik(k, basliklar)}</div>'
                f'<div class="satir">{"".join(ekler)}</div>{olcum}</div></li>'
            )
        p.append('<ul class="liste">%s</ul>' % "".join(satirlar))
    else:
        p.append('<p class="bos">Şu an çalışan görev yok.</p>')

    pr_sonuclari = [(k, v) for k, v in sonuclar.items() if v.get("tur") == "pr"]
    p.append("<h2>%sAçılan PR'lar</h2>" % ikon("git-pull-request"))
    p.append('<p class="soluk">PR, koda yapılan değişikliğin birleştirme isteğidir.</p>')
    if pr_sonuclari:
        if not prler:
            p.append('<p class="soluk">GitHub şu an okunamadı. PR durumları "Bilinmiyor" görünür.</p>')
        satirlar = []
        for kimlik, v in reversed(pr_sonuclari):
            url = v.get("ayrinti") or ""
            kod = prler.get(url, "bilinmiyor")
            baglanti = (
                '<a href="%s">PR\'ı aç%s</a>' % (_e(url), ikon("arrow-square-out")) if GITHUB_RE.fullmatch(url) else ""
            )
            satirlar.append(
                f'<li>{ikon(PR_IKONU[kod])}<div class="govde"><div>{_baslik(kimlik, basliklar)}</div>'
                f'<div class="satir">{_hap(PR_ETIKETI[kod], PR_RENGI[kod])}{baglanti}</div>'
                f"{_gorev_sureleri(sureler.get(kimlik))}</div></li>"
            )
        p.append('<ul class="liste">%s</ul>' % "".join(satirlar))
    else:
        p.append('<p class="bos">Henüz PR açılmadı.</p>')

    for tur, baslik_metni, bos, ikon_adi, r in (
        ("yerel", "Gönderilmeyen değişiklikler", "Gönderilmeyen değişiklik yok.", "git-pull-request", "limon"),
        ("engel", "Engelde kalan görevler", "Engelde kalan görev yok.", "warning-circle", "seftali"),
        ("hata", "Hata ile biten görevler", "Hata ile biten görev yok.", "x-circle", "gul"),
    ):
        ogeler = [(k, v) for k, v in sonuclar.items() if v.get("tur") == tur]
        p.append("<h2>%s%s</h2>" % (ikon(ikon_adi), baslik_metni))
        if not ogeler:
            p.append('<p class="bos">%s</p>' % bos)
            continue
        p.append('<p class="soluk">Nedeni görmek için göreve dokunun.</p>')
        for k, v in reversed(ogeler):
            p.append(
                f'<details><summary><span class="kart-ikon pastel-{r}">{ikon(ikon_adi)}</span>'
                f'<span>{_baslik(k, basliklar)}</span><span class="ok">{ikon("caret-down")}</span></summary>'
                f'<div class="icerik"><p class="neden">{_e(v.get("ayrinti") or "")}</p>'
                f"{_gorev_sureleri(sureler.get(k))}</div></details>"
            )

    p.append(
        '<p class="soluk" style="margin-top: var(--bosluk-4)">Gerek kalmayan görevler bu sayfada tek tek listelenmez. '
        "Bu görevlerin işi zaten yapılmıştı ya da artık geçerli değildi. Bu kararı ajan verdi.</p>"
        '<p class="soluk">Kapsam dışı görevler iki ürün dışındaki bir depoyu istiyordu. '
        "Kuyruk corecore ve idpass ürünlerini geliştirir.</p>"
    )
    return _iskelet("".join(p), gv)


def hata_sayfasi(neden, simdi):
    return _iskelet(
        '<header class="ust"><div><h1 class="marka">' + LOGO + '</h1></div>'
        '<p class="soluk zaman">%sSon deneme: %s. Sayfa her dakika yeniden dener.</p></header>'
        '<div class="bant pastel-gul" role="status">%s<p>Kuyruğun durumu okunamadı. <span class="neden">%s</span></p></div>'
        % (ikon("clock"), _e(tarih_yaz(simdi)), ikon("warning-circle"), _e(neden))
    )


def hata_metni(e):
    """A reason a person can read. A timeout has no text of its own."""
    if isinstance(e, (asyncio.TimeoutError, TimeoutError)):
        return "Yanıt %d saniyede gelmedi." % KUYRUK_SURESI
    metin = str(e).strip()
    return metin or "Bilinmeyen hata (%s)." % type(e).__name__


# ---- Plane view -----------------------------------------------------------
# Plane is the task list of both products. Temporal tells which task runs now.
# GitHub tells which PR is merged. Only a merged PR puts the code on main.

PROJELER = (
    ("corecore", "CC", "Frappe tabanlı SaaS çekirdeği."),
    ("idpass", "ID", "Keycloak tabanlı giriş hizmeti."),
    ("corecore-web", "CW", "corecore'un ön yüzü."),
)
SEVIYELER = ("poc", "mvp", "post-mvp", "scale", "enterprise", "")
SEVIYE_ADI = {
    "poc": ("PoC", "İlk deneme. Fikrin çalıştığını gösterir."),
    "mvp": ("MVP", "İlk kullanılabilir sürüm."),
    "post-mvp": ("MVP sonrası", "İlk sürümden sonra gelen işler."),
    "scale": ("Büyüme", "Çok sayıda müşteri için hazırlık."),
    "enterprise": ("Kurumsal", "Büyük şirketlerin istediği işler."),
    "": ("Seviyesiz", "Plane'de bu görevin seviye etiketi yok."),
}
# Group key, name, note. The note is shown only in the total card.
# The stripe, the lists and the open levels all use this group order.
DURUM_GRUPLARI = (
    ("bitti", "Bitti", ""),
    ("suruyor", "Sürüyor ya da sırada", ""),
    ("bakilacak", "Bakılması gerek", "Birinin bu görevlere bakması gerekiyor."),
)
# Key, label, colour, icon, note, group. The order is the stripe and list order.
# A note says only what gorev_durumu() knows. "gereksiz" is an unverified finish:
# Plane says Done but no PR was found, so it does not count as finished.
GOREV_DURUMLARI = (
    ("ana_dal", "Ana dalda", "nane", "git-merge", "Görevin kodu ana dala girdi.", "bitti"),
    ("bekliyor", "Birleşme bekliyor", "gok", "git-pull-request", "PR açık. PR henüz birleşmedi.", "suruyor"),
    ("calisiyor", "Başladı", "lavanta", "circle-notch", "Görev başladı. Henüz bitmedi.", "suruyor"),
    ("sirada", "Sırada", "limon", "hourglass-medium", "Görev sıra bekliyor.", "suruyor"),
    ("engelli", "Engelde", "seftali", "warning-circle", "Görev Plane'de “Engelli” olarak işaretli.", "bakilacak"),
    ("kapandi", "PR kapandı", "gul", "x-circle", "PR birleşmeden kapandı.", "bakilacak"),
    ("gereksiz", "PR bulunamadı", "gri", "recycle", "Görev bitti görünüyor ama PR'ını bulamadık.", "bakilacak"),
    ("bilinmiyor", "Durum doğrulanamadı", "kum", "list-checks", "Plane okunamadı.", "bakilacak"),
)
# A cancellation is a separate outcome, never progress or an unresolved task.
IPTAL_DURUMU = ("iptal", "İptal edildi", "gul", "x-circle", "Plane’de iptal edilen görevler bitenlere girmez.", "iptal")
DURUM_BILGISI = {d[0]: d for d in (*GOREV_DURUMLARI, IPTAL_DURUMU)}
KAPALI_NEDENI = {
    "COMPLETED": "Son kuyruk çalışması tamamlandı.",
    "TERMINATED": "Kuyruk elle kapatıldı.",
    "CANCELED": "Kuyruk elle kapatıldı.",
    "FAILED": "Kuyruk hata ile kapandı.",
    "TIMED_OUT": "Kuyruğun süresi doldu.",
}
GOREV_DALI = re.compile(r"task/((?:cc|id)-\d+)")
DUZELTME_DALI = re.compile(r"fix/((?:cc|id)-\d+)-[a-z0-9]+(?:-[a-z0-9]+)*")
# The original task branches closed. The replacement PRs carry test_cc_34 and test_cc_36.
# Keep only the links here. GitHub still decides whether the change reached main.
ESKI_GOREV_BAGLARI = {
    "https://github.com/atonota/corecore/pull/565": "CC-34",
    "https://github.com/atonota/corecore/pull/568": "CC-36",
}
PR_ONCELIK = {"birlesti": 3, "acik": 2, "kapandi": 1}


def _pr_kimligi(p, url, dal):
    ana_dal = (p.get("base") or {}).get("ref") == "main"
    if url in ESKI_GOREV_BAGLARI:
        return ESKI_GOREV_BAGLARI[url] if ana_dal and p.get("merged_at") else None
    if ana_dal and re.fullmatch(r"https://github\.com/atonota/idpass/pull/\d+", url):
        release = re.fullmatch(r"(?:fix|test)/(id-p[1-9]\d*)-[a-z0-9]+(?:-[a-z0-9]+)*", dal)
        if release and re.search(r"\b" + release[1] + r"\b", p.get("title") or "", re.I):
            return release[1].upper()
        feature = re.fullmatch(r"feat/(id-\d+)", dal)
        if feature:
            return feature.group(1).upper()
    if (ana_dal and url.startswith("https://github.com/atonota/idpass/pull/")
            and re.fullmatch(r"task/id-p[1-9]\d*", dal)):
        return dal[5:].upper()
    # A task opened in Plane, such as CC-P173, works on task/cc-p173 in corecore.
    if (ana_dal and url.startswith("https://github.com/atonota/corecore/pull/")
            and re.fullmatch(r"task/cc-p[1-9]\d*", dal)):
        return dal[5:].upper()
    # The front end has its own Plane project (26 December 2026): CW-P7 works on task/cw-p7.
    if (ana_dal and url.startswith("https://github.com/atonota/corecore-web/pull/")
            and re.fullmatch(r"task/cw-p[1-9]\d*", dal)):
        return dal[5:].upper()
    m = GOREV_DALI.fullmatch(dal)
    if m:
        return m.group(1).upper()
    m = DUZELTME_DALI.fullmatch(dal)
    if not m or not ana_dal:
        return None
    depo = "corecore" if m.group(1).startswith("cc-") else "idpass"
    if not url.startswith(f"https://github.com/atonota/{depo}/pull/"):
        return None
    if not re.search(r"\b" + re.escape(m.group(1)) + r"\b", p.get("title") or "", re.I):
        return None
    return m.group(1).upper()


# These merged idpass integrations carry the original task tests.
TESLIMLER = {
    "https://github.com/atonota/idpass/pull/2": ("ID-134", "ID-137"),
    "https://github.com/atonota/idpass/pull/101": ("ID-44", "ID-68", "ID-69", "ID-94", "ID-104", "ID-105", "ID-107"),
    "https://github.com/atonota/idpass/pull/112": ("ID-109",),
    "https://github.com/atonota/idpass/pull/114": ("ID-124",),
    "https://github.com/atonota/idpass/pull/141": ("ID-111", "ID-21"),
    # CC-08's commits reached main inside the batch PR 718 (25 December 2026).
    "https://github.com/atonota/corecore/pull/718": ("CC-08",),
    # CC-37 asks for a behavior that PR 110 had already delivered with its tests (5 December 2026).
    "https://github.com/atonota/corecore/pull/110": ("CC-37",),
}


def _pr_kimlikleri(p, url):
    if (p.get("base") or {}).get("ref") == "main":
        if url == "https://github.com/atonota/idpass/pull/238":
            return ("IP-B30", "IP-B66")
        if url == "https://github.com/atonota/idpass/pull/239":
            return ("IP-B65",)
    if url in TESLIMLER:
        if (p.get("base") or {}).get("ref") == "main" and p.get("merged_at"):
            return TESLIMLER[url]
    kimlik = _pr_kimligi(p, url, (p.get("head") or {}).get("ref") or "")
    return (kimlik,) if kimlik else ()


def pull_haritasi(pulls):
    """Task id -> {kod, url} from GitHub pull objects. Merged beats open, open beats closed."""
    sonuc = {}
    for p in pulls or []:
        url = p.get("html_url") or ""
        if not GITHUB_RE.fullmatch(url):
            continue
        for kimlik in _pr_kimlikleri(p, url):
            kod = "birlesti" if p.get("merged_at") else ("acik" if p.get("state") == "open" else "kapandi")
            eski = sonuc.get(kimlik)
            yeni = (PR_ONCELIK[kod], int(p.get("number") or 0))
            if eski is None or yeni > eski["_sira"]:
                sonuc[kimlik] = {"kod": kod, "url": url, "_sira": yeni}
    return {k: {"kod": v["kod"], "url": v["url"]} for k, v in sonuc.items()}


def _kimlik_sirasi(kimlik):
    parcalar = re.split(r"(\d+)", kimlik)
    return [int(x) if x.isdigit() else x for x in parcalar]


def gorev_durumu(plane_durum, plane_okundu, calisiyor, pr_kod):
    # A worker can still be finishing after GitHub has confirmed delivery.
    if pr_kod == "birlesti":
        return "ana_dal"
    if plane_durum == "Cancelled":
        return "iptal"
    if calisiyor:
        return "calisiyor"
    if not plane_okundu:
        return "bilinmiyor"
    if plane_durum is None:
        return "ana_dal"  # archived: only tasks whose code is on main were archived
    if plane_durum == "Birleşme bekliyor":
        return {"kapandi": "kapandi"}.get(pr_kod, "bekliyor")
    if plane_durum == "Done":
        return {"acik": "bekliyor", "kapandi": "kapandi"}.get(pr_kod, "gereksiz")
    if plane_durum == "In Progress":
        return "calisiyor"
    if plane_durum == "Engelli":
        return "engelli"
    return "sirada"


def _sayilar(gorevler):
    sayilar = {}
    for g in gorevler:
        sayilar[g["durum"]] = sayilar.get(g["durum"], 0) + 1
    return sayilar


def ilerleme_topla(onayli, plane, kuyruklar, prler, sureler=None):
    """Join the approved list, Plane, the queues and GitHub into one summary.

    plane[project] is {task id: {durum, asama, baslik}}, or None when Plane could not
    be read. An approved task missing from a readable Plane list is archived.
    """
    plane = plane or {}
    kuyruklar = kuyruklar or {}
    prler = prler or {}
    sureler = sureler or {}
    projeler = []
    for ad, onek, aciklama in PROJELER:
        isler = plane.get(ad)
        okundu = isler is not None
        isler = isler or {}
        k = kuyruklar.get(ad) or {}
        kd = k.get("durum") or {}
        calisan = {a.get("kimlik"): a for a in kd.get("calisan_ayrinti") or []}
        for kimlik in kd.get("calisan") or []:
            calisan.setdefault(kimlik, {"kimlik": kimlik})
        kaynak = {}
        for g in onayli or []:
            if str(g.get("kimlik", "")).startswith(onek + "-"):
                kaynak[g["kimlik"]] = {"baslik": g.get("baslik") or "", "asama": g.get("asama") or ""}
        yayin = []
        for kimlik, i in isler.items():
            if ad == "idpass" and i.get("yayin"):
                pr = prler.get(kimlik) or prler.get(i["yayin"]) or {}
                yayin.append(dict(_yayin_maddesi(i, calisan.get(kimlik), pr), plane_kimlik=kimlik,
                                  sureler=sureler.get(kimlik)))
                continue
            if kimlik not in kaynak:
                kaynak[kimlik] = {"baslik": i.get("baslik") or "", "asama": i.get("asama") or ""}
        gorevler = []
        for kimlik in sorted(kaynak, key=_kimlik_sirasi):
            i = isler.get(kimlik)
            pr = prler.get(kimlik) or {}
            a = calisan.get(kimlik)
            asama = (i or {}).get("asama") or kaynak[kimlik]["asama"]
            gorevler.append({
                "kimlik": kimlik,
                "baslik": (i or {}).get("baslik") or kaynak[kimlik]["baslik"],
                "asama": asama if asama in SEVIYELER else "",
                "durum": gorev_durumu((i or {}).get("durum"), okundu, a is not None, pr.get("kod")),
                "pr_url": pr.get("url") or "",
                "pr_kod": pr.get("kod") or "",
                "hesap": (a or {}).get("hesap"),
                "basladi": (a or {}).get("basladi"),
                "sureler": sureler.get(kimlik),
            })
        seviyeler = []
        for s in SEVIYELER:
            sg = [g for g in gorevler if g["asama"] == s]
            if sg:
                sy = _sayilar(sg)
                seviyeler.append({"ad": s, "toplam": len(sg), "sayilar": sy,
                                  "yuzde": yuzde_hesapla(sy.get("ana_dal", 0), len(sg)), "gorevler": sg})
        sayilar = _sayilar(gorevler)
        projeler.append({
            "ad": ad, "aciklama": aciklama, "toplam": len(gorevler), "sayilar": sayilar,
            "yuzde": yuzde_hesapla(sayilar.get("ana_dal", 0), len(gorevler)), "seviyeler": seviyeler,
            "yayin": sorted(yayin, key=lambda g: _kimlik_sirasi(g["kimlik"])),
            "gorevler": gorevler, "kuyruk": k or None, "plane_okundu": okundu,
            "calisan": [g for g in gorevler if g["durum"] == "calisiyor"],
        })
    toplam = sum(p["toplam"] for p in projeler)
    sayilar = {}
    for p in projeler:
        for d, n in p["sayilar"].items():
            sayilar[d] = sayilar.get(d, 0) + n
    return {"projeler": projeler, "toplam": toplam, "sayilar": sayilar,
            "yuzde": yuzde_hesapla(sayilar.get("ana_dal", 0), toplam), "hatalar": []}


def _gruplu(sayilar, durumlar):
    """[(group, group total, states with their counts)] in the shared display order."""
    sonuc = []
    gruplar = DURUM_GRUPLARI
    if sayilar.get("iptal"):
        gruplar += (("iptal", "İptal edilenler", ""),)
        durumlar += (IPTAL_DURUMU,)
    for grup in gruplar:
        ic = [(d, sayilar[d[0]]) for d in durumlar if d[5] == grup[0] and sayilar.get(d[0])]
        sonuc.append((grup, sum(n for _, n in ic), ic))
    return sonuc


def _serit(sayilar, durumlar=GOREV_DURUMLARI, ince=False):
    """Stripe of the states. The gap between groups is wider than the gap between states."""
    gruplar = "".join(
        '<span class="serit-grup" style="flex-grow:%d">%s</span>' % (toplam, "".join(
            '<span class="serit-%s" data-durum="%s" style="flex-grow:%d"></span>' % (d[2], d[0], n) for d, n in ic))
        for _, toplam, ic in _gruplu(sayilar, durumlar) if toplam
    )
    if not gruplar:
        return ""
    return '<span class="grup-serit%s" aria-hidden="true">%s</span>' % (" ince" if ince else "", gruplar)


def _grup_basligi(grup, toplam, duzey):
    return '<h%d class="grup-baslik" data-grup="%s"><b class="sayi">%d</b> <span class="odak-ad">%s</span></h%d>' % (
        duzey, grup[0], toplam, _e(grup[1]), duzey)


def _durum_satiri(d, n, notlu=True):
    """Colour square, count, name: the count always stands next to its own name.

    n is None when the group has one state: the group heading already says that count.
    """
    return (
        '<span class="durum" data-durum="%s"><span class="renk serit-%s" aria-hidden="true"></span>'
        '%s<span class="ad"><span class="odak-ad">%s</span>%s</span></span>'
        % (d[0], d[2], "" if n is None else '<b class="sayi">%d</b> ' % n, _e(d[1]),
           " <small>%s</small>" % _e(d[4]) if notlu else ""))


def _grup_satirlari(ic, notlu=True):
    """State rows of one group, as (state, row)."""
    return [(d, _durum_satiri(d, n if len(ic) > 1 else None, notlu)) for d, n in ic]


def _basamak(ic):
    """Digits of the largest count in the group. All its counts get the same width."""
    return "--basamak:%d" % len(str(max((n for _, n in ic), default=0)))


def _durum_listesi(sayilar, duzey, notlu=False, eksik=False):
    """Legend of the stripe. An empty group stays visible with 0, so the three places never move.

    Only the overall summary carries the notes; the products do not repeat them.
    eksik: a source could not be read, so a task here may be unread and not in trouble.
    """
    p = []
    for grup, toplam, ic in _gruplu(sayilar, GOREV_DURUMLARI):
        p.append('<div class="grup" style="%s">%s' % (_basamak(ic), _grup_basligi(grup, toplam, duzey)))
        if (notlu or eksik) and toplam and grup[2]:
            p.append('<p class="soluk grup-not">%s</p>' % _e(
                "Okuyamadığımız görevler de bu grupta olabilir." if eksik else grup[2]))
        if ic:
            p.append('<ul class="durumlar">%s</ul>' % "".join("<li>%s</li>" % r for _, r in _grup_satirlari(ic, notlu)))
        p.append("</div>")
    return '<div class="gruplar"><div class="gruplar-ic">%s</div></div>' % "".join(p)


def _grup_ozeti(sayilar):
    """The three group totals as short text for a closed card."""
    return '<span class="grup-ozeti">%s</span>' % " ".join(
        '<span class="grup-kisa%s" data-grup="%s"><b class="sayi">%d</b> %s</span>'
        % ("" if toplam else " sifir", grup[0], toplam, _e(grup[1]))
        for grup, toplam, _ in _gruplu(sayilar, GOREV_DURUMLARI))


def _gorunen_yuzde(sayilar, toplam, yuzde):
    """Rounding must not print 100 while a task is open (215 of 216) or 0 after the first finished task."""
    biten = sayilar.get("ana_dal", 0)
    return min(max(yuzde, 1), 99) if 0 < biten < toplam else yuzde


def _ana_dal_cumlesi(sayilar, toplam, yuzde, okundu=True):
    if not okundu:  # Without Plane only a lower bound is known.
        return "%d görev biliyoruz. En az %d görevin kodu ana dalda." % (toplam, sayilar.get("ana_dal", 0))
    return "%d görevden %d görevin kodu ana dalda. Bu, yüzde %d eder." % (
        toplam, sayilar.get("ana_dal", 0), _gorunen_yuzde(sayilar, toplam, yuzde))


def kuyruk_bandi(k):
    """Colour, icon, sentence and detail for one queue."""
    if not k:
        return "gri", "list-checks", "Kuyruk ayarlı değil.", "Bu ürün için kuyruk adresi verilmedi."
    if k.get("hata"):
        return ("gul", "warning-circle", "Kuyruk yanıt vermiyor.",
                "%s. Hetzner sunucusundaki işçi kapalı olabilir. Sıradaki görevler kaybolmaz. "
                "Kutu kırmızı kalırsa ajana yazın." % str(k["hata"]).rstrip(". "))
    if k.get("kapali"):
        return "gri", "flag-checkered", "Kuyruk kapandı.", KAPALI_NEDENI.get(k["kapali"], "Kuyruk çalışmıyor.")
    d = k.get("durum") or {}
    if d.get("durdur_istendi"):
        return "gul", "stop-circle", "Kuyruk kapanıyor.", "Çalışan görevler bitince kuyruk kapanır."
    neden = d.get("duraklatma_nedeni")
    calisan = len(d.get("calisan") or [])
    if neden:
        suren = "Başlamış %d görev sürüyor." % calisan if calisan else "Şu an çalışan görev yok."
        kalan = "%s Sıradaki görevler kaybolmaz. " % suren
        # A pause made by hand is planned, so it does not look like a failure.
        if neden == "elle":
            return "limon", "pause-circle", "Kuyruk beklemede.", (
                "Kuyruk elle durduruldu. " + kalan + "Ajan kuyruğu açınca yeni görevler başlar.")
        return "gul", "pause-circle", "Kuyruk durdu.", "%s %sKuyruğun açılması için ajana yazın." % (
            DURMA_NEDENI.get(neden, neden), kalan)
    if not calisan and d.get("kaynak_bos"):
        return "gok", "flag-checkered", "Kuyruk boş.", "Kuyruk yeni görev almadı."
    return "nane", "play-circle", "Kuyruk çalışıyor.", "Şu an %d ajan çalışıyor." % calisan


def _hesap_satiri(k):
    d = (k or {}).get("durum") or {}
    hesaplar = d.get("hesaplar") or []
    if not hesaplar:
        return ""
    dolu = set(d.get("dolu_hesaplar") or [])
    haplar = "".join(
        _hap(hesap_adi(h) + (": kota dolu" if h in dolu else ""), "gul" if h in dolu else "lavanta")
        for h in hesaplar
    )
    return '<div class="hesaplar"><p class="soluk">Bu kuyrukta %d hesap var.</p><div class="satir">%s</div></div>' % (
        len(hesaplar), haplar)


def _gorev_satiri(g, simdi):
    d = DURUM_BILGISI[g["durum"]]
    ekler = [_hap(d[1], d[2])]
    olcum = _gorev_sureleri(g.get("sureler"))
    if g["pr_url"] and GITHUB_RE.fullmatch(g["pr_url"]):
        if g["durum"] not in ("ana_dal", "bekliyor", "kapandi") and g.get("pr_kod") in PR_ETIKETI:
            ekler.append(_hap("PR durumu: " + PR_ETIKETI[g["pr_kod"]], PR_RENGI[g["pr_kod"]]))
        ekler.append('<a href="%s" aria-label="PR\'ı aç: %s">PR\'ı aç%s</a>' % (_e(g["pr_url"]), _e(g["kimlik"]), ikon("arrow-square-out")))
    if g.get("hesap"):
        ekler.append(_hap(hesap_adi(g["hesap"]), "lavanta"))
        sure = _sure_yaz(g.get("basladi"), simdi, ayrintili=bool(olcum))
        if sure:
            ekler.append('<span class="soluk">%s</span>' % _e(sure))
    return (
        f'<li>{ikon(d[3])}<div class="govde"><div><span class="kimlik">{_e(g["kimlik"])}</span> '
        f'{_e(g["baslik"])}</div><div class="satir">{"".join(ekler)}</div>{olcum}</div></li>'
    )


def _kapali_kart(baslik, sayilar, toplam, yuzde, okundu=True):
    """Summary of a closed card: name, total, stripe and the group counts in text."""
    cumle = ("%d görev var. Bitenler yüzde %d eder." % (toplam, _gorunen_yuzde(sayilar, toplam, yuzde)) if okundu
             else _ana_dal_cumlesi(sayilar, toplam, yuzde, okundu))
    return (
        '<summary class="kart-ozeti">%s<span>%s</span>%s%s'
        '<span class="ok">%s</span></summary>'
        % (baslik, _e(cumle), _serit(sayilar, ince=True), _grup_ozeti(sayilar),
           ikon("caret-down")))


def _seviye(s, simdi, duzey, okundu=True):
    """One level. Finished tasks are folded when other groups follow, so those stay within reach."""
    ad, aciklama = SEVIYE_ADI[s["ad"]]
    icerik = []
    for grup, toplam, ic in _gruplu(s["sayilar"], GOREV_DURUMLARI):
        if not toplam:
            continue
        baslik = _grup_basligi(grup, toplam, duzey)
        liste = '<ul class="liste">%s</ul>' % "".join(
            _gorev_satiri(g, simdi) for d, _ in ic for g in s["gorevler"] if g["durum"] == d[0])
        if grup[0] == "bitti" and toplam < s["toplam"]:
            icerik.append('<details class="bitenler" data-detail="completed"><summary>%s<span class="ok">%s</span></summary>%s</details>'
                          % (baslik, ikon("caret-down"), liste))
        else:
            icerik.append(baslik + liste)
    baslik = '<span><b class="odak-ad">%s</b> <span class="soluk">%s</span></span>' % (_e(ad), _e(aciklama))
    return '<details class="seviye" data-detail="level-%s">%s<div class="icerik">%s</div></details>' % (
        s["ad"] or "none",
        _kapali_kart(baslik, s["sayilar"], s["toplam"], s["yuzde"], okundu), "".join(icerik))


def _toplam_yok(okundu, okunan_metin):
    """Zero read tasks and an unread list are different facts."""
    return okunan_metin if okundu else "Görev sayısı şu an bilinmiyor."


def _urun_gorevleri(pr, simdi, duzey, ipucu):
    """Task state of one product. duzey is the heading level inside the section."""
    p = []
    if not pr["plane_okundu"]:
        p.append('<p role="status">Plane\'i okuyamadık. Bu yüzden görevlerin çoğunun durumunu bilmiyoruz.</p>')
    if not pr["toplam"]:
        p.append('<p class="bos">%s</p>' % _toplam_yok(pr["plane_okundu"], "Bu üründe henüz görev yok."))
        return "".join(p)
    p.append("<p><b>%s</b></p>" % _e(_ana_dal_cumlesi(pr["sayilar"], pr["toplam"], pr["yuzde"], pr["plane_okundu"])))
    p.append(_serit(pr["sayilar"]))
    p.append(_durum_listesi(pr["sayilar"], duzey))
    if pr["calisan"]:
        p.append("<h%d>Başlayan görevler</h%d>" % (duzey, duzey))
        p.append('<ul class="liste">%s</ul>' % "".join(_gorev_satiri(g, simdi) for g in pr["calisan"]))
    p.append("<h%d>Seviyelere göre görevler</h%d>" % (duzey, duzey))
    if ipucu:
        p.append('<p class="soluk">Görevleri görmek için bir seviyeye dokunun.</p>')
    p.extend(_seviye(s, simdi, duzey + 1, pr["plane_okundu"]) for s in pr["seviyeler"])
    return "".join(p)


def _kuyruk_bolumu(kuyruk, aciklama, *, baslik=True):
    sunucular = (kuyruk or {}).get("sunucular")
    p = ["<h3>Kuyruk ve hesaplar</h3>"] if baslik else []
    duzey = 4 if baslik else 3
    if aciklama:
        p.append('<p class="soluk">Kuyruk, görevleri yapay zekâ ajanlarına dağıtır.</p>')
    for sira, k in enumerate(sunucular or [kuyruk], 1):
        renk, ikon_adi, metin, ayrinti = kuyruk_bandi(k)
        if sunucular:
            p.append("<h%d>Kuyruk %d</h%d>" % (duzey, sira, duzey))
        p.append('<div class="bant pastel-%s" role="status">%s<p>%s <span class="neden">%s</span></p></div>'
                 % (renk, ikon(ikon_adi), _e(metin), _e(ayrinti)))
        p.append(_hesap_satiri(k))
    return "".join(p)


# ---- Calendar ---------------------------------------------------------------
# All calendar counts refer to distinct Plane tasks. Days follow Türkiye time.

GUN_KISA = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
# Key, list title, colour, icon, legend label.


def _proje_adi(kimlik):
    for ad, onek, _ in PROJELER:
        if str(kimlik).startswith(onek + "-"):
            return ad
    return None


def bitis_olaylari(plane, arsiv):
    """Current Plane state takes precedence over an older archive, including after reopening."""
    bitisler = {}
    for a in arsiv or []:
        kimlik = a.get("kimlik")
        proje = _proje_adi(kimlik) or a.get("proje")
        if kimlik and a.get("bitti") and proje in (p[0] for p in PROJELER):
            bitisler[proje, kimlik] = a["bitti"]
    for ad, isler in (plane or {}).items():
        for kimlik, i in (isler or {}).items():
            bitisler[ad, kimlik] = i.get("bitti") if i.get("durum") == "Done" else None
    return [{"proje": ad, "kimlik": kimlik, "an": an}
            for (ad, kimlik), an in bitisler.items() if an]


def takvim_verisi(bitisler, simdi):
    gunler = {}
    for o in bitisler:
        an = _zaman_oku(o["an"])
        if an is None:
            continue
        gun = an.astimezone(TR).date().isoformat()
        gunler.setdefault(gun, {}).setdefault(o["proje"], set()).add(o["kimlik"])
    bugun = simdi.astimezone(TR).date()
    aylar = {(bugun.year, bugun.month)} | {(int(g[:4]), int(g[5:7])) for g in gunler}
    return {"gunler": gunler, "aylar": sorted(aylar, reverse=True), "bugun": bugun.isoformat()}


def gun_yaz(gun):
    return "%d %s %d %s" % (gun.day, AYLAR[gun.month - 1], gun.year, GUNLER[gun.weekday()])


def _gun_penceresi(gun, gun_verisi, basliklar):
    govde = []
    for ad, _, _ in PROJELER:
        liste = gun_verisi.get(ad)
        if not liste:
            continue
        govde.append("<h3>%s%s</h3>" % (ikon("cpu"), _e(ad)))
        govde.append("<p><b>Plane’de %d görev bitti.</b></p>" % len(liste))
        govde.append('<ul class="liste">')
        for kimlik in sorted(liste, key=_kimlik_sirasi):
            govde.append(
                '<li>%s<div class="govde"><span class="kimlik">%s</span> %s</div></li>'
                % (ikon("check-circle"), _e(kimlik), _e(basliklar.get(kimlik) or "")))
        govde.append("</ul>")
    kimlik = "liste-gun-" + gun.isoformat()
    return (
        '<dialog id="%s" class="pencere" aria-labelledby="%s-baslik">'
        '<div class="pencere-ust"><span class="tutamak" aria-hidden="true"></span>'
        '<div class="pencere-baslik"><span class="kart-ikon pastel-gok">%s</span>'
        '<h2 id="%s-baslik">%s</h2>'
        '<button type="button" class="dugme kapat" aria-label="Kapat">%s</button></div></div>'
        '<div class="pencere-govde">%s</div></dialog>'
        % (kimlik, kimlik, ikon("calendar-dots"), kimlik, _e(gun_yaz(gun)), ikon("x"), "".join(govde))
    )


def _ay(yil, ay, takvim, basliklar):
    from datetime import date

    ilk = date(yil, ay, 1)
    son = (date(yil + (ay == 12), ay % 12 + 1, 1) - timedelta(days=1)).day
    hucreler = ['<li class="gun-adi" aria-hidden="true">%s</li>' % g for g in GUN_KISA]
    hucreler += ['<li class="bos-gun" aria-hidden="true"></li>'] * ilk.weekday()
    pencereler = []
    ay_toplam = {ad: 0 for ad, _, _ in PROJELER}
    for n in range(1, son + 1):
        gun = date(yil, ay, n)
        veri = takvim["gunler"].get(gun.isoformat())
        bugun = ' aria-current="date"' if gun.isoformat() == takvim["bugun"] else ""
        sinif = "gun bugun" if bugun else "gun"
        if not veri:
            hucreler.append('<li><span class="%s"%s><span class="gun-no">%d</span></span></li>' % (sinif, bugun, n))
            continue
        for ad, liste in veri.items():
            ay_toplam[ad] += len(liste)
        toplam = sum(len(liste) for liste in veri.values())
        hucreler.append(
            '<li><button type="button" class="%s" aria-haspopup="dialog" aria-controls="liste-gun-%s"%s '
            'aria-label="%s: %d görev bitti."><span class="gun-no">%d</span>'
            '<span class="gun-sayi">%d</span></button></li>'
            % (sinif, gun.isoformat(), bugun, _e(gun_yaz(gun)), toplam, n, toplam))
        pencereler.append(_gun_penceresi(gun, veri, basliklar))
    ozet = "".join(
        "<li><b>%s:</b> %d görev bitti.</li>" % (_e(ad), toplam) for ad, toplam in ay_toplam.items()
    )
    return (
        '<ol class="gunler">%s</ol><ul class="ay-ozet">%s</ul>' % ("".join(hucreler), ozet),
        "".join(pencereler),
    )


def takvim_html(takvim, basliklar):
    p = ['<section class="takvim" aria-labelledby="takvim-baslik">'
         '<h2 id="takvim-baslik">%sTakvim</h2>'
         "<p>Tarihin altındaki sayı, o gün Plane’de biten görevlerin toplamıdır. "
         "Görevleri her ürün için ayrı görmek isterseniz güne dokunun.</p>"
         '<p class="soluk">Takvim, kodu henüz ana dala girmemiş görevleri ve yayına hazırlık maddelerini de sayar. '
         'Bu yüzden takvimin toplamı yukarıdakinden farklı olabilir.</p>'
         % ikon("calendar-dots")]
    pencereler = []
    for i, (yil, ay) in enumerate(takvim["aylar"]):
        izgara, pen = _ay(yil, ay, takvim, basliklar)
        pencereler.append(pen)
        baslik = "%s %d" % (AYLAR[ay - 1], yil)
        if i == 0:
            p.append("<h3>%s</h3>%s" % (_e(baslik), izgara))
        else:
            p.append('<details class="ay"><summary><span class="odak-ad">%s</span><span class="ok">%s</span></summary>'
                     '<div class="icerik">%s</div></details>' % (_e(baslik), ikon("caret-down"), izgara))
    p.append("</section>")
    return "".join(p) + "".join(pencereler)


# Same fields, groups and relative order as GOREV_DURUMLARI.
YAYIN_DURUMLARI = (
    ("kabul", "Tamamlandı", "nane", "check-circle", "Madde Plane'de bitti.", "bitti"),
    ("inceleme", "Kabul bekliyor", "erik", "list-checks", "PR birleşti. Madde henüz kabul edilmedi.", "suruyor"),
    ("bekliyor", "Birleşme bekliyor", "gok", "git-pull-request", "PR açık. PR henüz birleşmedi.", "suruyor"),
    ("calisiyor", "Başladı", "lavanta", "circle-notch", "Bir yapay zekâ ajanı bu maddede çalışıyor.", "suruyor"),
    ("sirada", "Sırada", "limon", "hourglass-medium", "Madde sıra bekliyor.", "suruyor"),
    ("engelli", "Engelde", "seftali", "warning-circle", "Madde Plane'de “Engelli” olarak işaretli.", "bakilacak"),
    ("bilinmiyor", "Durum doğrulanamadı", "kum", "list-checks", "Bu maddede çalışan ajan bulamadık.", "bakilacak"),
)
DURUM_BILGISI.update({d[0]: d for d in YAYIN_DURUMLARI if d[0] not in DURUM_BILGISI})


def _yayin_maddesi(item, active, pull):
    state = item.get("durum")
    if state == "Cancelled":
        status = "iptal"
        active = None
    elif state == "Done":
        status = "kabul"
        active = None
    elif active:
        status = "calisiyor"
    elif state == "Engelli":
        status = "engelli"
    elif pull.get("kod") == "acik":
        status = "bekliyor"
    elif pull.get("kod") == "birlesti":
        status = "inceleme"
    elif state in ("Todo", "Backlog"):
        status = "sirada"
    else:
        status = "bilinmiyor"
    return {"kimlik": item["yayin"], "baslik": item["baslik"], "durum": status,
            "pr_url": pull.get("url", ""), "pr_kod": pull.get("kod", ""),
            "hesap": (active or {}).get("hesap"), "basladi": (active or {}).get("basladi")}


RELEASE_DETAILS = {
    "kabul": "accepted", "inceleme": "in-review", "bekliyor": "awaiting-merge",
    "sirada": "queued", "engelli": "blocked", "bilinmiyor": "unverified", "iptal": "cancelled",
}


def _yayin_html(rows, now):
    counts = _sayilar(rows)
    n = counts.get("kabul", 0)
    html = ["<h3>Yayına hazırlık</h3><p><b>%d maddeden %d tanesi tamamlandı.</b></p>" % (len(rows), n),
            _serit(counts, YAYIN_DURUMLARI),
            '<div class="yayin-gruplari">']
    for group, total, states in _gruplu(counts, YAYIN_DURUMLARI):
        html.append('<div class="grup" style="%s">%s' % (_basamak(states), _grup_basligi(group, total, 4)))
        for state, row in _grup_satirlari(states):
            tasks = "".join(_gorev_satiri(g, now) for g in rows if g["durum"] == state[0])
            if state[0] == "calisiyor":
                html.append('<div class="acik-durum">%s<ul class="liste">%s</ul></div>' % (row, tasks))
            else:
                html.append('<details class="seviye" data-detail="release-%s"><summary>%s<span class="ok">%s</span></summary>'
                            '<div class="icerik"><ul class="liste">%s</ul></div></details>'
                            % (RELEASE_DETAILS[state[0]], row, ikon("caret-down"), tasks))
        html.append("</div>")
    html.append('</div><p class="soluk">Kod ana dala girince kabul testlerini ayrıca doğrularız. '
                "GitHub verileri beş dakikada bir yenilenir.</p>")
    return "".join(html)


def _urun_adlari():
    adlar = [ad for ad, _, _ in PROJELER]
    return "%s ve %s" % (", ".join(adlar[:-1]), adlar[-1])


def _okunamayan_notu(projeler):
    """The total may miss tasks of a product whose Plane list could not be read."""
    adlar = [p["ad"] for p in projeler if not p["plane_okundu"]]
    if not adlar:
        return ""
    return '<p role="status"><b>Plane\'den okuyamadığımız ürün: %s.</b> Bu yüzden toplam eksik olabilir.</p>' % _e(", ".join(adlar))


def _github_notu(neden):
    """Without GitHub a finished task looks like one with no PR, so the counts carry a warning."""
    if not neden:
        return ""
    return ('<p role="status"><b>GitHub\'ı okuyamadık.</b> Bu yüzden bütün grupların sayısı '
            'yanlış olabilir. Neden: %s</p>' % _e(neden))


def _saatlik_gecmis(saatler, takip=False):
    """Each row is a full clock hour. The rolling totals can include a partial hour."""
    gunler = {}
    for saat in saatler:
        an = _zaman_oku(saat["an"])
        if an is None:
            continue
        an = an.astimezone(TR)
        gunler.setdefault(an.date(), []).append(
            '<div><dt><time datetime="%s">%s</time> ile %s arası</dt><dd>%d görev</dd></div>'
            % (an.isoformat(), an.strftime("%H:%M"), (an + timedelta(hours=1)).strftime("%H:%M"), saat["adet"]))
    aciklama = ""
    if takip:
        aciklama = ('<p class="soluk">Saatlik geçmiş yalnız hâlâ bitmiş görünen görevleri sayar. '
                    'Takvim sonradan açılan görevleri bitiş gününde de gösterir.</p>')
    if not gunler:
        return '<p class="soluk">Saatlik geçmiş yok.</p>' + aciklama
    kaydirma = ' tabindex="0" role="region" aria-label="Saatlik geçmiş"' if takip else ""
    yon = ""
    if takip:
        adet = sum(len(satirlar) for satirlar in gunler.values())
        ok = ikon("caret-down")
        yon = ('<p class="gx-saat-yon" hidden>'
               f'<span class="gx-yukari" aria-hidden="true">{ok}Yukarı</span>'
               f'<span>{adet} saatlik kayıt</span>'
               f'<span class="gx-asagi" aria-hidden="true">Aşağı{ok}</span></p>')
    duzey = 3 if takip else 4
    gecmis = "".join(
        f'<div><h{duzey}>{gun_yaz(gun)}</h{duzey}><dl>{"".join(satirlar)}</dl></div>'
        for gun, satirlar in gunler.items())
    return (
        '<details class="hiz-gecmisi"><summary><span class="odak-ad">Saatlik geçmiş</span>'
        f'<span class="ok">{ikon("caret-down")}</span></summary>'
        f'<p class="soluk">Liste yalnızca tamamlanan saatleri gösterir.</p>{aciklama}'
        f'{yon}<div class="hiz-gunler"{kaydirma}>{gecmis}</div></details>')


def _hiz_ozeti(hiz, takip=False):
    """Use the measured main count and Plane windows, never PR or hourly row totals."""
    an = _zaman_oku(hiz.get("an")) if hiz else None
    if an is None:
        return "", '<p class="soluk" role="status">TaskX bu kez ölçüm alamadı.</p>'
    zaman = 'Türkiye saatiyle ölçüm zamanı <time datetime="%s">%s</time>' % (an.isoformat(), tarih_yaz(an))
    uyari = ""
    if hiz.get("eski"):
        uyari = ('<p role="status"><strong>TaskX bu kez ölçüm alamadı.</strong> '
                 'Son başarılı ölçüm gösteriliyor. %s</p>' % zaman)
    fark = hiz["ana_dal"] - hiz["baslangic"]
    degisim = "Bu sayı değişmedi."
    if fark:
        degisim = "Bu sayı %d %s %d oldu." % (abs(fark), "artarak" if fark > 0 else "azalarak", hiz["ana_dal"])
    ortalama = ("%.2f" % (hiz["son_gun"] / 24)).rstrip("0").rstrip(".").replace(".", ",")
    ana_dal = f'<p>Başlangıçta {hiz["baslangic"]} görevin kodu ana daldaydı. {degisim}</p>'
    if takip and uyari:
        ana_dal += f'<p class="soluk">Son başarılı ölçüm gösteriliyor. {zaman}</p>'
    baslik = "" if takip else "<h3>Plane’de biten görevler</h3>"
    olcum = "" if uyari else f'<p class="soluk">{zaman}</p>'
    return ana_dal, (
        f'{uyari}{baslik}<dl class="sureler">'
        f'<div><dt>Son 60 dakika</dt><dd>{hiz["son_saat"]} görev</dd></div>'
        f'<div><dt>Son 24 saat</dt><dd>{hiz["son_gun"]} görev</dd></div>'
        f'<div><dt>Son 24 saatte saatlik ortalama</dt><dd>{ortalama} görev</dd></div></dl>'
        f'{olcum}{_saatlik_gecmis(hiz["saatler"], takip)}')


def _toplam_karti(ozet):
    takip = ozet.get("hareket") is not None
    baslik = "Kodun ana dala geçişi" if takip else "Toplam ilerleme"
    p = []
    notlar = _okunamayan_notu(ozet["projeler"]) + _github_notu(ozet.get("github_hatasi"))
    okundu = all(pr["plane_okundu"] for pr in ozet["projeler"])
    if "hiz" in ozet:
        degisim, hiz = _hiz_ozeti(ozet["hiz"], takip)
        notlar += degisim
        if takip:
            p.append('<section class="hiz" aria-labelledby="gx-hiz-baslik">'
                     f'<h2 id="gx-hiz-baslik">Plane’de biten görevler</h2>{hiz}</section>')
        else:
            notlar += f'<div class="hiz">{hiz}</div>'
    p.append('<section class="ilerleme toplam" aria-labelledby="toplam-baslik">'
             f'<h2 id="toplam-baslik">{ikon("chart-donut")}{baslik}</h2><div class="gx-kod-ozeti">')
    if not ozet["toplam"]:
        p.append(f'<p><b>{_toplam_yok(okundu, "Henüz görev yok.")}</b></p>{notlar}</div></section>')
        return "".join(p)
    sayilar = ozet["sayilar"]
    eksik = not okundu or bool(ozet.get("github_hatasi"))
    ana_dal = _ana_dal_cumlesi(sayilar, ozet["toplam"], ozet["yuzde"], okundu)
    p.append(f'<p><b>{_e(ana_dal)}</b></p>{notlar}</div>')
    pr = "PR, kodu ana dala ekleme isteğidir."
    tanim = "Ana dal, ürünün asıl kodunun durduğu yerdir."
    kapsam = (f"Bu toplam {_e(_urun_adlari())} görevlerini sayar. "
              "idpass için yayına hazırlık maddeleri bu toplama girmez.")
    if takip:
        kapsam += f" {pr}"
    else:
        tanim += f" {pr}"
    tanim += " PR birleşince kod ana dala girer."
    p.append(f'<p class="soluk">{kapsam if takip else tanim}</p>')
    p.append(_serit(sayilar))
    p.append(_durum_listesi(sayilar, 3, notlu=not takip, eksik=eksik))
    if takip:
        p.append('<details class="gx-kod-notlari"><summary><span class="odak-ad">Görevler nasıl sayılıyor?</span>'
                 f'<span class="ok">{ikon("caret-down")}</span></summary>')
    p.append(f'<p class="soluk">{tanim if takip else kapsam}</p>')
    if takip:
        p.append('<dl>')
        for durum in (*GOREV_DURUMLARI, IPTAL_DURUMU):
            if sayilar.get(durum[0]):
                p.append(f'<div><dt>{_e(durum[1])}</dt><dd>{_e(durum[4])}</dd></div>')
        p.append('</dl></details>')
    p.append('</section>')
    return "".join(p)


def _aylik_ozet(hareket):
    """Gün sonunda hâlâ açık olan kayıtları aralıklardan say. Betiksiz görünüm."""
    from datetime import date

    tarih = hareket.get("son_gun") or (None if hareket.get("eski") else hareket["bugun"])
    if not tarih:
        return '<p class="gx-uyari">Henüz görev kaydı yok.</p>'
    bugun = date.fromisoformat(tarih)
    gun = bugun.replace(day=1)
    gorunen = hareket["gorevler"]
    p = ['<h2>%s %s</h2>' % (AYLAR[gun.month - 1], gun.year)]
    if hareket.get("uyari"):
        p.append('<p class="gx-uyari">%s</p>' % _e(hareket["uyari"]))
    if any(not g.get("eklenen") for g in gorunen):
        p.append('<p class="gx-uyari">Bazı görevlerin eklenme tarihi yok. Sayılar bilinen kayıtları gösterir.</p>')
    if not gorunen:
        return "".join(p) + "<p>Bu ay için görev verisi yok.</p>"
    p.append("<p>Kalan sayısı, önceki günlerden gelen açık görevleri de içerir.</p>")
    while gun <= bugun:
        tarih = gun.isoformat()
        eklenen = sum(g.get("eklenen") == tarih for g in gorunen)
        biten = sum(tarih in g["biten"] for g in gorunen)
        kalan = sum(any(a <= tarih and (not b or tarih < b) for a, b in g["araliklar"]) for g in gorunen)
        p.append(
            '<div class="gx-ozet"><b>%s</b><span data-olcu="eklenen">Eklenen +%d</span>'
            '<span data-olcu="biten">Biten −%d</span><span data-olcu="kalan">Kalan %d</span></div>'
            % (gun_yaz(gun), eklenen, biten, kalan)
        )
        gun += timedelta(days=1)
    return "".join(p)


def _takip_basligi(simdi):
    marka = (
        '<svg class="logo-isaret" viewBox="0 0 40 40" aria-hidden="true" focusable="false">'
        '<path class="logo-cizgi" d="M5 9H10L30 31H35" pathLength="1"/>'
        '<path class="logo-cizgi logo-cizgi-2" d="M5 31H10L31 9M21 9H32V20" pathLength="1"/>'
        '</svg><span class="logo-yazi">Task<span>X</span></span>'
    )
    return (
        '<div id="gx"><header class="gx-ust">'
        '<h1 class="marka">%s</h1><div class="gx-zaman">'
        '<span>Son okuma <time datetime="%s">%s</time></span>'
        '<button type="button" class="dugme" id="yenileme" aria-pressed="false" hidden>'
        '<span class="gx-durdur">%s</span><span class="gx-baslat">%s</span>'
        '<span>Yenilemeyi durdur</span></button></div></header>'
        '<div id="gx-menu" hidden></div><div id="gx-bilgi" role="status"></div>'
        % (marka, simdi.isoformat(), tarih_yaz(simdi), ikon("pause-circle"), ikon("play-circle"))
    )


SECTION_NAMES = {"genel": "overview", "kuyruk": "queues"}


def _basic_section(query):
    params = urllib.parse.parse_qs(query, keep_blank_values=True)
    if "view" not in params:
        return next((key for key in SECTION_NAMES if params.get("gorunum") == [key]), None)
    if params.get("format") == ["basic"]:
        return next((key for key, name in SECTION_NAMES.items() if params["view"] == [name]), None)
    return None


class Bolumler:
    """Keep optional sections of the same read-only page together during refresh."""

    def __init__(self, sinir=8):
        self.sinir = sinir
        self.kayitlar = OrderedDict()
        self.son = None
        self.kilit = threading.Lock()

    def sakla(self, bolumler, bilgi=""):
        veri = {ad: json.dumps(d, ensure_ascii=False).encode("utf-8") for ad, d in bolumler.items()}
        ozet = hashlib.sha256()
        for ad, icerik in veri.items():
            ozet.update(ad.encode("ascii"))
            ozet.update(icerik)
        anahtar = ozet.hexdigest()[:32]
        yollar = {ad: f"/sections/{SECTION_NAMES[ad]}.json?version={anahtar}" for ad in veri}
        with self.kilit:
            self.kayitlar[anahtar] = {SECTION_NAMES[ad]: icerik for ad, icerik in veri.items()}
            self.son = bilgi, veri
            self.kayitlar.move_to_end(anahtar)
            while len(self.kayitlar) > self.sinir:
                self.kayitlar.popitem(last=False)
        return yollar

    def yalin(self, ad):
        with self.kilit:
            if not self.son:
                return None
            bilgi, veri = self.son
        if ad not in veri:
            return None
        govde = '<p><a href="/?view=calendar">Takvime dön</a></p>' + bilgi
        return _iskelet(govde + "".join(json.loads(veri[ad]).values()))

    def oku(self, yol):
        eslesme = re.fullmatch(r"/sections/(overview|queues)\.json\?version=([a-f0-9]{32})", yol)
        if eslesme:
            ad, anahtar = eslesme.groups()
        else:
            eski = re.fullmatch(r"/bolum/([a-f0-9]{32})/(genel|kuyruk)\.json", yol)
            if not eski:
                return None
            ad, anahtar = SECTION_NAMES[eski[2]], eski[1]
        with self.kilit:
            return self.kayitlar.get(anahtar, {}).get(ad)


BOLUMLER = Bolumler()


def _filter_options(projects):
    """Keep configured account and queue links valid when their last task finishes."""
    accounts, queues = set(), []
    for project in projects:
        queue = project.get("kuyruk") or {}
        for index, server in enumerate(queue.get("sunucular") or [queue], 1):
            queues.append(f'{project["ad"]} Kuyruk {index}')
            status = (server or {}).get("durum") or {}
            accounts.update(hesap_adi(item) for item in status.get("hesaplar") or [] if item)
    return {"account": sorted(accounts), "queue": queues}


def _takip_verisi(hareket, bolumler):
    gorevler = []
    for g in hareket["gorevler"]:
        url = g.get("pr_url") or ""
        gorevler.append(dict(
            g, pr_url=url if GITHUB_RE.fullmatch(url) else "",
            hesap=hesap_adi(g.get("hesap")) if g.get("hesap") else "",
        ))
    durumlar = {d[0]: d[1] for d in GOREV_DURUMLARI}
    durumlar.update(iptal="İptal edildi", kabul="Kabul edildi", inceleme="İncelemede")
    return json_gom(dict(hareket, gorevler=gorevler, durumlar=durumlar, kodlar=PR_ETIKETI,
                         asamalar=SURE_ASAMALARI, bolumler=bolumler, genis=GENIS_YOL,
                         pivotJs=PIVOT_JS_YOL, pivotCss=PIVOT_CSS_YOL))


def plane_sayfa(ozet, simdi):
    hareket = ozet.get("hareket")
    takip = hareket is not None
    if takip:
        p = [_takip_basligi(simdi)]
    else:
        p = [
            '<header class="ust"><div><h1 class="marka">' + LOGO + '</h1>'
            '<p class="soluk">Bu sayfa %s görevlerinin ilerlemesini gösterir. '
            'Görev listesi Plane\'den, kuyruk bilgisi Temporal\'dan, PR bilgisi GitHub\'dan gelir.</p></div>'
            '<div><p class="soluk zaman">%sSon okuma: %s. Sayfa her dakika kendini yeniler. '
            'Bir bölüm açıkken sayfa yenilenmez.</p>'
            '<button type="button" class="dugme" id="yenileme" aria-pressed="false" hidden>%s'
            "<span>Otomatik yenilemeyi durdur</span></button></div></header>"
            % (_e(_urun_adlari()), ikon("clock"), _e(tarih_yaz(simdi)), ikon("pause-circle"))
        ]
    for hata in ozet.get("hatalar") or []:
        p.append('<div class="bant pastel-gul" role="status">%s<p>%s</p></div>' % (ikon("warning-circle"), _e(hata)))
    if takip:
        bilgi = '<p>Son okuma %s</p>' % _e(tarih_yaz(simdi)) + "".join(p[1:])
        if hareket.get("uyari"):
            bilgi += '<p role="status">%s</p>' % _e(hareket["uyari"])
        p.append(
            '<div id="gx-takvim">%s</div><div id="gx-kanban" hidden></div><div id="gx-liste" hidden></div>'
            '<div id="gx-genel" hidden><div id="gx-dagilim"></div><div id="gx-toplam"></div>'
            '<div id="gx-urunler"></div></div><div id="gx-kuyruk" hidden></div>'
            '<div id="gx-pivot" hidden></div>' % _aylik_ozet(hareket)
        )
        ana_sayfa, p = p, []
    p.append(_toplam_karti(ozet))
    if takip:
        toplam, p = "".join(p), []
    kuyruklar = []
    ipucu = next((pr["ad"] for pr in ozet["projeler"] if pr["toplam"]), None)
    for sira, pr in enumerate(ozet["projeler"]):
        ad = _e(pr["ad"])
        p.append(f'<section class="proje" aria-labelledby="proje-{ad}" data-urun="{ad}">')
        if takip:
            if not pr["plane_okundu"]:
                durum = "Plane verisi eksik."
            elif pr.get("yayin"):
                durum = f'Yayına hazırlık için {len(pr["yayin"])} madde'
            else:
                durum = f'{pr["toplam"]} geliştirme görevi'
            p.append('<details class="gx-urun-detay"><summary class="kart-ozeti">'
                     f'<h2 id="proje-{ad}">{ikon("cpu")}<span class="odak-ad">{ad}</span></h2>'
                     f'<span class="soluk">{_e(pr["aciklama"])}</span><span>{_e(durum)}</span>'
                     f'<span class="ok">{ikon("caret-down")}</span></summary>')
        else:
            p.append(f'<h2 id="proje-{ad}">{ikon("cpu")}{ad}</h2><p class="soluk">{_e(pr["aciklama"])}</p>')
        if pr["ad"] == "idpass" and not pr["plane_okundu"]:
            p.append('<p role="status">Yayın maddeleri şu an okunamıyor.%s</p>' % (
                " Aşağıdaki sayı yalnız önceki görevleri kapsar." if pr["toplam"] else ""))
        if pr.get("yayin"):
            p.append(_yayin_html(pr["yayin"], simdi))
        if pr.get("yayin") and pr["toplam"]:
            p.append('<details class="onceki">%s<div class="icerik">%s</div></details>' % (
                _kapali_kart('<h3 class="odak-ad">Önceki geliştirme görevleri</h3>', pr["sayilar"], pr["toplam"], pr["yuzde"]),
                _urun_gorevleri(pr, simdi, 4, pr["ad"] == ipucu)))
        elif not pr.get("yayin"):
            p.append(_urun_gorevleri(pr, simdi, 3, pr["ad"] == ipucu))
        kuyruk = _kuyruk_bolumu(pr["kuyruk"], aciklama=not takip and sira == 0, baslik=not takip)
        if takip:
            p.append("</details>")
            kuyruklar.append(
                '<section class="proje" data-urun="%s"><h2>%s</h2>%s</section>' % (ad, ad, kuyruk)
            )
        else:
            p.append(kuyruk)
        p.append("</section>")
    if not takip and ozet.get("takvim"):
        basliklar = {g["kimlik"]: g["baslik"] for pr in ozet["projeler"] for g in pr["gorevler"]}
        for pr in ozet["projeler"]:
            for g in pr.get("yayin", []):
                basliklar[g["plane_kimlik"]] = "%s %s" % (g["kimlik"], g["baslik"])
        p.append(takvim_html(ozet["takvim"], basliklar))
    p.append(
        '<p class="soluk" style="margin-top: var(--bosluk-4)">Arşivdeki görevlerin kodu ana daldadır. '
        "Bu yüzden arşivdeki görevler “Ana dalda” sayılır.</p>"
    )
    if takip:
        kuyruk_html = (
            '<h2>Kuyruklar ve hesaplar</h2>'
            '<p>Kuyruk, görevleri hesaplara dağıtır. Burada yalnız ürün filtresi geçerlidir.</p>'
            '<div class="gx-kuyruklar">%s</div>' % "".join(kuyruklar)
        )
        bolumler = BOLUMLER.sakla({
            "genel": {"gx-toplam": toplam, "gx-urunler": "".join(p)},
            "kuyruk": {"gx-kuyruk": kuyruk_html},
        }, bilgi)
        projects = ozet["projeler"]
        tracking = dict(hareket, urunler=[pr["ad"] for pr in projects], filterOptions=_filter_options(projects))
        p = ana_sayfa
        p.append(
            '<noscript><ul><li><a href="/?view=overview&amp;format=basic">Genel bakış</a></li>'
            '<li><a href="/?view=queues&amp;format=basic">Kuyruklar</a></li></ul></noscript>'
            '<script type="application/json" id="gx-veri">%s</script></div>'
            % _takip_verisi(tracking, bolumler)
        )
    return _iskelet("".join(p), takip=takip)


CSS += """
.proje { margin-top: var(--bosluk-4); }
.proje > h2, .takvim > h2, .ilerleme.toplam > h2 { margin: 0; font-size: var(--boy-bolum); line-height: 1.3; }
.proje > h2 + p { margin-top: var(--bosluk-1); }
.takvim > h2 { margin-bottom: var(--bosluk-1); }
.proje .bant { margin-bottom: var(--bosluk-2); }
.proje h3 { margin-top: var(--bosluk-3); font-size: var(--boy-alt); }
.ilerleme h2 { margin-top: 0; }
.seviye summary { min-height: var(--boy-dokunma); }
.kart-ozeti { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 0 var(--bosluk-1); }
.kart-ozeti > * { grid-column: 1; }
.kart-ozeti > .ok { grid-column: 2; grid-row: 1; }
[data-klavye] .dugme:focus-visible > span, [data-klavye] .gun:focus-visible .gun-no,
[data-klavye] summary:focus-visible .odak-ad { text-decoration: underline 3px; text-underline-offset: 0.25em; }
[data-klavye] .kapat:focus-visible .ikon { box-shadow: 0 3px 0 currentColor; }
.seviye .icerik { padding: 0; }
.seviye .liste { box-shadow: none; border-radius: 0 0 var(--yaricap) var(--yaricap); }
.hesaplar { margin-bottom: var(--bosluk-3); }
.hesaplar p { margin-bottom: var(--bosluk-1); }
:root { --boy-bolum: 1.375rem; --genislik-ad: 7rem; --yaricap-isaret: 4px; --boy-isaret: 1rem; --bosluk-serit: 2px; --bosluk-serit-grup: 0.75rem;
  --boy-serit: 1.5rem; --boy-serit-ince: 0.75rem; --boy-serit-en-az: 6px; }
.proje .hap { max-width: 100%; }
.hesaplar .satir { display: flex; flex-wrap: wrap; gap: var(--bosluk-1); }
.proje h4 { font-size: var(--boy-govde); margin: var(--bosluk-2) 0 var(--bosluk-1); }
.ilerleme.toplam { grid-template-columns: minmax(0, 1fr); }
.toplam > p { margin: 0; }
.toplam .grup-serit { margin-bottom: 0; }
.hiz h3 { font-size: var(--boy-alt); }
.hiz .sureler { grid-template-columns: repeat(auto-fit, minmax(min(100%, var(--hiz-sutun)), 1fr)); }
.hiz .sureler dd { font-size: var(--boy-alt); color: var(--koyu-nane); }
.hiz .soluk { margin: var(--bosluk-1) 0 0; }
.hiz-gecmisi { box-shadow: none; }
.hiz-gecmisi > summary { color: var(--koyu-gok); font-weight: 600; align-items: center;
  min-height: var(--boy-dokunma); padding: var(--bosluk-1) 0;
  transition: color var(--sure-cekme) var(--egri); }
@media (hover: hover) { .hiz-gecmisi > summary:hover { color: var(--murekkep); } }
.hiz-gecmisi > summary:active { color: var(--koyu-lavanta); }
.hiz-gunler { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, var(--hiz-gun)), 1fr));
  gap: var(--bosluk-2) var(--bosluk-4); margin-top: var(--bosluk-2); }
.hiz-gunler h3, .hiz-gunler h4 { margin: 0 0 var(--bosluk-1); }
.hiz-gunler dl { margin: 0; font-variant-numeric: tabular-nums; }
.hiz-gunler dl > div { display: flex; flex-wrap: wrap; justify-content: space-between;
  gap: 0 var(--bosluk-1); padding-block: var(--bosluk-1); }
.hiz-gunler dd { margin: 0; font-weight: 600; }
.grup-serit { display: flex; gap: var(--bosluk-serit-grup); height: var(--boy-serit); margin: var(--bosluk-2) 0 var(--bosluk-3); }
.grup-serit.ince { height: var(--boy-serit-ince); margin: var(--bosluk-1) 0; }
.serit-grup { display: flex; gap: var(--bosluk-serit); flex-basis: 0; min-width: min-content;
  border-radius: var(--yaricap-isaret); overflow: hidden; }
.serit-grup > span { flex-basis: 0; min-width: var(--boy-serit-en-az); }
.gruplar { container-type: inline-size; }
.gruplar-ic { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--bosluk-3) var(--bosluk-4); }
@container (min-width: 44rem) { .gruplar-ic { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
.sayi { font-variant-numeric: tabular-nums; }
.grup .grup-baslik, .seviye .grup-baslik { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 var(--bosluk-1); margin: 0;
  font-size: var(--boy-alt); line-height: 1.3; }
.grup .grup-baslik .sayi { font-size: var(--boy-sayi); line-height: 1.1; }
.seviye .grup-baslik { padding: var(--bosluk-2) var(--bosluk-2) 0; }
.grup .grup-not { margin: 0; }
.yayin-gruplari .grup-baslik:not(:last-child) { margin-bottom: var(--bosluk-1); }
.grup > .durumlar { margin-top: var(--bosluk-1); }
.durumlar { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--bosluk-1); }
.durum { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 0 var(--bosluk-1); flex: 1; min-width: 0; }
.durum .renk { width: var(--boy-isaret); height: var(--boy-isaret); border-radius: var(--yaricap-isaret); flex: none;
  margin-top: 0.25rem; }
.durum .sayi { flex: none; min-width: calc(var(--basamak, 1) * 1ch); text-align: right; }
.durum .ad { flex: 1 1 var(--genislik-ad); min-width: 0; overflow-wrap: break-word; }
.durum small { display: block; color: var(--soluk); font-size: var(--boy-kucuk); font-weight: 400; }
.grup-ozeti { display: flex; flex-wrap: wrap; gap: 0 var(--bosluk-3); }
.grup-kisa.sifir { color: var(--soluk); }
.yayin-gruplari { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--bosluk-3); margin-bottom: var(--bosluk-3); }
.acik-durum { background: var(--yuzey-kart); border-radius: var(--yaricap); box-shadow: var(--golge); }
.acik-durum > .durum { padding: var(--bosluk-2) var(--bosluk-2) 0; }
.acik-durum .liste, .bitenler .liste { box-shadow: none; }
details + .acik-durum, .acik-durum + details { margin-top: var(--bosluk-1); }
.bitenler { background: transparent; box-shadow: none; }
.bitenler > summary { align-items: center; }
.bitenler .grup-baslik { padding: 0; }
.onceki > .icerik { padding: var(--bosluk-1) var(--bosluk-2) var(--bosluk-2); }
.onceki summary h3 { margin: 0; }
.onceki .seviye { background: var(--yuzey); box-shadow: none; }
:root { --sure-logo: 600ms; --sure-logo-ara: 300ms; --boy-logo: 2.5rem; --kalinlik-logo: 4.5; }
.marka { display: flex; align-items: center; gap: var(--bosluk-1); }
.logo-isaret { width: var(--boy-logo); height: var(--boy-logo); flex: none;
  transition: transform var(--sure-cekme) var(--egri); }
.marka:hover .logo-isaret { transform: rotate(-8deg); }
.logo-zemin { fill: var(--koyu-gok); }
.logo-cizgi { fill: none; stroke: var(--yuzey-kart); stroke-width: var(--kalinlik-logo); stroke-linecap: round;
  stroke-dasharray: 1; stroke-dashoffset: 1; animation: logo-ciz var(--sure-logo) var(--egri) forwards; }
.logo-cizgi-2 { stroke: var(--pastel-limon); animation-delay: var(--sure-logo-ara); }
@keyframes logo-ciz { from { stroke-dashoffset: 1; } to { stroke-dashoffset: 0; } }
.logo-yazi { letter-spacing: -0.01em; }
.logo-yazi span { color: var(--koyu-gok); }
.proje { overflow-wrap: break-word; }
.proje .liste a { min-height: var(--boy-dokunma); }
.takvim { margin-top: var(--bosluk-4); }
.takvim h3 { margin-top: var(--bosluk-3); }
.gunler { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 4px; }
.gun-adi { text-align: center; font-size: var(--boy-kucuk); color: var(--soluk); font-weight: 600; }
.gun { width: 100%; min-height: 4rem; display: flex; flex-direction: column; align-items: center; gap: 2px;
  padding: 0.375rem 0 0.25rem; border-radius: var(--yaricap-cubuk); background: var(--yuzey-kart); color: var(--murekkep);
  font: inherit; border: 0; }
span.gun { color: var(--soluk); background: transparent; }
button.gun { cursor: pointer; box-shadow: var(--golge); -webkit-tap-highlight-color: transparent;
  transition: transform var(--sure-cekme) var(--egri), background-color var(--sure-cekme) var(--egri); }
button.gun:hover { background: var(--pastel-gok); }
button.gun:active { transform: scale(0.96); }
button.gun:focus { outline: none; }
[data-klavye] button.gun:focus-visible { background: var(--odak-zemin); }
@media (forced-colors: active) { [data-klavye] button.gun:focus-visible { outline: 2px solid CanvasText; } }
.gun.bugun { background: var(--pastel-limon); font-weight: 700; }
.gun-no { font-size: var(--boy-govde); line-height: 1.2; }
.gun-sayi { margin-top: auto; font-size: var(--boy-kucuk); color: var(--soluk); line-height: 1.2; }
.ay-ozet { margin: var(--bosluk-2) 0 0; padding-left: var(--bosluk-3); }
.takvim .gunler { max-width: 36rem; }
.ay { margin-top: var(--bosluk-2); }
.ay summary { min-height: var(--boy-dokunma); font-weight: 600; }
.pencere-govde h3 { display: flex; align-items: center; gap: var(--bosluk-1); margin-top: var(--bosluk-3); }
.pencere-govde h3:first-child { margin-top: var(--bosluk-1); }
@media (prefers-reduced-motion: reduce) {
  .logo-cizgi { animation-duration: 1ms; animation-delay: 0ms; }
  .logo-isaret, button.gun, .hiz-gecmisi > summary { transition-duration: 1ms; }
}
"""


# ---- Server -------------------------------------------------------------

_GITHUB = {"zaman": 0.0, "veri": {}}
_KILIT = threading.Lock()
GITHUB_SURE = 300
CSP = (
    "default-src 'none'; script-src 'self' %s; style-src 'self' 'unsafe-inline'; img-src data:; font-src 'self'; "
    "connect-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    % " ".join("'%s'" % betik_ozeti(b) for b in (KLAVYE_JS, GRAFIK_JS, YENILEME_JS, CEKME_JS, LISTE_JS, GORUNUM_JS))
)
KUYRUK_ZAMAN_ASIMI = 10


def _github_oku():
    with _KILIT:
        if time.time() - _GITHUB["zaman"] < GITHUB_SURE:
            return _GITHUB["veri"]
        sorgu = os.environ.get("TQ_GITHUB_ARAMA", "is:pr author:karacaismail created:>=2026-12-22")
        sonuc = {}
        try:
            for sayfa_no in (1, 2, 3):
                url = "https://api.github.com/search/issues?" + urllib.parse.urlencode(
                    {"q": sorgu, "per_page": 100, "page": sayfa_no}
                )
                istek = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "taskx"})
                with urllib.request.urlopen(istek, timeout=10) as yanit:
                    arama = json.load(yanit)
                sonuc.update(pr_durumlari(arama))
                if len(arama.get("items", [])) < 100:
                    break
        except Exception as e:  # GitHub is optional; the page still shows the queue.
            print("GitHub okunamadı: %s" % e, file=sys.stderr, flush=True)
            sonuc = _GITHUB["veri"]
        _GITHUB.update(zaman=time.time(), veri=sonuc)
        return sonuc


async def _kuyruk_oku():
    from temporalio.client import Client

    c = await Client.connect(os.environ["TQ_TEMPORAL"], namespace=os.environ.get("TQ_NAMESPACE", "agentix"))
    return await c.get_workflow_handle(os.environ.get("TQ_KUYRUK", "agentix-urun-v1")).query("durum")


KUYRUK_SURESI = 6
PLANE_SURE = 60
_PLANE = {"zaman": 0.0, "veri": None, "hatalar": [], "kimlikler": {}}
_PULL = {"zaman": 0.0, "pulls": {}, "son": {}}
_PLANE_KILIT = threading.Lock()
_PULL_KILIT = threading.Lock()
# Separate pools keep requests waiting on the cache locks out of project reads.
_KAYNAK = ThreadPoolExecutor(max_workers=2)
_PROJE = ThreadPoolExecutor(max_workers=3)


def _plane_istek(yol):
    with open(os.environ.get("TQ_PLANE_ANAHTAR", "/veri/plane.anahtar"), encoding="utf-8") as f:
        anahtar = f.read().strip()
    istek = urllib.request.Request(os.environ["TQ_PLANE_URL"].rstrip("/") + yol,
                                   headers={"X-Api-Key": anahtar, "Accept": "application/json"})
    with urllib.request.urlopen(istek, timeout=15) as yanit:
        return json.load(yanit)


def _plane_hepsi(yol):
    sonuc, imlec = [], None
    for _ in range(20):
        cevap = _plane_istek(yol + ("&" if "?" in yol else "?") + "per_page=100" + ("&cursor=" + imlec if imlec else ""))
        if isinstance(cevap, list):
            return cevap
        if not isinstance(cevap, dict) or not isinstance(cevap.get("results"), list):
            raise ValueError("Plane görev listesi eksik.")
        sonuc.extend(cevap["results"])
        if not cevap.get("next_page_results"):
            break
        if not cevap.get("next_cursor"):
            raise ValueError("Plane sayfası eksik.")
        imlec = cevap["next_cursor"]
    else:
        raise ValueError("Plane sayfa sınırı aşıldı.")
    return sonuc


def _plane_proje(alan, ad, onek, proje_id):
    yol = "/api/v1/workspaces/%s/projects/%s" % (alan, proje_id)
    durumlar = {d["id"]: d["name"] for d in _plane_hepsi(yol + "/states/")}
    etiketler = {e["id"]: e["name"] for e in _plane_hepsi(yol + "/labels/")}
    isler = {}
    for i in _plane_hepsi(yol + "/issues/"):
        if not durumlar.get(i.get("state")):
            raise ValueError("Plane görev durumu eksik.")
        kimlik = i.get("external_id") or "%s-P%s" % (onek, i.get("sequence_id"))
        if (ad == "idpass" and i.get("external_source") == "idpass-release"
                and re.fullmatch(r"IP-[BUPSEF]\d+", kimlik) and i.get("sequence_id")):
            isler["ID-P%s" % i["sequence_id"]] = {
                "yayin": kimlik, "baslik": i.get("name") or "",
                "durum": durumlar.get(i.get("state")), "bitti": i.get("completed_at")}
            continue
        if not str(kimlik).startswith(onek + "-"):
            continue
        asama = ""
        for e in i.get("labels") or []:
            e_ad = etiketler.get(e if isinstance(e, str) else (e or {}).get("id"))
            if e_ad in SEVIYELER:
                asama = e_ad
        isler[kimlik] = {"durum": durumlar.get(i.get("state")), "asama": asama, "baslik": i.get("name") or "",
                         "bitti": i.get("completed_at")}
    return isler


def plane_kimlikleri(projects):
    """Project name -> Plane id. Plane allows no "-" in a name, so the identifier (CW) also counts."""
    ids = {p["name"]: p["id"] for p in projects}
    for ad, onek, _ in PROJELER:
        for p in projects:
            if p.get("identifier") == onek:
                ids.setdefault(ad, p["id"])
    return ids


def _plane_oku():
    """Plane items of both products. A minute-old answer is reused."""
    with _PLANE_KILIT:
        if _PLANE["veri"] is not None and time.time() - _PLANE["zaman"] < PLANE_SURE:
            return _PLANE["veri"], _PLANE["hatalar"]
        alan = os.environ.get("TQ_PLANE_ALAN", "agentix")
        veri, hatalar = {}, []
        try:
            if not _PLANE["kimlikler"]:
                _PLANE["kimlikler"] = plane_kimlikleri(_plane_hepsi("/api/v1/workspaces/%s/projects/" % alan))
        except Exception as e:
            hatalar.append("Plane okunamadı. Neden: %s" % hata_metni(e))
        okumalar = {
            ad: _PROJE.submit(_plane_proje, alan, ad, onek, _PLANE["kimlikler"][ad])
            for ad, onek, _ in PROJELER if ad in _PLANE["kimlikler"]
        }
        for ad, _, _ in PROJELER:
            if ad not in okumalar:
                veri[ad] = None
                continue
            son_iyi = _PLANE.setdefault("son_iyi", {})
            try:
                veri[ad] = okumalar[ad].result()
                son_iyi[ad] = (veri[ad], datetime.now(TR))
            except Exception as e:
                # Plane limits each key per minute. A bulk change can use up the limit.
                # The last good read stays on the page until Plane answers again.
                if ad in son_iyi:
                    veri[ad] = son_iyi[ad][0]
                    hatalar.append("%s için eski Plane verileri gösteriliyor. Son başarılı okuma %s. Neden: %s"
                                   % (ad, tarih_yaz(son_iyi[ad][1]), hata_metni(e)))
                else:
                    veri[ad] = None
                    hatalar.append("Plane okunamadı: %s. Neden: %s" % (ad, hata_metni(e)))
        _PLANE.update(zaman=time.time(), veri=veri, hatalar=hatalar)
        return veri, hatalar


def _pull_oku():
    """Task PRs of both repositories. The first read takes every page; later reads stop at known PRs."""
    with _PULL_KILIT:
        yol = os.environ.get("TQ_PR_VERI")
        if yol:
            try:
                with open(yol, encoding="utf-8") as f:
                    kayit = os.fstat(f.fileno())
                    if kayit.st_size < 16 * 1024 * 1024 and 0 <= time.time() - kayit.st_mtime < 600:
                        veri = json.load(f)
                        if veri.get("surum") == 1 and isinstance(veri.get("pulls"), dict) and veri["pulls"]:
                            return pull_haritasi(veri["pulls"].values()), None
            except (OSError, ValueError, AttributeError, TypeError):
                pass
        if _PULL["zaman"] and time.time() - _PULL["zaman"] < GITHUB_SURE:
            return pull_haritasi(_PULL["pulls"].values()), _PULL.get("hata")
        hata = None
        for depo in os.environ.get("TQ_DEPOLAR", "atonota/corecore,atonota/idpass,atonota/corecore-web").split(","):
            son = _PULL["son"].get(depo)
            yeni_son = son
            try:
                for sayfa_no in range(1, 11):
                    url = "https://api.github.com/repos/%s/pulls?%s" % (depo, urllib.parse.urlencode(
                        {"state": "all", "sort": "updated", "direction": "desc", "per_page": 100, "page": sayfa_no}))
                    istek = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                                 "User-Agent": "taskx"})
                    with urllib.request.urlopen(istek, timeout=10) as yanit:
                        liste = json.load(yanit)
                    for p in liste:
                        _PULL["pulls"][p.get("html_url")] = {k: p.get(k) for k in (
                            "html_url", "number", "state", "merged_at", "created_at", "closed_at", "title")}
                        _PULL["pulls"][p.get("html_url")]["base"] = {"ref": (p.get("base") or {}).get("ref")}
                        _PULL["pulls"][p.get("html_url")]["head"] = {"ref": (p.get("head") or {}).get("ref")}
                    if liste and (yeni_son is None or liste[0].get("updated_at", "") > yeni_son):
                        yeni_son = max(yeni_son or "", liste[0].get("updated_at", ""))
                    if len(liste) < 100 or (son and liste and liste[-1].get("updated_at", "") < son):
                        break
                _PULL["son"][depo] = yeni_son
            except Exception as e:  # GitHub is optional; Plane still gives the states.
                hata = hata_metni(e)
                print("GitHub okunamadı: %s. Neden: %s" % (depo, hata), file=sys.stderr, flush=True)
        _PULL.update(zaman=time.time(), hata=hata)
        return pull_haritasi(_PULL["pulls"].values()), hata


async def _bir_kuyruk(adres, akis):
    from temporalio.client import Client, WorkflowExecutionStatus

    c = await Client.connect(adres, namespace=os.environ.get("TQ_NAMESPACE", "agentix"))
    h = c.get_workflow_handle(akis)
    ds = await h.describe()
    if ds.status != WorkflowExecutionStatus.RUNNING:
        return {"durum": None, "hata": None, "kapali": ds.status.name if ds.status else "COMPLETED"}
    return {"durum": await h.query("durum"), "hata": None, "kapali": None}


async def _kuyruklari_oku(ayar):
    async def biri(ad, adres, akis):
        try:
            return ad, await asyncio.wait_for(_bir_kuyruk(adres, akis), KUYRUK_SURESI)
        except Exception as e:
            return ad, {"durum": None, "hata": hata_metni(e), "kapali": None}

    results = await asyncio.gather(*(biri(k["proje"], k["adres"], k["akis"]) for k in ayar))
    queues = dict(results)
    # A project can run on both Temporal servers. Each server keeps its own band.
    for project in dict.fromkeys(p for p, _ in results):
        servers = [q for p, q in results if p == project]
        if len(servers) < 2:
            continue
        states = [q.get("durum") or {} for q in servers]
        combined = {key: list(dict.fromkeys(x for state in states for x in state.get(key, [])))
                    for key in ("hesaplar", "dolu_hesaplar", "calisan")}
        combined["calisan_ayrinti"] = [job for state in states for job in state.get("calisan_ayrinti", [])]
        queues[project] = {"sunucular": servers, "durum": combined}
    return queues


def _onayli():
    try:
        with open(os.environ.get("TQ_GOREVLER", "/veri/gorevler.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _sureleri_oku():
    """Read the optional snapshot once per request, independently of task status."""
    try:
        yol = os.environ.get("TQ_SURELER", "/veri/sureler.json")
        with open(yol, encoding="utf-8") as f:
            veri = json.load(f)
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(veri, dict):
        return {}
    surum = veri.get("surum")
    if type(surum) is not int or surum != 1:
        return {}
    gorevler = veri.get("gorevler")
    return gorevler if isinstance(gorevler, dict) else {}


def _arsiv():
    """Archived Plane tasks. Plane's public API does not list them; arsiv_disa.sh writes this file."""
    try:
        with open(os.environ.get("TQ_ARSIV", "/veri/arsiv.json"), encoding="utf-8") as f:
            veri = json.load(f)
        return veri if isinstance(veri, list) else None
    except (OSError, ValueError):
        return None


def olcum_ekle(ozet, yol, simdi, plane, arsiv, olaylar, hatalar, gh_hata):
    ozet["hiz"] = None
    if (hatalar or gh_hata or arsiv is None or not ozet["toplam"]
            or not all(plane.get(ad) for ad, _, _ in PROJELER)
            or any(not i.get("durum") or (i["durum"] == "Done" and not i.get("bitti"))
                   for grup in plane.values() for i in grup.values())):
        ozet["hiz"] = hiz.son(yol, simdi.tzinfo)
        return
    try:
        ozet["hiz"] = hiz.olc(yol, simdi, olaylar, ozet["sayilar"].get("ana_dal", 0))
    except (OSError, TypeError, ValueError, OverflowError, sqlite3.Error) as exc:
        print("TaskX ölçümü kaydedilemedi", type(exc).__name__, flush=True)
        ozet["hiz"] = hiz.son(yol, simdi.tzinfo)


def _plane_kaynagi(yerel, taze):
    # One snapshot keeps the board and calendar in sync without paging the API.
    if yerel and taze:
        return yerel, []
    plane, hatalar = _plane_oku()
    if yerel and hatalar:
        # Keep one consistent timestamp. The errors disqualify this hourly sample.
        return yerel, hatalar
    return plane, hatalar


def _kaynak_uyarilari(yerel, hatalar):
    # A complete but stale snapshot already has its own dated warning.
    if not yerel:
        return list(hatalar)
    return [hata for hata in hatalar if "HTTP Error 429:" not in hata]


def plane_govdesi(simdi):
    ayar = json.loads(os.environ["TQ_KUYRUKLAR"])
    kaynak = os.environ.get("TQ_HAREKET")
    veri = takvim_hareketi.oku(kaynak, simdi) if kaynak else None
    yerel = takvim_hareketi.ayrintilar(veri)
    taze = yerel and not takvim_hareketi.eski_mi(veri, simdi)
    p = _KAYNAK.submit(_plane_kaynagi, yerel, taze)
    gh = _KAYNAK.submit(_pull_oku)
    kuyruklar = asyncio.run(_kuyruklari_oku(ayar))
    plane, hatalar = p.result()
    prler, gh_hata = gh.result()
    onayli = _onayli()
    sureler = _sureleri_oku()
    ozet = ilerleme_topla(onayli, plane, kuyruklar, prler, sureler=sureler)
    ozet["hatalar"] = _kaynak_uyarilari(yerel, hatalar)
    ozet["github_hatasi"] = gh_hata
    arsiv = _arsiv()
    olaylar = bitis_olaylari(plane, arsiv)
    ozet["takvim"] = takvim_verisi(olaylar, simdi)
    if kaynak:
        if veri:
            kayit = ozet
            if yerel and plane is not yerel:
                # Later API results cannot change the state of a historical snapshot.
                kayit = ilerleme_topla(onayli, yerel, kuyruklar, prler, sureler=sureler)
            ozet["hareket"] = takvim_hareketi.birlestir(kayit, veri, simdi, SEVIYE_ADI)
        if not ozet.get("hareket"):
            ozet["hatalar"].append(
                "Görev geçmişi okunamadı. Takvim yalnız hâlen bitmiş görevleri gösteriyor."
            )
    if yol := os.environ.get("TQ_HIZ_DB"):
        an = datetime.fromisoformat(veri["an"]).astimezone(TR) if taze else simdi
        olcum_ekle(ozet, yol, an, plane, arsiv, olaylar, hatalar or not onayli, gh_hata)
    return plane_sayfa(ozet, simdi)


def _takvim_kaydi():
    try:
        kayit = os.stat(os.environ["TQ_HAREKET"])
        return kayit.st_ino, kayit.st_mtime_ns, datetime.now(TR).date()
    except (KeyError, OSError):
        return None


class Sayfa:
    def __init__(self):
        self.son = (0, None, None)
        self.kilit = threading.Lock()

    def al(self, yenile=False):
        zaman, govde, takvim = self.son
        if (not yenile and govde is not None and time.monotonic() - zaman < 130
                and takvim == _takvim_kaydi()):
            return govde
        with self.kilit:
            kayit = _takvim_kaydi()
            if not yenile and self.son[0] != zaman and self.son[2] == kayit:
                return self.son[1]
            govde = plane_govdesi(datetime.now(TR))
            self.son = (time.monotonic(), govde, kayit)
            return govde

    def izle(self):
        try:
            for _ in hiz.degisimler(os.environ["TQ_SURELER"]):
                try:
                    self.al(yenile=True)
                except Exception as exc:
                    print("TaskX yenilenemedi", type(exc).__name__, flush=True)
        except (AttributeError, OSError) as exc:
            print("TaskX yalnız sayfa açıldığında ölçer", type(exc).__name__, flush=True)


_SAYFA = Sayfa()


def _basliklar():
    try:
        with open(os.environ.get("TQ_BASLIKLAR", "/veri/basliklar.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def aktar(veri, kabul):
    for tur in kabul.lower().split(","):
        if re.fullmatch(r"gzip(?:\s*;\s*q=(?:1(?:\.0{0,3})?|0\.\d{1,3}))?", tur.strip()):
            if "=" not in tur or float(tur.split("=")[1]) > 0:
                return gzip.compress(veri, compresslevel=3), "gzip"
    return veri, None


class Isleyici(BaseHTTPRequestHandler):
    def _gonder(self, veri, tur, onbellek):
        self.send_response(200)
        self.send_header("Content-Type", tur)
        self.send_header("Cache-Control", onbellek)
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("X-Content-Type-Options", "nosniff")
        if tur.startswith(("text/html", "text/css", "text/javascript", "application/json")):
            veri, kod = aktar(veri, self.headers.get("Accept-Encoding", ""))
            self.send_header("Vary", "Accept-Encoding")
            if kod:
                self.send_header("Content-Encoding", kod)
        self.send_header("Content-Length", str(len(veri)))
        self.end_headers()
        try:
            self.wfile.write(veri)
        except (BrokenPipeError, ConnectionResetError):
            pass  # The browser closed the page before the response finished.

    def _bulunamadi(self):
        veri = "Sayfa bulunamadı.".encode("utf-8")
        self.send_response(404)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(veri)))
        self.end_headers()
        self.wfile.write(veri)

    def do_GET(self):
        istek = urllib.parse.urlsplit(self.path)
        if istek.path in EK_DOSYALAR:
            veri, tur = EK_DOSYALAR[istek.path]
            self._gonder(veri, tur + "; charset=utf-8", "public, max-age=31536000, immutable")
            return
        if istek.path.startswith(("/sections/", "/bolum/")):
            veri = BOLUMLER.oku(self.path)
            if veri is None:
                self._bulunamadi()
            else:
                self._gonder(veri, "application/json; charset=utf-8", "no-store")
            return
        yol = statik_dosya(self.path)
        if yol:
            try:
                with open(yol, "rb") as f:
                    veri = f.read()
            except OSError:
                self._bulunamadi()
                return
            self._gonder(veri, STATIK_IZINLI[os.path.basename(yol)], "public, max-age=86400")
            return
        if urllib.parse.urlsplit(self.path).path not in ("/", "/index.html"):
            self._bulunamadi()
            return
        simdi = datetime.now(TR)
        try:
            if os.environ.get("TQ_KUYRUKLAR"):
                govde = _SAYFA.al() if os.environ.get("TQ_HIZ_DB") else plane_govdesi(simdi)
                section = _basic_section(istek.query)
                if section and 'id="gx-veri"' in govde:
                    govde = BOLUMLER.yalin(section) or govde
            else:
                d = asyncio.run(asyncio.wait_for(_kuyruk_oku(), KUYRUK_ZAMAN_ASIMI))
                govde = sayfa(d, _basliklar(), _github_oku(), simdi, sureler=_sureleri_oku())
        except Exception as e:
            govde = hata_sayfasi("Neden: %s" % hata_metni(e), simdi)
        self._gonder(govde.encode("utf-8"), "text/html; charset=utf-8", "no-store")

    def log_message(self, fmt, *args):
        pass


def main():
    port = int(os.environ.get("TQ_TASKX_PORT", "8080"))
    if all(os.environ.get(k) for k in ("TQ_KUYRUKLAR", "TQ_HIZ_DB", "TQ_SURELER")):
        threading.Thread(target=_SAYFA.izle, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", port), Isleyici).serve_forever()


if __name__ == "__main__":
    main()
