"""Build step: put ECharts and the Phosphor icons into the image.

Each package is downloaded from the npm registry, checked against a pinned
SHA-256 and then unpacked. A wrong checksum stops the build.
ECharts is Apache-2.0, Phosphor Icons is MIT and the Outfit font is OFL-1.1.
Every licence file is kept.
"""

import hashlib
import io
import os
import sys
import tarfile
import urllib.request

PAKETLER = {
    "echarts": (
        "https://registry.npmjs.org/echarts/-/echarts-6.1.0.tgz",
        "681aff88cc1038c3fa941a3a53d1b177a52250b05335efc607d6105ae13be481",
    ),
    "outfit": (
        "https://registry.npmjs.org/@fontsource-variable/outfit/-/outfit-5.3.1.tgz",
        "12354ed63fd9dba1a72937eef81a64980adc72891c116825862e33f5513f1a44",
    ),
    "phosphor": (
        "https://registry.npmjs.org/@phosphor-icons/core/-/core-2.1.1.tgz",
        "313332be6190b724da24107addd781799b48bf76b13963f24501112ffe1baadd",
    ),
}
IKONLAR = (
    "arrow-clockwise arrow-square-out calendar-dots caret-down caret-right chart-donut chart-line-up check-circle circle-notch clock cpu flag-checkered "
    "git-merge git-pull-request hourglass-medium list-checks pause-circle play-circle prohibit queue recycle "
    "spinner-gap stop-circle warning-circle x x-circle"
).split()


def indir(ad):
    url, ozet = PAKETLER[ad]
    with urllib.request.urlopen(url, timeout=120) as yanit:
        veri = yanit.read()
    gercek = hashlib.sha256(veri).hexdigest()
    if gercek != ozet:
        sys.exit("%s özeti tutmadı: %s" % (ad, gercek))
    return tarfile.open(fileobj=io.BytesIO(veri), mode="r:gz")


def yaz(tar, uye, hedef):
    os.makedirs(os.path.dirname(hedef), exist_ok=True)
    with tar.extractfile(uye) as kaynak, open(hedef, "wb") as f:
        f.write(kaynak.read())


def main(kok):
    with indir("echarts") as tar:
        yaz(tar, "package/dist/echarts.min.js", os.path.join(kok, "static", "echarts.min.js"))
        yaz(tar, "package/LICENSE", os.path.join(kok, "lisanslar", "echarts-LICENSE"))
        yaz(tar, "package/NOTICE", os.path.join(kok, "lisanslar", "echarts-NOTICE"))
    with indir("outfit") as tar:
        for alt in ("latin", "latin-ext"):
            yaz(tar, "package/files/outfit-%s-wght-normal.woff2" % alt, os.path.join(kok, "static", "outfit-%s.woff2" % alt))
        yaz(tar, "package/LICENSE", os.path.join(kok, "lisanslar", "outfit-LICENSE"))
    with indir("phosphor") as tar:
        for ad in IKONLAR:
            yaz(tar, "package/assets/duotone/%s-duotone.svg" % ad, os.path.join(kok, "ikonlar", ad + ".svg"))
        yaz(tar, "package/LICENSE", os.path.join(kok, "lisanslar", "phosphor-LICENSE"))


if __name__ == "__main__":
    main(sys.argv[1])
