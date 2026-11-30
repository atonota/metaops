#!/usr/bin/env python3
"""Decline "Connect Anthropic" cards that Paperclip opened for a usage limit.

Paperclip classifies some usage-limit failures as claude_auth_required and
opens a connection card. The issue does not run while the card is pending.
With the account pool the login is not broken, so the card is noise.

SecOps (AJA-4268) requires all of these before a card is declined:

  1. the card names the run that opened it (source_run_id) and that run exists,
  2. that run failed with error code claude_auth_required and a usage-limit text,
  3. the card's payload.serviceSlug is "anthropic",
  4. the card and its run belong to this company (PAPERCLIP_COMPANY_ID).

Any other card is left alone and printed with "INCELE". Every declined card id
is written to the duty log. Nothing is sent while the 1-minute load is at or
above NOBET_YUK_SINIR. The database is only read; the decline is an API call.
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

CARDS_QUERY = (
    "select t.id::text id, i.identifier, t.company_id::text company, "
    "t.payload->>'serviceSlug' service, t.source_run_id::text source_run, "
    "r.id::text run_id, r.company_id::text run_company, r.error_code run_code, r.error run_error "
    "from issue_thread_interactions t join issues i on i.id = t.issue_id "
    "left join heartbeat_runs r on r.id = t.source_run_id "
    "where t.kind = 'connection_intent' and t.status = 'pending' and t.company_id = $1::uuid "
    "order by t.created_at")


def problem(card, company):
    """Return why the card must not be declined, or None when it may be."""
    if card.get("company") != company:
        return "baska sirket"
    if card.get("service") != SERVICE:
        return "servis %s" % (card.get("service") or "yok")
    if not card.get("source_run"):
        return "kaynak calisma yok"
    if not card.get("run_id"):
        return "kaynak calisma bulunamadi"
    if card.get("run_company") not in (None, company):
        return "kaynak calisma baska sirkette"
    if card.get("run_code") != AUTH_CODE:
        return "hata kodu %s" % (card.get("run_code") or "yok")
    if not LIMIT_RE.search(card.get("run_error") or ""):
        return "sinir hatasi degil"
    return None


def reason_text(error):
    match = re.search(r"You've hit your [^·\"]*limit[^\"]{0,60}", error or "")
    text = ("Nöbet notu, " + time.strftime("%d.%m.%Y") + ". Bu kart gereksiz açıldı. "
            "Hesap girişi bozuk değil. Havuzdaki bir hesap kullanım sınırına ulaştı. "
            "Paperclip bu hatayı giriş hatası sandı. Havuz dolan hesabı kapattı. "
            "Sonraki çalışma boş bir hesapla sürer. Lütfen işe kaldığınız yerden devam edin.")
    if match:
        text += " Hata metni: " + match.group(0).strip()
    return text


def main(sql=None, post=None, load=None, sleep=None):
    sql = sql or pc.sql
    post = post or pc.post
    sleep = sleep or time.sleep
    company = os.environ.get("PAPERCLIP_COMPANY_ID") or ""
    if not company:
        print("INCELE PAPERCLIP_COMPANY_ID yok; sirket denetlenemedigi icin hicbir kart reddedilmedi")
        return 1
    cards = sql(CARDS_QUERY, (company,))
    if not cards:
        print("bekleyen baglanti karti yok")
        return 0
    left = 0
    for card in cards:
        why = problem(card, company)
        if why:
            print("INCELE", card.get("identifier"), card.get("id"), why, (card.get("run_error") or "")[:120])
            left += 1
            continue
        if not pc.wait_for_load(load=load, sleep=sleep):
            print("yuk yuksek,", card["identifier"], "reddedilmedi")
            left += 1
            continue
        status, body = post("/connection-intents/%s/decline" % card["id"], {"reason": reason_text(card.get("run_error"))})
        if 200 <= status < 300:
            pc.log("Bağlantı kartı reddedildi: kart %s, iş %s, çalışma %s." % (card["id"], card["identifier"], card["source_run"]))
        else:
            print("HATA", card["identifier"], card["id"], status, str(body.get("error"))[:160])
            left += 1
        sleep(4)
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
