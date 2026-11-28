#!/usr/bin/python3 -I
"""One-off reminder (user-approved cron, 28 Nov 2026): Sunday 30 Nov 2026 09:00 remind about ProPR Ultrafix + automatic escalation, then remove itself."""
import os,datetime, json, os, subprocess, urllib.request
PLIST = os.path.expanduser("~/Library/LaunchAgents/com.orkestrator.ultrafix-hatirlat.plist")
now = datetime.datetime.now()
if now < datetime.datetime(2026, 11, 30, 9, 0):
    raise SystemExit("henüz zamanı değil")
msg = "Hatırlatma: ProPR'da Ultrafix açılsın mı? Açılınca Otomatik yükseltme de açılacak. Önce Claude hesaplarının kotası kontrol edilecek."
subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "Orkestratör hatırlatması" sound name "Glass"'])
body = {"title": "Hatırlatma: ProPR Ultrafix ve otomatik yükseltme (müşteri kararı 28 Kasım 2026)",
        "assigneeAgentId": "b861aee9-81c2-48d2-aa45-6b7fc1b22fc7",
        "projectId": "9610132e-ee0b-4fcc-a038-9490795e9e76", "priority": "high",
        "description": "Müşterinin tek seferlik hatırlatması çalıştı: " + now.strftime("%d.%m.%Y %H:%M") +
        ".\n\nOrkestratör müşteriye şunu soracak: ProPR'da Ultrafix açılsın mı? Müşteri kararı: Ultrafix açılınca Otomatik yükseltme (automatic escalation) de açılır. Önce Claude hesaplarının kotası kontrol edilir. Bu kayıt yalnız hatırlatmadır; ayarı orkestratör müşteri onayıyla değiştirir."}
req = urllib.request.Request(os.environ.get("PAPERCLIP_API","http://127.0.0.1:3100/api")+"/companies/"+os.environ.get("PAPERCLIP_COMPANY","7a5ebc45-2e84-41af-a4ad-8d767b014f19")+"/issues", data=json.dumps(body).encode(), headers={"content-type": "application/json"}, method="POST")
try:
    print(urllib.request.urlopen(req, timeout=30).read()[:120])
except Exception as e:
    print("paperclip kaydı açılamadı", e)
subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", PLIST])
os.remove(PLIST)
