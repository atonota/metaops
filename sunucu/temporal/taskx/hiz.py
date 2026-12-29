"""Store TaskX counts only. No issue text, credentials or PR data."""

import os
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime, timedelta

SAAT = timedelta(hours=1)


def olc(yol, an, olaylar, ana_dal):
    """Count distinct current Plane completions in (start, end] and whole clock hours."""
    gun = an - 24 * SAAT
    son = an.replace(minute=0, second=0, microsecond=0)
    biten = {}
    for olay in olaylar:
        t = datetime.fromisoformat(olay["an"])
        if t.tzinfo is None:
            t = t.replace(tzinfo=UTC)
        t = t.astimezone(an.tzinfo)
        if t <= an:
            k = olay["proje"], olay["kimlik"]
            biten[k] = max(t, biten.get(k, t))
    adetler = Counter(
        t.replace(minute=0, second=0, microsecond=0) for t in biten.values()
    )
    saatler = [son - n * SAAT for n in range(1, 25)]
    son_saat = sum(t > an - SAAT for t in biten.values())
    son_gun = sum(t > gun for t in biten.values())
    baslangic = int(os.environ.get("TQ_HIZ_BASLANGIC", "652"))
    dakika = int(an.timestamp()) // 60
    with closing(sqlite3.connect(yol, timeout=3)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS olcum (an INTEGER PRIMARY KEY, ana_dal INTEGER,"
            " son_saat INTEGER, son_gun INTEGER, baslangic INTEGER)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS saat (an TEXT PRIMARY KEY, adet INTEGER)"
        )
        db.execute(
            "INSERT OR REPLACE INTO olcum VALUES(?,?,?,?,?)",
            (dakika, ana_dal, son_saat, son_gun, baslangic),
        )
        db.executemany(
            "INSERT OR REPLACE INTO saat VALUES(?,?)",
            [(t.isoformat(), adetler[t]) for t in saatler],
        )
        rows = db.execute(
            "SELECT an,adet FROM saat WHERE an < ? ORDER BY an DESC LIMIT 24",
            (son.isoformat(),),
        ).fetchall()
    return {
        "an": an.isoformat(),
        "baslangic": baslangic,
        "ana_dal": ana_dal,
        "son_saat": son_saat,
        "son_gun": son_gun,
        "saatler": [{"an": t, "adet": n} for t, n in rows],
    }
