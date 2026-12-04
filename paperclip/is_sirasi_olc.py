#!/usr/bin/env python3
"""İş sırası kuralının altı sayısını ölçer (AJA-6848 karar belgesi, 6. bölüm).

Araç varsayılan olarak yalnız okur. `--duzelt` bayrağı verilirse açık PR
işlerinin önceliğini "high" yapar. Bayrak "critical" işlere dokunmaz,
önceliği hiç düşürmez ve bir çalışmada en çok 20 işe yazar.
"""
import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen


KAPALI = {"done", "cancelled"}
ONCELIK_SIRASI = {"low": 0, "medium": 1, "high": 2, "critical": 3}
EN_COK_YAZMA = 20
ESIK = 20
KARAR_ANI = "2026-12-03T15:14:00+00:00"
PANO_YOLU = "src/data/task-board.json"
PR_DEPOLARI = ("atonota/corecore", "atonota/corecore-web")
SITE_ADRESLERI = ("corecore.dev", "corecore.app", "atonota.com", "idpass.dev")
SITE_DISI_SOZLER = ("brand_domain", "ingilizce", "çevir")

PR_NUMARASI = re.compile(r"(?:\bpr\s*#?\s*\d+|#\d+)")
PR_SOZU = re.compile(r"(?:\bqa\b|incele|birleştir|committer|kabul)")

PR_ISI_KURALI = (
    "Açık iş (durumu done ya da cancelled değil). Başlıkta PR numarası var "
    "(\"PR 12\", \"PR #12\" ya da \"#12\"). Başlıkta şu sözlerden biri de var: "
    "QA, incele, birleştir, Committer, kabul."
)
MVP_KURALI = (
    "frappesetup origin/main dalındaki task-board.json. Düzeyi mvp, "
    "durumu in-progress olan kalemler."
)
ERKEN_KURALI = (
    "Düzeyi mvp olan kalem, taban commit'inde in-progress ya da done değildi. "
    "Kalem şimdi in-progress ya da done durumunda. Sürmekte olan kalem "
    f"{ESIK}'den çoksa bu kalemler sayılır. \"Neden: engel\" istisnasını "
    "araç görmez, PO ayrıca denetler."
)
PR_ACIK_KURALI = "gh pr list --state open komutunun verdiği açık PR sayısı."
SITE_KURALI = (
    "Açık iş, bir ajana atanmış ve karar anından ("
    + KARAR_ANI
    + ") sonra açılmış. Başlıkta şu adreslerden biri geçer: "
    + ", ".join(SITE_ADRESLERI)
    + ". Başlıkta BRAND_DOMAIN, İngilizce ya da çevir sözü geçen iş site "
    "yapımı sayılmaz."
)
DIKKAT_KURALI = (
    "Kod işi, PR işi olmayan açık iştir. Critical kod işleri karşılaştırmaya "
    "girmez. PR işinin önceliği, kod işlerinin en yüksek önceliğinden "
    "düşükse araç DİKKAT yazar."
)


def kucult(text):
    """Başlığı karşılaştırma için küçültür. "İ", "I" ve "ı" harfi "i" olur."""
    return text.replace("İ", "i").lower().replace("ı", "i")


def pr_isi_mi(title):
    title = kucult(title or "")
    return bool(PR_NUMARASI.search(title) and PR_SOZU.search(title))


def acik(issue):
    return issue.get("status") not in KAPALI


def oncelik(issue):
    return ONCELIK_SIRASI.get(issue.get("priority"), 1)


