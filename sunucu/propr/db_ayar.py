"""Two settings in the copied ProPR database, before the b3d stack starts.

1. settings.worker_concurrency 4 -> 8 (owner, 23 Aralık 2026).
2. atonota/idpass joins repos_to_monitor, set up like atonota/metaops.
A copy of the database is kept next to it first.
"""
import json, shutil, sqlite3, sys, uuid

DB = "/srv/propr/desktop/local-runtime/data/propr.sqlite"
shutil.copy2(DB, DB + ".tasima-oncesi")
c = sqlite3.connect(DB)
c.execute("pragma wal_checkpoint(TRUNCATE)")
ayar = json.loads(c.execute("select value from system_configs where key='settings'").fetchone()[0])
ayar["worker_concurrency"] = 8
depolar = json.loads(c.execute("select value from system_configs where key='repos_to_monitor'").fetchone()[0])
if not any(d["name"] == "atonota/idpass" for d in depolar):
    ornek = next(d for d in depolar if d["name"] == "atonota/metaops")
    depolar.append(dict(ornek, id=str(uuid.uuid4()), name="atonota/idpass", alias="idpass", enabled=True))
with c:
    c.execute("update system_configs set value=?, updated_at=datetime('now') where key='settings'", (json.dumps(ayar),))
    c.execute("update system_configs set value=?, updated_at=datetime('now') where key='repos_to_monitor'", (json.dumps(depolar),))
print("kapasite:", ayar["worker_concurrency"], "depolar:", [d["name"] for d in depolar if d.get("enabled")])
print("bütünlük:", c.execute("pragma quick_check").fetchone()[0])
