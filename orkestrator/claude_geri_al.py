#!/usr/bin/python3 -I
"""1 Aralik 2026: Gemini'ye gecirilen ajanlari eski Claude ayarlarina geri alir (agents.json yedeginden)."""
import os,json,os,urllib.request
b=os.environ.get("PAPERCLIP_API","http://127.0.0.1:3100/api")
rows=json.load(open(os.environ.get("AGENTS_JSON",os.path.join(os.path.dirname(os.path.abspath(__file__)),"agents.json"))))
for a in rows:
    if a["adapter_type"]!="claude_local": continue
    r=urllib.request.Request(b+"/agents/"+a["id"],data=json.dumps({"adapterType":"claude_local","adapterConfig":a["adapter_config"]}).encode(),method="PATCH",headers={"content-type":"application/json"})
    print(a["name"],json.load(urllib.request.urlopen(r))["adapterType"])
