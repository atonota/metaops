# Bekler: izlenen işlerden biri done/in_review/cancelled olur ya da orkestratörü anan yeni yorum gelir. En çok 60 dakika.
import os,json,urllib.request,time,re,os,sys,subprocess
B=os.environ.get('PAPERCLIP_API','http://127.0.0.1:3100/api');C=os.environ.get('PAPERCLIP_COMPANY','7a5ebc45-2e84-41af-a4ad-8d767b014f19')
def get(u):
    try: return json.load(urllib.request.urlopen(B+u,timeout=25))
    except Exception: return None
def issues():
    d=get(f'/companies/{C}/issues?limit=600') or []
    d=d if isinstance(d,list) else d.get('items',d.get('issues',[]))
    return {x['identifier']:(x['status'],x.get('updatedAt',''),x['title']) for x in d}
t0=time.strftime('%Y-%m-%dT%H:%M:%S',time.gmtime())
EKRAN=os.environ.get('ORKESTRATOR_EKRAN',os.path.expanduser('~/.local/share/orkestrator/ekran'))
ek0=set(os.listdir(EKRAN)) if os.path.isdir(EKRAN) else set()
a=issues(); hits=[]; done=[]
for n in range(120):
    time.sleep(30); b=issues()
    # Every five minutes close run records whose process died. They lock the agent after a server crash.
    if n%10==0:
        try:
            arac=os.path.join(os.environ.get('ORKESTRATOR_ARAC',os.path.expanduser('~/Documents/metaops/orkestrator')),'olu_calisma_kapat.cjs')
            cikti=subprocess.run(['node',arac,'--apply'],capture_output=True,text=True,timeout=60).stdout
            done+=[l for l in cikti.splitlines() if l.startswith('OLU KAYIT')]
        except Exception: pass
    for k,(s,u,t) in b.items():
        if k in a and a[k][0]!=s and s=='done': done.append(f'{k} {t[:70]}')
    for k,(s,u,t) in b.items():
        if u>t0 and (k not in a or a[k][1]!=u):
            cm=get(f'/issues/{k}/comments') or []
            cm=cm if isinstance(cm,list) else cm.get('items',cm.get('comments',[]))
            for c in cm:
                bd=c.get('body') or ''
                if c.get('createdAt','')>t0 and not bd.startswith('## Orkestratör') and re.search(r'siz birleştir|birleştirmeyi orkestratör|orkestratör birleştir|orkestratörün onay|orkestratöre soru|karar sizindir|kapatma kararı sizin',bd,re.I):
                    hits.append(f'YORUM {k} {c["createdAt"][11:16]} {bd[:160]!r}')
            it=get(f'/issues/{k}/interactions') or []
            it=it if isinstance(it,list) else it.get('items',it.get('interactions',[]))
            for x in it:
                # A pending card is a question or approval the team asks the user. Cards addressed to an agent are skipped.
                if x.get('status')=='pending' and x.get('createdAt','')>t0 and x.get('kind')!='connection_intent' and not x.get('addresseeAgentId'):
                    qs=((x.get('payload') or {}).get('questions') or [{}])
                    metin=x.get('title') or (x.get('payload') or {}).get('prompt') or qs[0].get('prompt') or ''
                    hits.append(f'KART {k} {x["createdAt"][11:16]} {metin[:160]!r}')
    ek=set(os.listdir(EKRAN)) if os.path.isdir(EKRAN) else set()
    for f in sorted(ek-ek0):
        if f.lower().endswith('.png'): done.append('EKRAN '+f)
    a=b
    if hits: break
print('\n'.join(dict.fromkeys(hits)) or 'ISTEK YOK'); print('BITEN:', *dict.fromkeys(done), sep='\n  '); print(time.strftime('%H:%M'),os.getloadavg())
