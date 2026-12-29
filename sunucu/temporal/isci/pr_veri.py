"""TaskX consumes only repository and pull metadata. No credentials leave this process."""
import json
import time
from pathlib import Path

import plane

YOL = Path("/sure/pr.json")
FILTRE = """[.[] | {html_url, number, state, merged_at, updated_at,
             base:{ref:.base.ref},head:{ref:.head.ref},title}]"""


def guncelle(yaz, yol=YOL):
    veri = {"surum": 1, "pulls": {}, "son": {}}
    if yol.exists():
        if time.time() - yol.stat().st_mtime < 300:
            return
        try:
            prior = json.loads(yol.read_text())
            if prior.get("surum") == 1:
                veri = prior
        except (AttributeError, ValueError):
            pass
    for _, depo in plane.URUNLER.values():
        son = veri["son"].get(depo)
        for page in range(1, 51):
            args = f"state=all&sort=updated&direction=desc&per_page=100&page={page}"
            rows = plane._gh_json("api", f"repos/{depo}/pulls?{args}", "--jq", FILTRE)
            if not isinstance(rows, list):
                raise ConnectionError(depo)
            for row in rows:
                if not row["html_url"].startswith(f"https://github.com/{depo}/pull/"):
                    raise ValueError(depo)
                veri["pulls"][row["html_url"]] = row
            if page == 1 and rows:
                veri["son"][depo] = rows[0]["updated_at"]
            if len(rows) < 100 or (son and rows[-1]["updated_at"] < son):
                break
        else:
            raise ValueError("Eksik liste")
    yaz(yol, veri)
