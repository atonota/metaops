"""TaskX: read-only Turkish progress app for the Agentix task queue.

Every page load reads the queue state from Temporal and the PR states from
GitHub. Nothing runs on a timer on the server: a GitHub answer is reused for
five minutes so the public search limit is not hit. The page cannot change
the queue.

The page works without JavaScript. With JavaScript, ECharts draws the charts.
ECharts and the Phosphor icons are served from this container; the page makes
no request to another site.
"""

import asyncio
import base64
import hashlib
import html
import json
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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
  --odak-zemin: #fde7a6;
  --yazi: Outfit, system-ui, -apple-system, "Segoe UI", sans-serif;
  --boy-govde: max(16px, 1rem); --boy-kucuk: max(14px, 0.9375rem); --boy-alt: 1.125rem;
  --boy-baslik: 1.625rem; --boy-sayi: 1.75rem;
  --bosluk-1: 0.5rem; --bosluk-2: 1rem; --bosluk-3: 1.5rem; --bosluk-4: 2.5rem;
  --yaricap: 16px; --yaricap-hap: 999px;
  --golge: 0 1px 2px rgba(29, 36, 51, 0.06), 0 6px 20px rgba(29, 36, 51, 0.06);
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
details[open] summary .ok { transform: rotate(180deg); }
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
[data-klavye] a:focus-visible, [data-klavye] summary:focus-visible, [data-klavye] .dugme:focus-visible {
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
      dugme.lastChild.textContent = dur ? 'Otomatik yenilemeyi başlat' : 'Otomatik yenilemeyi durdur';
    });
  }
  setInterval(function () {
    if (dur || document.hidden) return;
    if (document.querySelector('details[open], dialog[open]')) return;
    if (document.documentElement.hasAttribute('data-klavye')) return;
    var etkin = document.activeElement;
    if (etkin && etkin !== document.body && etkin !== dugme) return;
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


def _iskelet(govde, grafik_veri=None):
    grafik = ""
    if grafik_veri is not None:
        grafik = (
            '<script type="application/json" id="grafik-verisi">%s</script>'
            '<script src="/static/echarts.min.js" defer></script><script>%s</script>'
            % (json_gom(grafik_veri), GRAFIK_JS)
        )
    return (
        '<!doctype html><html lang="tr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<noscript><meta http-equiv="refresh" content="60"></noscript>'
        '<meta name="apple-mobile-web-app-title" content="TaskX">'
        '<meta name="theme-color" content="#f7f5f0">'
        "<title>TaskX</title><link rel=\"icon\" href=\"%s\"><style>%s</style></head><body>"
        '<div class="cekme" id="cekme" role="status" aria-live="polite">%s<span>Yenilemek için çekin</span></div>'
        "<main>%s</main>"
        "<script>%s</script><script>%s</script><script>%s</script><script>%s</script>%s</body></html>"
        % (FAVICON, CSS, ikon("arrow-clockwise"), govde, KLAVYE_JS, YENILEME_JS, CEKME_JS, LISTE_JS, grafik)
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


def _sure_yaz(basladi, simdi):
    an = _zaman_oku(basladi)
    if an is None:
        return ""
    dk = max(0, int((simdi - an).total_seconds() // 60))
    if dk >= 60:
        return "%d saat %d dakikadır çalışıyor" % (dk // 60, dk % 60)
    return "%d dakikadır çalışıyor" % dk


def sayfa(d, basliklar, prler, simdi):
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
            sure = _sure_yaz(a.get("basladi"), simdi)
            if sure:
                ekler.append('<span class="soluk">%s</span>' % _e(sure))
            satirlar.append(
                '<li>%s<div class="govde"><div>%s</div><div class="satir">%s</div></div></li>'
                % (ikon("spinner-gap"), _baslik(k, basliklar), "".join(ekler))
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
                '<li>%s<div class="govde"><div>%s</div><div class="satir">%s%s</div></div></li>'
                % (
                    ikon(PR_IKONU[kod]),
                    _baslik(kimlik, basliklar),
                    _hap(PR_ETIKETI[kod], PR_RENGI[kod]),
                    baglanti,
                )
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
                '<details><summary><span class="kart-ikon pastel-%s">%s</span><span>%s</span>'
                '<span class="ok">%s</span></summary><div class="icerik"><p class="neden">%s</p></div></details>'
                % (r, ikon(ikon_adi), _baslik(k, basliklar), ikon("caret-down"), _e(v.get("ayrinti") or ""))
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
# Key, label, colour, icon, note. The order is the stripe order.
GOREV_DURUMLARI = (
    ("ana_dal", "Ana dalda", "nane", "git-merge", "PR birleşti. Kod ana dalda."),
    ("bekliyor", "Birleşme bekliyor", "gok", "git-pull-request", "Ajan işi bitirdi. PR açık."),
    ("kapandi", "PR kapandı", "gul", "x-circle", "PR birleşmeden kapandı."),
    ("gereksiz", "Gerek kalmadı", "gri", "recycle", "Ajan görevi kapattı. PR açılmadı."),
    ("calisiyor", "Çalışıyor", "lavanta", "circle-notch", "Bir ajan şu an bu görevde."),
    ("engelli", "Engelde", "seftali", "warning-circle", "Ajan görevi bitiremedi."),
    ("sirada", "Sırada", "limon", "hourglass-medium", "Bu göreve henüz başlanmadı."),
    ("bilinmiyor", "Durum doğrulanamadı", "gri", "list-checks", "Plane okunamadı."),
)
DURUM_BILGISI = {d[0]: d for d in GOREV_DURUMLARI}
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
        feature = re.fullmatch(r"feat/(id-\d+)", dal)
        if feature:
            return feature.group(1).upper()
    if (ana_dal and url.startswith("https://github.com/atonota/idpass/pull/")
            and re.fullmatch(r"task/id-p[1-9]\d*", dal)):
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
IDPASS_TESLIMLERI = {
    "https://github.com/atonota/idpass/pull/2": ("ID-134", "ID-137"),
    "https://github.com/atonota/idpass/pull/101": ("ID-44", "ID-68", "ID-69", "ID-94", "ID-104", "ID-105", "ID-107"),
    "https://github.com/atonota/idpass/pull/112": ("ID-109",),
    "https://github.com/atonota/idpass/pull/114": ("ID-124",),
    "https://github.com/atonota/idpass/pull/141": ("ID-111", "ID-21"),
}


def _pr_kimlikleri(p, url):
    if (p.get("base") or {}).get("ref") == "main":
        if url == "https://github.com/atonota/idpass/pull/238":
            return ("IP-B30", "IP-B66")
        if url == "https://github.com/atonota/idpass/pull/239":
            return ("IP-B65",)
    if url in IDPASS_TESLIMLERI:
        if (p.get("base") or {}).get("ref") == "main" and p.get("merged_at"):
            return IDPASS_TESLIMLERI[url]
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
    if calisiyor:
        return "calisiyor"
    if not plane_okundu:
        return "bilinmiyor"
    if plane_durum is None:
        return "ana_dal"  # archived: only tasks whose code is on main were archived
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


def ilerleme_topla(onayli, plane, kuyruklar, prler):
    """Join the approved list, Plane, the queues and GitHub into one summary.

    plane[project] is {task id: {durum, asama, baslik}}, or None when Plane could not
    be read. An approved task missing from a readable Plane list is archived.
    """
    plane = plane or {}
    kuyruklar = kuyruklar or {}
    prler = prler or {}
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
                yayin.append(_yayin_maddesi(i, calisan.get(kimlik), pr))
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


def _serit(sayilar, toplam, durumlar=GOREV_DURUMLARI):
    parcalar = [(d[1], d[2], sayilar.get(d[0], 0)) for d in durumlar if sayilar.get(d[0])]
    if not parcalar and toplam:
        parcalar = [("Bilinmiyor", "bos", toplam)]
    return '<div class="serit" aria-hidden="true">%s</div>' % "".join(
        '<span class="serit-%s" style="flex-grow:%d" title="%s: %d görev"></span>' % (r, n, _e(e), n)
        for e, r, n in parcalar
    )


def _durum_listesi(sayilar, notlu=False):
    """Legend of the stripe: one row per state, with the stripe colour and the count."""
    return '<ul class="lejant">%s</ul>' % "".join(
        '<li><span class="renk serit-%s" aria-hidden="true"></span><span class="ad">%s%s</span><b>%d</b></li>'
        % (d[2], _e(d[1]), ('<small>%s</small>' % _e(d[4])) if notlu else "", sayilar[d[0]])
        for d in GOREV_DURUMLARI if sayilar.get(d[0])
    )


def _ana_dal_cumlesi(sayilar, toplam, yuzde):
    return "%d görevden %d görevin kodu ana dalda. Bu, yüzde %d eder." % (toplam, sayilar.get("ana_dal", 0), yuzde)


def kuyruk_bandi(k):
    """Colour, icon, sentence and detail for one queue."""
    if not k:
        return "gri", "list-checks", "Kuyruk ayarlı değil.", "Bu ürün için kuyruk adresi verilmedi."
    if k.get("hata"):
        return ("gul", "warning-circle", "Kuyruk okunamadı.",
                "Neden: %s İşçi Mac'te çalışır. Mac kapalıysa ya da uykudaysa kuyruk yanıt vermez." % k["hata"])
    if k.get("kapali"):
        return "gri", "flag-checkered", "Kuyruk kapandı.", KAPALI_NEDENI.get(k["kapali"], "Kuyruk çalışmıyor.")
    d = k.get("durum") or {}
    if d.get("durdur_istendi"):
        return "gul", "stop-circle", "Kuyruk kapanıyor.", "Çalışan görevler bitince kuyruk kapanır."
    neden = d.get("duraklatma_nedeni")
    if neden:
        return ("gul", "pause-circle", "Kuyruk durdu.",
                '%s Kuyruğu "devam" komutu sürdürür.' % DURMA_NEDENI.get(neden, neden))
    calisan = len(d.get("calisan") or [])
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
    if g["pr_url"] and GITHUB_RE.fullmatch(g["pr_url"]):
        if g["durum"] not in ("ana_dal", "bekliyor", "kapandi") and g.get("pr_kod") in PR_ETIKETI:
            ekler.append(_hap("PR durumu: " + PR_ETIKETI[g["pr_kod"]], PR_RENGI[g["pr_kod"]]))
        ekler.append('<a href="%s">PR\'ı aç%s</a>' % (_e(g["pr_url"]), ikon("arrow-square-out")))
    if g.get("hesap"):
        ekler.append(_hap(hesap_adi(g["hesap"]), "lavanta"))
        sure = _sure_yaz(g.get("basladi"), simdi)
        if sure:
            ekler.append('<span class="soluk">%s</span>' % _e(sure))
    return '<li>%s<div class="govde"><div><span class="kimlik">%s</span> %s</div><div class="satir">%s</div></div></li>' % (
        ikon(d[3]), _e(g["kimlik"]), _e(g["baslik"]), "".join(ekler))


def _seviye(s, simdi):
    ad, aciklama = SEVIYE_ADI[s["ad"]]
    return (
        '<details class="seviye"><summary><span class="kimlik-blok"><b>%s</b> '
        '<span class="soluk">%s</span><br>%s%s</span><span class="ok">%s</span></summary>'
        '<div class="icerik"><ul class="liste">%s</ul></div></details>'
        % (_e(ad), _e(aciklama), _e(_ana_dal_cumlesi(s["sayilar"], s["toplam"], s["yuzde"])),
           _serit(s["sayilar"], s["toplam"]), ikon("caret-down"),
           "".join(_gorev_satiri(g, simdi) for g in s["gorevler"]))
    )


# ---- Calendar ---------------------------------------------------------------
# Every day shows the tasks finished in Plane and the task PRs opened, merged
# and closed on GitHub. Days follow Türkiye time.

GUN_KISA = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
# Key, list title, colour, icon, legend label.
TAKVIM_TURLERI = (
    ("bitti", "Biten görevler", "nane", "check-circle", "Görev bitti"),
    ("birlesti", "Birleşen PR'lar", "gok", "git-merge", "PR birleşti"),
    ("kapandi", "Birleşmeden kapanan PR'lar", "gul", "x-circle", "PR kapandı"),
    ("acildi", "Açılan PR'lar", "lavanta", "git-pull-request", "PR açıldı"),
)


TAKVIM_CUMLESI = {"bitti": "görev bitti", "birlesti": "PR birleşti", "kapandi": "PR kapandı", "acildi": "PR açıldı"}


def _proje_adi(kimlik):
    for ad, onek, _ in PROJELER:
        if str(kimlik).startswith(onek + "-"):
            return ad
    return None


def pr_olaylari(pulls):
    """Opened, merged and closed events of the task PRs."""
    olaylar = []
    for p in pulls or []:
        url = p.get("html_url") or ""
        if not GITHUB_RE.fullmatch(url):
            continue
        kimlikler = _pr_kimlikleri(p, url)
        if not kimlikler:
            continue
        # One calendar event per PR, even if the change delivers several tasks.
        ortak = {"kimlik": ", ".join(kimlikler), "proje": _proje_adi(kimlikler[0]), "url": url}
        if p.get("created_at"):
            olaylar.append(dict(ortak, tur="acildi", an=p["created_at"]))
        if p.get("merged_at"):
            olaylar.append(dict(ortak, tur="birlesti", an=p["merged_at"]))
        elif p.get("closed_at"):
            olaylar.append(dict(ortak, tur="kapandi", an=p["closed_at"]))
    return olaylar


def bitis_olaylari(plane, arsiv):
    """Tasks that reached "Done" in Plane, from the open list and the archive file."""
    olaylar = []
    for ad, isler in (plane or {}).items():
        for kimlik, i in (isler or {}).items():
            if i.get("durum") == "Done" and i.get("bitti"):
                olaylar.append({"kimlik": kimlik, "proje": ad, "tur": "bitti", "an": i["bitti"], "url": ""})
    for a in arsiv or []:
        kimlik = a.get("kimlik")
        proje = a.get("proje") or _proje_adi(kimlik)
        if kimlik and a.get("bitti") and proje in (p[0] for p in PROJELER):
            olaylar.append({"kimlik": kimlik, "proje": proje, "tur": "bitti", "an": a["bitti"], "url": ""})
    return olaylar


def takvim_verisi(olaylar, simdi):
    gunler = {}
    for o in olaylar or []:
        an = _zaman_oku(o.get("an"))
        if an is None or not o.get("proje"):
            continue
        gun = an.astimezone(TR).date().isoformat()
        proje = gunler.setdefault(gun, {}).setdefault(o["proje"], {t[0]: [] for t in TAKVIM_TURLERI})
        proje[o["tur"]].append((o["kimlik"], o.get("url") or ""))
    for proje_gunu in gunler.values():
        for liste in proje_gunu.values():
            for tur in liste:
                liste[tur] = sorted(set(liste[tur]), key=lambda x: _kimlik_sirasi(x[0]))
    bugun = simdi.astimezone(TR).date()
    aylar = {(bugun.year, bugun.month)} | {(int(g[:4]), int(g[5:7])) for g in gunler}
    return {"gunler": gunler, "aylar": sorted(aylar, reverse=True), "bugun": bugun.isoformat()}


def gun_yaz(gun):
    return "%d %s %d %s" % (gun.day, AYLAR[gun.month - 1], gun.year, GUNLER[gun.weekday()])


def _gun_sayilari(gun_verisi):
    sayilar = {t[0]: 0 for t in TAKVIM_TURLERI}
    for liste in gun_verisi.values():
        for tur, ogeler in liste.items():
            sayilar[tur] += len(ogeler)
    return sayilar


def _sayi_cumlesi(sayilar):
    parcalar = ["%d %s" % (sayilar[t[0]], TAKVIM_CUMLESI[t[0]]) for t in TAKVIM_TURLERI if sayilar.get(t[0])]
    return ", ".join(parcalar) + "." if parcalar else "Kayıt yok."


def _gun_penceresi(gun, gun_verisi, basliklar):
    govde = []
    for ad, _, _ in PROJELER:
        liste = gun_verisi.get(ad)
        if not liste:
            continue
        azalan = len(liste["bitti"])
        govde.append("<h3>%s%s</h3>" % (ikon("cpu"), _e(ad)))
        govde.append("<p><b>%s</b></p>" % (
            "Plane'de açık görev %d azaldı." % azalan if azalan else "Plane'de açık görev azalmadı."))
        for tur, baslik, renk, ikon_adi, _ in TAKVIM_TURLERI:
            ogeler = liste[tur]
            if not ogeler:
                continue
            satirlar = []
            for kimlik, url in ogeler:
                baglanti = ('<a href="%s">PR\'ı aç%s</a>' % (_e(url), ikon("arrow-square-out"))
                            if url and GITHUB_RE.fullmatch(url) else "")
                b = basliklar.get(kimlik)
                satirlar.append(
                    '<li>%s<div class="govde"><div><span class="kimlik">%s</span>%s</div>%s</div></li>'
                    % (ikon(ikon_adi), _e(kimlik), (" " + _e(b)) if b else "",
                       ('<div class="satir">%s</div>' % baglanti) if baglanti else ""))
            govde.append('<p class="tur-baslik"><span class="kart-ikon pastel-%s">%s</span>%s: %d</p>'
                         '<ul class="liste">%s</ul>' % (renk, ikon(ikon_adi), _e(baslik), len(ogeler), "".join(satirlar)))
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
    ay_toplam = {ad: {t[0]: 0 for t in TAKVIM_TURLERI} for ad, _, _ in PROJELER}
    for n in range(1, son + 1):
        gun = date(yil, ay, n)
        veri = takvim["gunler"].get(gun.isoformat())
        bugun = ' aria-current="date"' if gun.isoformat() == takvim["bugun"] else ""
        sinif = "gun bugun" if bugun else "gun"
        if not veri:
            hucreler.append('<li><span class="%s"%s><span class="gun-no">%d</span></span></li>' % (sinif, bugun, n))
            continue
        for ad, liste in veri.items():
            for tur, ogeler in liste.items():
                ay_toplam[ad][tur] += len(ogeler)
        sayilar = _gun_sayilari(veri)
        noktalar = "".join('<span class="nokta serit-%s"></span>' % t[2] for t in TAKVIM_TURLERI if sayilar[t[0]])
        hucreler.append(
            '<li><button type="button" class="%s" aria-haspopup="dialog" aria-controls="liste-gun-%s"%s '
            'aria-label="%s: %s"><span class="gun-no">%d</span><span class="noktalar">%s</span>'
            '<span class="gun-sayi">%d</span></button></li>'
            % (sinif, gun.isoformat(), bugun, _e(gun_yaz(gun)), _e(_sayi_cumlesi(sayilar)), n, noktalar,
               sum(sayilar.values())))
        pencereler.append(_gun_penceresi(gun, veri, basliklar))
    ozet = "".join(
        "<li><b>%s:</b> %s</li>" % (_e(ad), _e(_sayi_cumlesi(ay_toplam[ad]))) for ad, _, _ in PROJELER
    )
    return (
        '<ol class="gunler">%s</ol><ul class="ay-ozet">%s</ul>' % ("".join(hucreler), ozet),
        "".join(pencereler),
    )


def takvim_html(takvim, basliklar):
    p = ['<section class="takvim" aria-labelledby="takvim-baslik">'
         '<h2 id="takvim-baslik">%sTakvim</h2>'
         "<p>Bir güne dokunun. O gün biten görevler ve PR'lar açılır. "
         "Gün sayısı o günkü bütün kayıtların toplamıdır.</p>"
         '<ul class="lejant takvim-lejant">%s</ul>'
         % (ikon("calendar-dots"), "".join(
             '<li><span class="renk serit-%s" aria-hidden="true"></span><span class="ad">%s</span></li>' % (t[2], _e(t[4]))
             for t in TAKVIM_TURLERI))]
    pencereler = []
    for i, (yil, ay) in enumerate(takvim["aylar"]):
        izgara, pen = _ay(yil, ay, takvim, basliklar)
        pencereler.append(pen)
        baslik = "%s %d" % (AYLAR[ay - 1], yil)
        if i == 0:
            p.append("<h3>%s</h3>%s" % (_e(baslik), izgara))
        else:
            p.append('<details class="ay"><summary><span>%s</span><span class="ok">%s</span></summary>'
                     '<div class="icerik">%s</div></details>' % (_e(baslik), ikon("caret-down"), izgara))
    p.append("</section>")
    return "".join(p) + "".join(pencereler)


YAYIN_DURUMLARI = (
    ("kabul", "Tamamlandı", "nane", "check-circle", ""),
    ("calisiyor", "Çalışıyor", "lavanta", "circle-notch", ""),
    ("bekliyor", "Birleşme bekliyor", "gok", "git-pull-request", ""),
    ("inceleme", "Kabul bekliyor", "gri", "list-checks", ""),
    ("engelli", "Engelde", "seftali", "warning-circle", ""),
    ("sirada", "Sırada", "limon", "hourglass-medium", ""),
    ("bilinmiyor", "Durum doğrulanamadı", "gri", "list-checks", ""),
)
DURUM_BILGISI.update({d[0]: d for d in YAYIN_DURUMLARI if d[0] not in DURUM_BILGISI})


def _yayin_maddesi(item, active, pull):
    state = item.get("durum")
    if active:
        status = "calisiyor"
    elif state == "Done":
        status = "kabul"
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


def _yayin_html(rows, now):
    counts = _sayilar(rows)
    n = counts.get("kabul", 0)
    html = ["<h3>Yayına hazırlık</h3><p><b>%d maddeden %d tanesi tamamlandı.</b></p>" % (len(rows), n),
            _serit(counts, len(rows), YAYIN_DURUMLARI),
            '<p class="soluk">Kod ana dala girince kabul testlerini ayrıca doğrularız. GitHub verileri beş dakikada bir yenilenir.</p>']
    for key, label, color, _, _ in YAYIN_DURUMLARI:
        if counts.get(key):
            tasks = "".join(_gorev_satiri(g, now) for g in rows if g["durum"] == key)
            heading = '<span class="kimlik-blok">%s %s</span>' % (label, _hap(str(counts[key]), color))
            if key == "calisiyor":
                html.append('<h3>%s</h3><ul class="liste">%s</ul>' % (heading, tasks))
            else:
                html.append('<details class="seviye"><summary>%s<span class="ok">%s</span></summary>'
                            '<div class="icerik"><ul class="liste">%s</ul></div></details>'
                            % (heading, ikon("caret-down"), tasks))
    return "".join(html)


def plane_sayfa(ozet, simdi):
    p = [
        '<header class="ust"><div><h1 class="marka">' + LOGO + '</h1>'
        '<p class="soluk">corecore ve idpass ürünlerinin ilerlemesi. Bilgi Plane, Temporal ve GitHub\'dan gelir.</p></div>'
        '<div><p class="soluk zaman">%sSon okuma: %s. Sayfa her dakika kendini yeniler.</p>'
        '<button type="button" class="dugme" id="yenileme" aria-pressed="false" hidden>%s'
        "<span>Otomatik yenilemeyi durdur</span></button></div></header>"
        % (ikon("clock"), _e(tarih_yaz(simdi)), ikon("pause-circle"))
    ]
    for hata in ozet.get("hatalar") or []:
        p.append('<div class="bant pastel-gul" role="status">%s<p>%s</p></div>' % (ikon("warning-circle"), _e(hata)))
    p.append(
        '<section class="ilerleme" aria-label="İki ürünün toplam ilerlemesi"><div>'
        "<h2>%sİki ürün birlikte</h2><p><b>%s</b></p>%s"
        '<p class="soluk">Kod yalnız PR birleşince ana dala girer. idpass için yayına hazırlık maddelerini ayrıca gösteriyoruz.</p>'
        "</div>%s</section>"
        % (ikon("chart-donut"), _e(_ana_dal_cumlesi(ozet["sayilar"], ozet["toplam"], ozet["yuzde"])),
           _serit(ozet["sayilar"], ozet["toplam"]), _durum_listesi(ozet["sayilar"], notlu=True))
    )
    if ozet.get("takvim"):
        basliklar = {g["kimlik"]: g["baslik"] for pr in ozet["projeler"] for g in pr["gorevler"]}
        p.append(takvim_html(ozet["takvim"], basliklar))
    for pr in ozet["projeler"]:
        p.append('<section class="proje" aria-labelledby="proje-%s">' % pr["ad"])
        p.append('<h2 id="proje-%s">%s%s</h2><p class="soluk">%s</p>' % (pr["ad"], ikon("cpu"), _e(pr["ad"]), _e(pr["aciklama"])))
        servers = (pr["kuyruk"] or {}).get("sunucular")
        for index, queue in enumerate(servers or [pr["kuyruk"]], 1):
            renk, ikon_adi, metin, ayrinti = kuyruk_bandi(queue)
            if servers:
                p.append("<h3>Temporal %d</h3>" % index)
            p.append('<div class="bant pastel-%s" role="status">%s<p>%s <span class="neden">%s</span></p></div>'
                     % (renk, ikon(ikon_adi), _e(metin), _e(ayrinti)))
            p.append(_hesap_satiri(queue))
        if pr["ad"] == "idpass" and not pr["plane_okundu"]:
            p.append('<p role="status">Yayın maddeleri şu an okunamıyor. Aşağıdaki sayı yalnız önceki görevleri kapsar.</p>')
        if pr.get("yayin"):
            p.append(_yayin_html(pr["yayin"], simdi))
            p.append('<details class="seviye"><summary><b>Önceki geliştirme görevleri</b>'
                     '<span class="ok">%s</span></summary><div class="icerik">' % ikon("caret-down"))
        if not pr["plane_okundu"]:
            p.append('<p class="soluk">Plane okunamadı. Yalnız GitHub\'da birleşen PR\'lar bilinir.</p>')
        p.append("<p><b>%s</b></p>" % _e(_ana_dal_cumlesi(pr["sayilar"], pr["toplam"], pr["yuzde"])))
        p.append(_serit(pr["sayilar"], pr["toplam"]))
        p.append(_durum_listesi(pr["sayilar"]))
        if not pr.get("yayin") or pr["calisan"]:
            p.append("<h3>Şu an çalışan görevler</h3>")
        if pr["calisan"]:
            p.append('<ul class="liste">%s</ul>' % "".join(_gorev_satiri(g, simdi) for g in pr["calisan"]))
        elif not pr.get("yayin"):
            p.append('<p class="bos">Şu an çalışan görev yok.</p>')
        p.append("<h3>Seviyelere göre görevler</h3>")
        p.append('<p class="soluk">Görevleri görmek için bir seviyeye dokunun.</p>')
        p.extend(_seviye(s, simdi) for s in pr["seviyeler"])
        if pr.get("yayin"):
            p.append("</div></details>")
        p.append("</section>")
    p.append(
        '<p class="soluk" style="margin-top: var(--bosluk-4)">Arşivdeki görevlerin kodu ana daldadır. '
        "Bu yüzden arşivdeki görevler “Ana dalda” sayılır.</p>"
    )
    return _iskelet("".join(p))


CSS += """
.proje { margin-top: var(--bosluk-4); }
.proje > h2 { margin-top: 0; }
.proje .bant { margin-bottom: var(--bosluk-2); }
.proje h3 { margin-top: var(--bosluk-3); }
.ilerleme h2 { margin-top: 0; }
.seviye .serit { margin: var(--bosluk-1) 0 0; height: 0.75rem; }
.seviye summary { min-height: var(--boy-dokunma); }
.seviye .kimlik-blok { min-width: 0; flex: 1; overflow-wrap: break-word; }
.seviye .icerik { padding: 0; }
.seviye .liste { box-shadow: none; border-radius: 0 0 var(--yaricap) var(--yaricap); }
.hesaplar { margin-bottom: var(--bosluk-3); }
.hesaplar p { margin-bottom: var(--bosluk-1); }
.lejant { list-style: none; margin: 0 0 var(--bosluk-2); padding: 0; display: grid; gap: var(--bosluk-1);
  grid-template-columns: repeat(auto-fit, minmax(min(15rem, 100%), 1fr)); }
.lejant li { display: flex; align-items: flex-start; gap: var(--bosluk-1); }
.lejant .renk { width: 1rem; height: 1rem; border-radius: 4px; flex: none; margin-top: 0.2rem; }
.lejant .ad { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.lejant small { color: var(--soluk); font-size: var(--boy-kucuk); }
.lejant b { font-size: var(--boy-alt); }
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
.takvim { margin-top: var(--bosluk-4); }
.takvim h3 { margin-top: var(--bosluk-3); }
.takvim-lejant { grid-template-columns: repeat(auto-fit, minmax(min(9rem, 100%), 1fr)); }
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
.noktalar { display: flex; gap: 2px; min-height: 6px; }
.nokta { width: 6px; height: 6px; border-radius: var(--yaricap-hap); }
.gun-sayi { font-size: var(--boy-kucuk); color: var(--soluk); line-height: 1.2; }
.ay-ozet { margin: var(--bosluk-2) 0 0; padding-left: var(--bosluk-3); }
.takvim .gunler { max-width: 36rem; }
.ay { margin-top: var(--bosluk-2); }
.ay summary { min-height: var(--boy-dokunma); font-weight: 600; }
.tur-baslik { display: flex; align-items: center; gap: var(--bosluk-1); font-weight: 600; margin: var(--bosluk-2) 0 var(--bosluk-1); }
.pencere-govde h3 { display: flex; align-items: center; gap: var(--bosluk-1); margin-top: var(--bosluk-3); }
.pencere-govde h3:first-child { margin-top: var(--bosluk-1); }
@media (prefers-reduced-motion: reduce) {
  .logo-cizgi { animation-duration: 1ms; animation-delay: 0ms; }
  .logo-isaret, button.gun { transition-duration: 1ms; }
}
"""


# ---- Server -------------------------------------------------------------

_GITHUB = {"zaman": 0.0, "veri": {}}
_KILIT = threading.Lock()
GITHUB_SURE = 300
CSP = (
    "default-src 'none'; script-src 'self' %s; style-src 'unsafe-inline'; img-src data:; font-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    % " ".join("'%s'" % betik_ozeti(b) for b in (KLAVYE_JS, GRAFIK_JS, YENILEME_JS, CEKME_JS, LISTE_JS))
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
        sonuc.extend(cevap.get("results") or [])
        if not cevap.get("next_page_results") or not cevap.get("next_cursor"):
            break
        imlec = cevap["next_cursor"]
    return sonuc


def _plane_proje(alan, ad, onek, proje_id):
    yol = "/api/v1/workspaces/%s/projects/%s" % (alan, proje_id)
    durumlar = {d["id"]: d["name"] for d in _plane_hepsi(yol + "/states/")}
    etiketler = {e["id"]: e["name"] for e in _plane_hepsi(yol + "/labels/")}
    isler = {}
    for i in _plane_hepsi(yol + "/issues/"):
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


def _plane_oku():
    """Plane items of both products. A minute-old answer is reused."""
    with _PLANE_KILIT:
        if _PLANE["veri"] is not None and time.time() - _PLANE["zaman"] < PLANE_SURE:
            return _PLANE["veri"], _PLANE["hatalar"]
        alan = os.environ.get("TQ_PLANE_ALAN", "agentix")
        veri, hatalar = {}, []
        try:
            if not _PLANE["kimlikler"]:
                _PLANE["kimlikler"] = {p["name"]: p["id"] for p in _plane_hepsi("/api/v1/workspaces/%s/projects/" % alan)}
        except Exception as e:
            hatalar.append("Plane okunamadı. Neden: %s" % hata_metni(e))
        for ad, onek, _ in PROJELER:
            if ad not in _PLANE["kimlikler"]:
                veri[ad] = None
                continue
            try:
                veri[ad] = _plane_proje(alan, ad, onek, _PLANE["kimlikler"][ad])
            except Exception as e:
                veri[ad] = None
                hatalar.append("Plane okunamadı: %s. Neden: %s" % (ad, hata_metni(e)))
        if veri.get("idpass") is not None:
            _PLANE["idpass_okuma"] = datetime.now(TR)
        elif _PLANE.get("idpass_okuma") and (_PLANE.get("veri") or {}).get("idpass"):
            veri["idpass"] = _PLANE["veri"]["idpass"]
            hatalar.append("idpass için eski Plane verileri gösteriliyor. Son başarılı okuma %s."
                           % tarih_yaz(_PLANE["idpass_okuma"]))
        _PLANE.update(zaman=time.time(), veri=veri, hatalar=hatalar)
        return veri, hatalar


def _pull_oku():
    """Task PRs of both repositories. The first read takes every page; later reads stop at known PRs."""
    with _PULL_KILIT:
        if _PULL["zaman"] and time.time() - _PULL["zaman"] < GITHUB_SURE:
            return pull_haritasi(_PULL["pulls"].values()), None, list(_PULL["pulls"].values())
        hata = None
        for depo in os.environ.get("TQ_DEPOLAR", "atonota/corecore,atonota/idpass").split(","):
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
                hata = "GitHub okunamadı. PR durumları eksik olabilir. Neden: %s" % hata_metni(e)
                print(hata, file=sys.stderr, flush=True)
        _PULL["zaman"] = time.time()
        return pull_haritasi(_PULL["pulls"].values()), hata, list(_PULL["pulls"].values())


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
    servers = [q for project, q in results if project == "idpass"]
    if len(servers) > 1:
        states = [q.get("durum") or {} for q in servers]
        combined = {key: list(dict.fromkeys(x for state in states for x in state.get(key, [])))
                    for key in ("hesaplar", "dolu_hesaplar", "calisan")}
        combined["calisan_ayrinti"] = [job for state in states for job in state.get("calisan_ayrinti", [])]
        queues["idpass"] = {"sunucular": servers, "durum": combined}
    return queues


def _onayli():
    try:
        with open(os.environ.get("TQ_GOREVLER", "/veri/gorevler.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _arsiv():
    """Archived Plane tasks. Plane's public API does not list them; arsiv_disa.sh writes this file."""
    try:
        with open(os.environ.get("TQ_ARSIV", "/veri/arsiv.json"), encoding="utf-8") as f:
            veri = json.load(f)
        return veri if isinstance(veri, list) else []
    except (OSError, ValueError):
        return []


def plane_govdesi(simdi):
    ayar = json.loads(os.environ["TQ_KUYRUKLAR"])
    kuyruklar = asyncio.run(_kuyruklari_oku(ayar))
    plane, hatalar = _plane_oku()
    prler, gh_hata, pulls = _pull_oku()
    ozet = ilerleme_topla(_onayli(), plane, kuyruklar, prler)
    ozet["hatalar"] = list(hatalar) + ([gh_hata] if gh_hata else [])
    ozet["takvim"] = takvim_verisi(bitis_olaylari(plane, _arsiv()) + pr_olaylari(pulls), simdi)
    return plane_sayfa(ozet, simdi)


def _basliklar():
    try:
        with open(os.environ.get("TQ_BASLIKLAR", "/veri/basliklar.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


class Isleyici(BaseHTTPRequestHandler):
    def _gonder(self, veri, tur, onbellek):
        self.send_response(200)
        self.send_header("Content-Type", tur)
        self.send_header("Cache-Control", onbellek)
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(veri)))
        self.end_headers()
        self.wfile.write(veri)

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
                govde = plane_govdesi(simdi)
            else:
                d = asyncio.run(asyncio.wait_for(_kuyruk_oku(), KUYRUK_ZAMAN_ASIMI))
                govde = sayfa(d, _basliklar(), _github_oku(), simdi)
        except Exception as e:
            govde = hata_sayfasi("Neden: %s" % hata_metni(e), simdi)
        self._gonder(govde.encode("utf-8"), "text/html; charset=utf-8", "no-store")

    def log_message(self, fmt, *args):
        pass


def main():
    port = int(os.environ.get("TQ_TASKX_PORT", "8080"))
    ThreadingHTTPServer(("0.0.0.0", port), Isleyici).serve_forever()


if __name__ == "__main__":
    main()
