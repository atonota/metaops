#!/usr/bin/python3 -I
"""Tek seferlik (kullanici "tek seferlik cron kur", 28 Kasim 2026): 1 Aralik 2026 Paperclip Summaries ve Status Cards acilir, sonra is kendini siler."""
import os,json, os, subprocess, time, urllib.request
LOG=os.path.expanduser("~/.config/orkestrator/ozet_ac.log")
PL=os.path.expanduser("~/Library/LaunchAgents/com.orkestrator.ozet-ac.plist")
def log(m):
    open(LOG,"a").write(time.strftime("%F %T ")+m+"\n")
if time.time() < 1796108400:  # 1 Aralik 2026 10:00 (UTC+3) oncesi calismaz
    log("erken, atlandi"); raise SystemExit
try:
    r=urllib.request.Request(os.environ.get("PAPERCLIP_API","http://127.0.0.1:3100/api")+"/instance/settings/experimental",data=json.dumps({"enableSummaries":True,"enableStatusCards":True}).encode(),method="PATCH",headers={"Content-Type":"application/json"})
    d=json.load(urllib.request.urlopen(r,timeout=30))
    log("Summaries=%s StatusCards=%s"%(d.get("enableSummaries"),d.get("enableStatusCards")))
    ok=d.get("enableSummaries") and d.get("enableStatusCards")
except Exception as e:
    log("HATA "+str(e)); ok=False
if ok:
    subprocess.run(["launchctl","bootout","gui/%d"%os.getuid(),PL]); os.remove(PL); log("is kendini sildi")
