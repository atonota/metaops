#!/usr/bin/env python3
"""Map every Paperclip agent to a role group from roller.json.

Writes {agent_id: {"ad": name, "grup": group}} for the Claude pool.
Usage: rol_esle.py <roller.json> <output.json>
Environment: PAPERCLIP_API, PAPERCLIP_COMPANY.
"""
import json
import os
import sys
import urllib.request

API = os.environ.get("PAPERCLIP_API", "http://127.0.0.1:3100/api")
SIRKET = os.environ.get("PAPERCLIP_COMPANY", "7a5ebc45-2e84-41af-a4ad-8d767b014f19")


def grup_bul(ad, roller):
    for grup, tanim in roller.get("gruplar", {}).items():
        if any(d in " " + ad for d in tanim.get("desen", [])):
            return grup
    return roller.get("varsayilan_grup")


def main():
    roller_yolu, cikti = sys.argv[1], sys.argv[2]
    with open(roller_yolu) as fh:
        roller = json.load(fh)
    veri = json.load(urllib.request.urlopen(API + "/companies/%s/agents" % SIRKET, timeout=30))
    ajanlar = veri if isinstance(veri, list) else veri.get("items", veri.get("agents", []))
    eslesme = {a["id"]: {"ad": a["name"], "grup": grup_bul(a["name"], roller)} for a in ajanlar}
    with open(cikti + ".tmp", "w") as fh:
        json.dump(eslesme, fh, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(cikti + ".tmp", cikti)
    sayim = {}
    for v in eslesme.values():
        sayim[v["grup"]] = sayim.get(v["grup"], 0) + 1
    print(json.dumps(sayim, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
