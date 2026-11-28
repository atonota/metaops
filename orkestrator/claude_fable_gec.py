#!/usr/bin/python3 -I
"""28 Kasim 2026: kullanici "fable kullansinlar" dedi. Eski Claude ayarlarini model=claude-fable-5-2 ile geri yukler."""
import os,json,os,urllib.request
b=os.environ.get("PAPERCLIP_API","http://127.0.0.1:3100/api")
rows=json.load(open(os.environ.get("AGENTS_JSON",os.path.join(os.path.dirname(os.path.abspath(__file__)),"agents.json"))))
for a in rows:
    if a["adapter_type"]!="claude_local": continue
    cfg=dict(a["adapter_config"]); cfg["model"]="claude-fable-5-2"
    r=urllib.request.Request(b+"/agents/"+a["id"],data=json.dumps({"adapterType":"claude_local","adapterConfig":cfg}).encode(),method="PATCH",headers={"content-type":"application/json"})
    o=json.load(urllib.request.urlopen(r)); print(a["name"],o["adapterType"],o["adapterConfig"].get("model"))
