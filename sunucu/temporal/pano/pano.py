"""Read-only Turkish progress page for the Agentix task queue.

Every page load reads the queue state from Temporal and the PR states from
GitHub. Nothing runs on a timer: a GitHub answer is reused for five minutes
so the public search limit is not hit. The page cannot change the queue.
"""

import asyncio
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
GITHUB_RE = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+/pull/\d+$")

DURMA_NEDENI = {
    "kota": "Bütün hesapların kotası doldu ya da girişi düştü.",
    "ardisik_hata": "Üst üste birkaç görev hata ile bitti.",
    "elle": "Kuyruk elle duraklatıldı.",
}
PR_ETIKETI = {"birlesti": "Birleşti", "acik": "Açık", "kapandi": "Kapandı"}

CSS = """
:root {
  --yuzey: #f6f4ef; --yuzey-ikinci: #ebe7de; --murekkep: #1d2433; --soluk: #4a5263;
  --vurgu: #0f6e66; --uyari: #7a4f00; --tehlike: #a3242a; --odak-zemin: #fde7a6;
  --yazi: Outfit, system-ui, -apple-system, "Segoe UI", sans-serif;
  --boy-govde: 1rem; --boy-kucuk: 0.9375rem; --boy-baslik: 1.5rem; --boy-alt: 1.125rem;
  --bosluk-1: 0.5rem; --bosluk-2: 1rem; --bosluk-3: 1.5rem; --bosluk-4: 2.5rem;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--yuzey); color: var(--murekkep); font-family: var(--yazi);
  font-size: max(16px, var(--boy-govde)); line-height: 1.55; }
main { max-width: 40rem; margin: 0 auto; padding: var(--bosluk-3) var(--bosluk-2) var(--bosluk-4); }
h1 { font-size: var(--boy-baslik); margin: 0 0 var(--bosluk-1); }
h2 { font-size: var(--boy-alt); margin: var(--bosluk-4) 0 var(--bosluk-2); }
p { margin: 0 0 var(--bosluk-2); }
.soluk { color: var(--soluk); font-size: max(14px, var(--boy-kucuk)); }
.durum { font-weight: 600; }
.durum.dur { color: var(--tehlike); }
.cubuk { height: 0.75rem; background: var(--yuzey-ikinci); margin: var(--bosluk-1) 0 var(--bosluk-3); }
.cubuk > span { display: block; height: 100%; background: var(--vurgu); }
.sayilar { display: grid; grid-template-columns: repeat(auto-fit, minmax(8.5rem, 1fr)); gap: var(--bosluk-2);
  margin: 0; padding: 0; list-style: none; }
.sayilar li { background: var(--yuzey-ikinci); padding: var(--bosluk-2); }
.sayilar b { display: block; font-size: var(--boy-baslik); line-height: 1.2; }
.liste { list-style: none; margin: 0; padding: 0; }
.liste li { padding: var(--bosluk-2) 0; }
.liste li + li { border-top: 1px solid var(--yuzey-ikinci); }
.liste .soluk { overflow-wrap: anywhere; }
.kimlik { font-weight: 600; }
.etiket { font-weight: 600; }
.etiket.birlesti { color: var(--vurgu); }
.etiket.kapandi, .etiket.bilinmiyor { color: var(--soluk); }
.etiket.acik { color: var(--uyari); }
a { color: var(--vurgu); text-underline-offset: 0.2em; }
a:focus { outline: none; }
[data-klavye] a:focus-visible { background: var(--odak-zemin); text-decoration-thickness: 3px; }
@media (forced-colors: active) {
  [data-klavye] a:focus-visible { outline: 2px solid CanvasText; }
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


def tarih_yaz(an):
    an = an.astimezone(TR)
    return "%d %s %d %s, %02d:%02d" % (an.day, AYLAR[an.month - 1], an.year, GUNLER[an.weekday()], an.hour, an.minute)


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


def _e(metin):
    return html.escape(str(metin), quote=True)


def _baslik(kimlik, basliklar):
    b = basliklar.get(kimlik)
    if b is None and kimlik.endswith("-ci"):
        ana = basliklar.get(kimlik[:-3])
        b = "CI düzeltmesi: %s" % ana if ana else "CI düzeltmesi"
    return '<span class="kimlik">%s</span>%s' % (_e(kimlik), (" " + _e(b)) if b else "")


def _iskelet(govde):
    return (
        '<!doctype html><html lang="tr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="refresh" content="60">'
        "<title>Görev kuyruğu</title><style>%s</style></head><body><main>%s</main>"
        "<script>%s</script></body></html>" % (CSS, govde, KLAVYE_JS)
    )


def _durum_cumlesi(d):
    if d.get("durdur_istendi"):
        return '<p class="durum dur">Kuyruk kapanıyor. Çalışan görevler bitince kuyruk kapanır.</p>'
    neden = d.get("duraklatma_nedeni")
    if neden:
        return '<p class="durum dur">Kuyruk durdu. %s Kuyruğu "devam" komutu sürdürür.</p>' % _e(
            DURMA_NEDENI.get(neden, neden)
        )
    if not d.get("bekleyen") and not d.get("calisan"):
        return '<p class="durum">Kuyruk bitti.</p>'
    return '<p class="durum">Kuyruk çalışıyor.</p>'


def sayfa(d, basliklar, prler, simdi):
    toplam = int(d.get("toplam") or 0)
    sayilar = d.get("sayilar") or {}
    biten = sum(sayilar.values())
    yuzde = (100 * biten // toplam) if toplam else 0
    sonuclar = d.get("sonuclar") or {}
    calisan_sayisi = len(d.get("calisan") or [])
    bekleyen = int(d.get("bekleyen") or 0)
    kalan = calisan_sayisi + bekleyen
    parca = [
        "<h1>Görev kuyruğu</h1>",
        '<p class="soluk">Son okuma: %s. Sayfa her dakika kendini yeniler.</p>' % _e(tarih_yaz(simdi)),
        _durum_cumlesi(d),
        "<p>%d görevden %d görev bitti.</p>" % (toplam, biten),
        "<p>Kalan görev sayısı %d. Bunlardan %d görev çalışıyor ve %d görev sırada bekliyor.</p>"
        % (kalan, calisan_sayisi, bekleyen),
        '<div class="cubuk" role="img" aria-label="Yüzde %d bitti"><span style="width:%d%%"></span></div>' % (yuzde, yuzde),
        "<h2>Genel durum</h2>",
        '<ul class="sayilar">',
        "<li><b>%d</b>Toplam</li>" % toplam,
        "<li><b>%d</b>Biten</li>" % biten,
        "<li><b>%d</b>Kalan</li>" % kalan,
        "<li><b>%d</b>Çalışıyor</li>" % calisan_sayisi,
        "<li><b>%d</b>Sırada</li>" % bekleyen,
        "</ul>",
        "<h2>Biten görevlerin sonucu</h2>",
        '<ul class="sayilar">',
        "<li><b>%d</b>PR açıldı</li>" % sayilar.get("pr", 0),
        "<li><b>%d</b>Birleşen PR</li>" % sum(1 for v in prler.values() if v == "birlesti"),
        "<li><b>%d</b>Gereksiz çıktı</li>" % sayilar.get("gereksiz", 0),
        "<li><b>%d</b>Kapsam dışı</li>" % sayilar.get("kapsam_disi", 0),
        "<li><b>%d</b>Engelde</li>" % sayilar.get("engel", 0),
        "<li><b>%d</b>Hata</li>" % sayilar.get("hata", 0),
        "</ul>",
    ]

    calisan = d.get("calisan") or []
    parca.append("<h2>Şu an çalışan görevler</h2>")
    if calisan:
        parca.append('<ul class="liste">%s</ul>' % "".join("<li>%s</li>" % _baslik(k, basliklar) for k in calisan))
    else:
        parca.append("<p>Şu an çalışan görev yok.</p>")

    pr_sonuclari = [(k, v) for k, v in sonuclar.items() if v.get("tur") == "pr"]
    parca.append("<h2>Açılan PR'lar</h2>")
    if pr_sonuclari:
        if not prler:
            parca.append('<p class="soluk">GitHub şu an okunamadı. PR durumları "Bilinmiyor" görünür.</p>')
        satirlar = []
        for kimlik, v in reversed(pr_sonuclari):
            url = v.get("ayrinti", "")
            durum_kodu = prler.get(url, "bilinmiyor")
            etiket = PR_ETIKETI.get(durum_kodu, "Bilinmiyor")
            baglanti = (' <a href="%s">PR\'ı aç</a>' % _e(url)) if GITHUB_RE.match(url) else ""
            satirlar.append(
                '<li>%s<br><span class="etiket %s">%s</span>%s</li>'
                % (_baslik(kimlik, basliklar), durum_kodu, etiket, baglanti)
            )
        parca.append('<ul class="liste">%s</ul>' % "".join(satirlar))
    else:
        parca.append("<p>Henüz PR açılmadı.</p>")

    for tur, baslik_metni, bos in (
        ("engel", "Engelde kalan görevler", "Engelde kalan görev yok."),
        ("hata", "Hata ile biten görevler", "Hata ile biten görev yok."),
    ):
        ogeler = [(k, v) for k, v in sonuclar.items() if v.get("tur") == tur]
        parca.append("<h2>%s</h2>" % baslik_metni)
        if ogeler:
            parca.append(
                '<ul class="liste">%s</ul>'
                % "".join(
                    '<li>%s<br><span class="soluk">%s</span></li>' % (_baslik(k, basliklar), _e(v.get("ayrinti", "")))
                    for k, v in reversed(ogeler)
                )
            )
        else:
            parca.append("<p>%s</p>" % bos)

    parca.append(
        '<p class="soluk">Gereksiz çıkan görevler bu sayfada tek tek listelenmez. '
        "Bu görevlerin işi zaten yapılmıştı ya da artık geçerli değildi.</p>"
        '<p class="soluk">Kapsam dışı görevler corecore dışındaki bir depoyu istiyordu. '
        "Kuyruk yalnız corecore deposunda çalışır.</p>"
    )
    return _iskelet("".join(parca))


def hata_sayfasi(neden, simdi):
    return _iskelet(
        "<h1>Görev kuyruğu</h1>"
        '<p class="soluk">Son deneme: %s. Sayfa her dakika yeniden dener.</p>'
        '<p class="durum dur">Kuyruğun durumu okunamadı.</p><p class="soluk">%s</p>' % (_e(tarih_yaz(simdi)), _e(neden))
    )


# ---- Server -------------------------------------------------------------

_GITHUB = {"zaman": 0.0, "veri": {}}
_KILIT = threading.Lock()
GITHUB_SURE = 300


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
                istek = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "agentix-pano"})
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
    return await c.get_workflow_handle(os.environ.get("TQ_KUYRUK", "agentix-gorev-kuyrugu")).query("durum")


def _basliklar():
    try:
        with open(os.environ.get("TQ_BASLIKLAR", "/veri/basliklar.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


class Isleyici(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/", "/index.html"):
            self.send_error(404)
            return
        simdi = datetime.now(TR)
        try:
            d = asyncio.run(_kuyruk_oku())
            govde = sayfa(d, _basliklar(), _github_oku(), simdi)
        except Exception as e:
            govde = hata_sayfasi("Neden: %s" % e, simdi)
        veri = govde.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'")
        self.send_header("Content-Length", str(len(veri)))
        self.end_headers()
        self.wfile.write(veri)

    def log_message(self, fmt, *args):
        pass


def main():
    port = int(os.environ.get("TQ_PANO_PORT", "8080"))
    ThreadingHTTPServer(("0.0.0.0", port), Isleyici).serve_forever()


if __name__ == "__main__":
    main()
