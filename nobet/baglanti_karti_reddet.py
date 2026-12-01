#!/usr/bin/env python3
"""Decline "Connect Anthropic" cards that Paperclip opened for a usage limit.

Paperclip classifies some usage-limit failures as claude_auth_required and
opens a connection card. The issue does not run while the card is pending.
With the account pool the login is not broken, so the card is noise.

SecOps (AJA-4268) requires all of these before a card is declined:

  1. the card names the run that opened it (sourceRunId) and that run exists,
  2. that run failed with error code claude_auth_required and a usage-limit text,
  3. the card's payload.serviceSlug is "anthropic",
  4. the card and its run belong to this company (PAPERCLIP_COMPANY_ID).

Any other card is left alone and printed with "INCELE". Every declined card id
is written to the duty log. No decline is sent while the 1-minute load is at or
above NOBET_YUK_SINIR. Reads and declines use the Paperclip API.
Exit code: 0 when nothing is left, 1 when a card needs a look.
"""
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paperclip_baglanti as pc  # noqa: E402

LIMIT_RE = re.compile(r"hit your .*limit|usage limit|out of usage", re.I)
AUTH_CODE = "claude_auth_required"
SERVICE = "anthropic"

PAGE_SIZE = 100
ID_RE = re.compile(r"[a-zA-Z0-9_-]+")


def valid_id(value):
    return isinstance(value, str) and ID_RE.fullmatch(value) is not None


def read_cards(company):
    """Read all issue pages before declining cards, in creation order."""
    cards = []
    after_id = ""
    page_path = f"/companies/{company}/issues?limit={PAGE_SIZE}&sortField=id&sortDir=asc"
    while True:
        path = f"{page_path}&afterId={after_id}" if after_id else page_path
        status, issues = pc.get(path)
        if status != 200 or not isinstance(issues, list):
            raise RuntimeError(f"Paperclip iş listesi okunamadı (HTTP {status}).")
        if not issues:
            break
        for issue in issues:
            issue_id = issue.get("id") if isinstance(issue, dict) else None
            if not valid_id(issue_id) or issue_id <= after_id or issue.get("companyId") != company:
                raise RuntimeError("Paperclip iş listesi doğrulanamadı.")
            after_id = issue_id
            status, interactions = pc.get(f"/issues/{issue_id}/interactions")
            if status != 200 or not isinstance(interactions, list):
                raise RuntimeError(f"Paperclip kart listesi okunamadı (HTTP {status}).")
            for card in interactions:
                if not isinstance(card, dict):
                    raise RuntimeError("Paperclip kart kaydı doğrulanamadı.")
                if card.get("kind") == "connection_intent" and card.get("status") == "pending":
                    cards.append((issue, card))
    return sorted(cards, key=lambda item: item[1].get("createdAt") or "")


def check_card(card, issue, company):
    """Return a review reason or the verified source run's usage-limit text."""
    if card.get("companyId") != company:
        return "baska sirket", None
    if card.get("issueId") != issue["id"] or not issue.get("identifier"):
        return "kart isi dogrulanamadi", None
    if not valid_id(card.get("id")):
        return "kart kimligi dogrulanamadi", None
    payload = card.get("payload")
    service = payload.get("serviceSlug") if isinstance(payload, dict) else None
    if service != SERVICE:
        return "servis %s" % (service or "yok"), None
    source_run = card.get("sourceRunId")
    if not valid_id(source_run):
        return "kaynak calisma yok", None
    status, run = pc.get(f"/heartbeat-runs/{source_run}")
    if status != 200 or not isinstance(run, dict):
        return f"kaynak calisma okunamadi (HTTP {status})", None
    if run.get("id") != source_run:
        return "kaynak calisma kimligi dogrulanamadi", None
    if run.get("companyId") != company:
        return "kaynak calisma sirketi dogrulanamadi", None
    context = run.get("contextSnapshot")
    context = context if isinstance(context, dict) else {}
    issue_ids = [value for value in (run.get("nativeIssueId"), context.get("issueId"), context.get("taskId"))
                 if value is not None]
    if not issue_ids or any(value != issue["id"] for value in issue_ids):
        return "kaynak calisma isi dogrulanamadi", None
    if "errorCode" not in run:
        return "hata kodu gorunmuyor", None
    if run["errorCode"] != AUTH_CODE:
        return "hata kodu %s" % (run["errorCode"] or "yok"), None
    error = run.get("error")
    if not isinstance(error, str) or not LIMIT_RE.search(error):
        return "sinir hatasi degil", None
    return None, error


def reason_text(error):
    match = re.search(r"You've hit your [^·\"]*limit[^\"]{0,60}", error or "")
    text = ("Nöbet notu, " + time.strftime("%d.%m.%Y") + ". Bu kart gereksiz açıldı. "
            "Hesap girişi bozuk değil. Havuzdaki bir hesap kullanım sınırına ulaştı. "
            "Paperclip bu hatayı giriş hatası sandı. Havuz dolan hesabı kapattı. "
            "Sonraki çalışma boş bir hesapla sürer. Lütfen işe kaldığınız yerden devam edin.")
    if match:
        text += " Hata metni: " + match.group(0).strip()
    return text


def main(post=None, load=None, sleep=None):
    post = post or pc.post
    sleep = sleep or time.sleep
    company = os.environ.get("PAPERCLIP_COMPANY_ID") or ""
    if not valid_id(company):
        print("INCELE PAPERCLIP_COMPANY_ID yok; sirket denetlenemedigi icin hicbir kart reddedilmedi")
        return 1
    if not pc.wait_for_load(load=load, sleep=sleep):
        print("Yük yüksek. Kart adımı çalışmadı.")
        return 1
    cards = read_cards(company)
    if not cards:
        print("bekleyen baglanti karti yok")
        return 0
    left = 0
    for issue, card in cards:
        identifier = issue.get("identifier")
        why, error = check_card(card, issue, company)
        if why:
            print("INCELE", identifier, card.get("id"), why)
            left += 1
            continue
        if not pc.wait_for_load(load=load, sleep=sleep):
            print("yuk yuksek,", identifier, "reddedilmedi")
            left += 1
            continue
        status, body = post("/connection-intents/%s/decline" % card["id"], {"reason": reason_text(error)})
        if 200 <= status < 300:
            pc.log("Bağlantı kartı reddedildi: kart %s, iş %s, çalışma %s." % (card["id"], identifier, card["sourceRunId"]))
        else:
            print("HATA", identifier, card["id"], status, str(body.get("error"))[:160])
            left += 1
        sleep(4)
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