def zaman(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def site_isi_mi(issue):
    title = kucult(issue.get("title") or "")
    return (
        acik(issue)
        and bool(issue.get("assigneeAgentId"))
        and any(adres in title for adres in SITE_ADRESLERI)
        and not any(soz in title for soz in SITE_DISI_SOZLER)
    )


def mvp_durumlari(pano):
    return {
        key: item.get("status")
        for key, item in pano.get("items", {}).items()
        if item.get("level") == "mvp"
    }


def olcum(issues, pano, taban_pano, pr_sayilari, esik=ESIK):
    simdi = mvp_durumlari(pano)
    taban = mvp_durumlari(taban_pano)
    surmekte = sum(1 for status in simdi.values() if status == "in-progress")
    basladi = {"in-progress", "done"}
    erken = []
    if surmekte > esik:
        erken = sorted(
            (key for key, status in simdi.items()
             if status in basladi and taban.get(key) not in basladi),
            key=lambda key: (re.sub(r"\d", "", key), int(re.sub(r"\D", "", key) or 0)),
        )
    acik_isler = [issue for issue in issues if acik(issue)]
    pr_isleri = sorted(
        (issue for issue in acik_isler if pr_isi_mi(issue.get("title"))),
        key=lambda issue: issue.get("issueNumber", 0),
    )
    kod_oncelikleri = [
        oncelik(issue) for issue in acik_isler
        if not pr_isi_mi(issue.get("title")) and issue.get("priority") != "critical"
    ]
    tavan = max(kod_oncelikleri, default=-1)
    site_acik = sorted((i for i in issues if site_isi_mi(i)),
                       key=lambda i: i.get("issueNumber", 0))
    karar = zaman(KARAR_ANI)
    return {
        "surmekte": surmekte,
        "esik": esik,
        "erken": erken,
        "pr_isleri": pr_isleri,
        "pr_oncelik": Counter(issue.get("priority") for issue in pr_isleri),
        "dusuk": [issue for issue in pr_isleri if oncelik(issue) < tavan],
        "kod_tavan": tavan,
        "pr": dict(pr_sayilari),
        "site_acik": site_acik,
        "site_yeni": [i for i in site_acik if zaman(i["createdAt"]) >= karar],
    }


def rapor(result):
    adlar = {value: key for key, value in ONCELIK_SIRASI.items()}
    satirlar = ["İş sırası ölçümü (AJA-6848 karar belgesi, 6. bölüm)", ""]

    def olcu(no, ad, sayi, kural, ekler=()):
        satirlar.append(f"{no}. {ad}: {sayi}")
        satirlar.append(f"   Kural: {kural}")
        satirlar.extend(f"   {ek}" for ek in ekler)
        satirlar.append("")

    olcu(1, "Sürmekte olan MVP kalemi", result["surmekte"], MVP_KURALI,
         [f"Hedef: {result['esik']} ya da daha az."])
    olcu(2, "Eşikten önce başlayan yeni MVP kalemi", len(result["erken"]),
         ERKEN_KURALI, [", ".join(result["erken"])] if result["erken"] else [])
    dagilim = ", ".join(
        f"{ad} {result['pr_oncelik'].get(ad, 0)}"
        for ad in ("critical", "high", "medium", "low")
    )
    olcu(3, "Açık PR işi (inceleme, QA, birleştirme)", len(result["pr_isleri"]),
         PR_ISI_KURALI, [f"Öncelik dağılımı: {dagilim}."])
    for no, repo in ((4, "atonota/corecore"), (5, "atonota/corecore-web")):
        olcu(no, f"Açık PR, {repo.split('/')[1]}", result["pr"].get(repo, "ölçülmedi"),
             f"{PR_ACIK_KURALI} Depo: {repo}.")
    site_ek = [f"Karar anından önce açılmış eşleşme, sayılmadı: "
               + ", ".join(i["identifier"] for i in result["site_acik"]
                           if i not in result["site_yeni"])]
    if len(result["site_acik"]) == len(result["site_yeni"]):
        site_ek = []
    if result["site_yeni"]:
        site_ek.insert(0, ", ".join(i["identifier"] for i in result["site_yeni"]))
    olcu(6, "Takımlara verilen site yapım işi", len(result["site_yeni"]),
         SITE_KURALI, site_ek)

    if result["dusuk"]:
        tavan = adlar.get(result["kod_tavan"])
        satirlar.append(
            f"DİKKAT: {len(result['dusuk'])} PR işi kod işinden düşük öncelikte. "
            f"Kod işlerinin en yüksek önceliği: {tavan}."
        )
        satirlar.extend(
            f"- {i['identifier']} ({i.get('priority')})" for i in result["dusuk"]
        )
        satirlar.append(f"Kural: {DIKKAT_KURALI}")
    return "\n".join(satirlar).rstrip() + "\n"


def duzeltilecekler(issues):
    """Önceliği yükseltilecek PR işleri: yalnız low ve medium, en çok 20."""
    adaylar = [
        issue for issue in issues
        if acik(issue) and pr_isi_mi(issue.get("title"))
        and issue.get("priority") != "critical"
        and oncelik(issue) < ONCELIK_SIRASI["high"]
    ]
    adaylar.sort(key=lambda issue: issue.get("issueNumber", 0))
    return adaylar[:EN_COK_YAZMA]


def duzelt(issues, yaz):
    yazilan = []
    for issue in duzeltilecekler(issues):
        yaz(issue)
        yazilan.append(issue)
    return yazilan


def istek(url, token, method="GET", body=None):
    data = None if body is None else json.dumps(body).encode()
    request = Request(url, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    run_id = os.environ.get("PAPERCLIP_RUN_ID")
    if run_id and method != "GET":
        request.add_header("X-Paperclip-Run-Id", run_id)
    return request


def oncelik_yukselt(api_url, token, issue):
    url = f"{api_url.rstrip('/')}/api/issues/{quote(issue['id'], safe='')}"
    with urlopen(istek(url, token, "PATCH", {"priority": "high"}), timeout=30):
        pass


def isleri_oku(api_url, company_id, token):
    endpoint = f"{api_url.rstrip('/')}/api/companies/{quote(company_id, safe='')}/issues"
    query = {"view": "index", "sortField": "id", "sortDir": "asc", "limit": 100}
    issues = []
    while True:
        with urlopen(istek(f"{endpoint}?{urlencode(query)}", token), timeout=30) as response:
            rows = json.load(response)
            if not isinstance(rows, list):
                raise ValueError("İş listesi beklenen biçimde değil.")
            issues.extend(rows)
            has_more = response.headers.get("X-Paperclip-Has-More")
            if has_more == "false":
                return issues
            cursor = response.headers.get("X-Paperclip-Next-After-Id")
            if has_more != "true" or not cursor or cursor <= query.get("afterId", ""):
                raise ValueError("API, iş listesinin tamamını okumaya izin vermedi.")
            query["afterId"] = cursor


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def pano_oku(repo, taban_ani):
    sha = git(repo, "rev-parse", "origin/main")
    taban_sha = git(repo, "log", "-1", "--format=%H", f"--before={taban_ani}",
                    "origin/main", "--", PANO_YOLU)
    if not taban_sha:
        raise ValueError("Taban anından önce pano dosyası bulunamadı.")
    pano = json.loads(git(repo, "show", f"{sha}:{PANO_YOLU}"))
    taban = json.loads(git(repo, "show", f"{taban_sha}:{PANO_YOLU}"))
    return pano, sha, taban, taban_sha


def acik_pr_say(repo):
    out = subprocess.run(
        ["gh", "pr", "list", "--repo", repo, "--state", "open", "--limit", "1000",
         "--json", "number"],
        check=True, capture_output=True, text=True,
    ).stdout
    count = len(json.loads(out))
    if count >= 1000:
        raise ValueError(f"{repo} deposunda 1000'den çok açık PR var.")
    return count


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="İş sırası kuralının altı sayısını ölçer. Varsayılan olarak yalnız okur."
    )
    parser.add_argument("--duzelt", action="store_true",
                        help="Açık PR işlerinin önceliğini high yapar (en çok 20 iş).")
    parser.add_argument("--frappesetup",
                        default=os.environ.get("FRAPPESETUP_DEPO",
                                               str(Path(__file__).resolve().parents[2] / "frappesetup")),
                        help="Görev panosunu okuyan frappesetup kopyası.")
    parser.add_argument("--taban", default=KARAR_ANI,
                        help="Eşikten önce başlayan kalemlerin taban anı.")
    args = parser.parse_args(argv)
    api_url = os.environ.get("PAPERCLIP_API_URL")
    company = os.environ.get("PAPERCLIP_COMPANY_ID")
    token = os.environ.get("PAPERCLIP_API_KEY")
    if not api_url or not company:
        parser.error("PAPERCLIP_API_URL ve PAPERCLIP_COMPANY_ID değişkenlerini verin.")
    url = urlsplit(api_url)
    if url.scheme != "https" and not (
        url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        parser.error("Uzak Paperclip adresi HTTPS kullanmalı.")
    try:
        issues = isleri_oku(api_url, company, token)
        pano, sha, taban, taban_sha = pano_oku(args.frappesetup, args.taban)
        pr_sayilari = {repo: acik_pr_say(repo) for repo in PR_DEPOLARI}
    except (OSError, ValueError, KeyError, TypeError,
            subprocess.CalledProcessError) as error:
        parser.exit(1, f"Ölçüm yapılamadı. {error}\n")
    print(rapor(olcum(issues, pano, taban, pr_sayilari)))
    print(f"Pano commit'i: {sha[:10]}. Taban commit'i: {taban_sha[:10]}.")
    if not args.duzelt:
        print("Araç yalnız okudu. Önceliği yükseltmek için --duzelt verin.")
        return
    try:
        yazilan = duzelt(issues, lambda issue: oncelik_yukselt(api_url, token, issue))
    except OSError as error:
        parser.exit(1, f"Öncelik yazılamadı. {error}\n")
    kalan = len([i for i in issues if acik(i) and pr_isi_mi(i.get("title"))
                 and i.get("priority") in ("low", "medium")]) - len(yazilan)
    print(f"Önceliği high yapılan PR işi: {len(yazilan)}.")
    for issue in yazilan:
        print(f"- {issue['identifier']} ({issue.get('priority')} → high)")
    if kalan > 0:
        print(f"Sınır {EN_COK_YAZMA} iştir. Düşük öncelikli {kalan} PR işi kaldı.")


if __name__ == "__main__":
    main()
