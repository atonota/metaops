#!/usr/bin/env python3
"""PR başlığındaki türü denetler. Hiçbir işi durdurmaz, her durumda 0 ile çıkar.

Kullanım: python3 tur_denetle.py <sahip/depo> <PR numarası> [--uygula]
--uygula yoksa yalnız sonucu yazar. Bu betik hiçbir başlığı feat yapmaz.
"""
import argparse
import json
import re
import subprocess
import sys

ETIKET = "tür belirsiz"
BASLIK = re.compile(r"^(feat|fix|perf|refactor|docs|test|build|ci|chore|style|content|revert|incele)(\([^)\n]*\))?(!?): (.+)$")
UNLEMLI = re.compile(r"^\w+(\([^)\n]*\))?!\s*:")
# Geri alma başlığı ve ProPR'ın kendi yazdığı durum başlığı.
ELLEME = re.compile(r"^Revert |\[\d+ by ")
BOZAN = re.compile(r"^BREAKING[ -]CHANGE: (?!\s*(?:yok|hayır|none|no|n/a)\b)\S", re.M | re.I)
GIZLI = re.compile(r"<!--.*?(?:-->|\Z)|```.*?(?:```|\Z)", re.S)


def dosya_turu(yol):
    if yol.startswith(".github/"):
        return "ci"
    if re.search(r"(^|/)(tests?|__tests__|e2e)/|(^|/)test_[^/]*\.py$|\.(test|spec)\.[a-z]+$", yol):
        return "test"
    if re.fullmatch(r"docs/.+\.(md|mdx|rst|adoc|txt|png|jpe?g|svg|pdf)|[^/]+\.md", yol):
        return "docs"
    return "kod"


def karar(baslik, govde, dosyalar, tam):
    """Yeni başlığı ve belirsizliği döndürür. Kanıt yoksa başlığa dokunmaz."""
    turler = {dosya_turu(d) for d in dosyalar} if tam else set()
    # CI dosyası ortak bir ürün de olabilir. Bu yüzden yalnız belge ve test kesin kanıttır.
    kesin = next(iter(turler)) if len(turler) == 1 and turler <= {"docs", "test"} else None
    e = BASLIK.match(baslik)
    belirsiz = {"baslik": baslik, "belirsiz": True}
    if e and e[3]:
        return {"baslik": baslik, "belirsiz": False}
    if ELLEME.search(baslik) or UNLEMLI.match(baslik) or BOZAN.search(GIZLI.sub("", govde or "")):
        return belirsiz
    if not e:
        return {"baslik": f"{kesin}: {baslik}", "belirsiz": False} if kesin else belirsiz
    tur = e[1]
    if tur in ("feat", "perf", "incele") and kesin:
        return {"baslik": f"{kesin}{e[2] or ''}: {e[4]}", "belirsiz": False}
    if tur == "incele" or (tur in ("feat", "perf") and turler and "kod" not in turler):
        return belirsiz
    # Başlık yalnız belge ya da test diyor, ama PR'a kod eklenmiş.
    return {"baslik": baslik, "belirsiz": tur in ("docs", "test", "ci") and "kod" in turler}


def gh(*arg, girdi=None):
    ek = ["--input", "-"] if girdi is not None else []
    c = subprocess.run(["gh", "api", *ek, *arg], input=json.dumps(girdi) if ek else None,
                       capture_output=True, text=True, check=True, timeout=60)
    return json.loads(c.stdout) if c.stdout.strip() else {}


def calistir(depo, no, uygula):
    kok = f"repos/{depo}"
    pr = gh(f"{kok}/pulls/{no}")
    dosya = gh("--paginate", f"{kok}/pulls/{no}/files?per_page=100")
    yollar = [d[a] for d in dosya for a in ("filename", "previous_filename") if d.get(a)]
    s = karar(pr["title"], pr.get("body"), yollar, len(dosya) == pr["changed_files"])
    var = ETIKET in [e["name"] for e in pr["labels"]]
    print(json.dumps({"pr": f"{depo} {no}", "eski": pr["title"], "yeni": s["baslik"], "belirsiz": s["belirsiz"]}, ensure_ascii=False).replace("##[", "# #["))
    if not uygula or pr["state"] != "open":
        return
    if s["baslik"] == pr["title"] and s["belirsiz"] == var:
        return
    simdi = gh(f"{kok}/pulls/{no}")
    bas = [(p.get("head") or {}).get("sha") for p in (pr, simdi)]
    if bas[0] != bas[1] or any(simdi.get(a) != pr.get(a) for a in ("title", "body", "state", "changed_files")):
        print("PR bu sırada değişti. Araç hiçbir şey yazmadı.")
        return
    if s["baslik"] != pr["title"]:
        try:
            gh("-X", "PATCH", f"{kok}/pulls/{no}", girdi={"title": s["baslik"]})
        except subprocess.SubprocessError:
            s["belirsiz"] = True
    if s["belirsiz"] and not var:
        gh("-X", "POST", f"{kok}/issues/{no}/labels", girdi={"labels": [ETIKET]})
    if var and not s["belirsiz"]:
        gh("-X", "DELETE", f"{kok}/issues/{no}/labels/t%C3%BCr%20belirsiz")


def main(arg=None):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("depo")
    a.add_argument("no", type=int)
    a.add_argument("--uygula", action="store_true")
    s = a.parse_args(arg)
    try:
        calistir(s.depo, s.no, s.uygula)
    except (subprocess.SubprocessError, OSError, ValueError, KeyError) as h:
        print(f"Tür denetimi çalışamadı, iş durmaz: {type(h).__name__} {getattr(h, 'stderr', '') or ''}".strip(), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
