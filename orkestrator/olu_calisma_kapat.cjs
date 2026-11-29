#!/usr/bin/env node
// Cancel Paperclip run records whose process is gone.
//
// After a server crash a run can stay "running" although its process died.
// Paperclip then starts no new run for that agent. This script finds such
// records and cancels them through the API. Without --apply it only lists them.
//
// Environment: PAPERCLIP_API, PAPERCLIP_PG_MODULE, PAPERCLIP_DB_PORT, OLU_CALISMA_MIN_SANIYE,
// OLU_CALISMA_ONCESI (epoch seconds; only runs started before it are considered).
const fs = require('fs');
const os = require('os');
const path = require('path');

function findPgModule() {
  if (process.env.PAPERCLIP_PG_MODULE) return process.env.PAPERCLIP_PG_MODULE;
  const root = path.join(os.homedir(), '.npm', '_npx');
  for (const dir of fs.readdirSync(root)) {
    const modules = path.join(root, dir, 'node_modules');
    if (fs.existsSync(path.join(modules, '@paperclipai')) && fs.existsSync(path.join(modules, 'pg'))) {
      return path.join(modules, 'pg');
    }
  }
  throw new Error('pg module not found; set PAPERCLIP_PG_MODULE');
}

function processIsAlive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch (error) {
    // EPERM means the process exists but belongs to someone else.
    return error.code === 'EPERM';
  }
}

async function main() {
  const { Client } = require(findPgModule());
  const api = process.env.PAPERCLIP_API || 'http://127.0.0.1:3100/api';
  const minAge = Number(process.env.OLU_CALISMA_MIN_SANIYE || 180);
  const apply = process.argv.includes('--apply');
  const before = process.env.OLU_CALISMA_ONCESI ? Number(process.env.OLU_CALISMA_ONCESI) : Infinity;
  const client = new Client({
    host: '127.0.0.1', port: Number(process.env.PAPERCLIP_DB_PORT || 54329),
    user: 'paperclip', password: 'paperclip', database: 'paperclip',
  });
  await client.connect();
  const result = await client.query(
    "select r.id, a.name, r.process_pid as pid, " +
    "extract(epoch from now() - coalesce(r.process_started_at, r.started_at))::int as age, " +
    "extract(epoch from coalesce(r.process_started_at, r.started_at))::bigint as started " +
    "from heartbeat_runs r join agents a on a.id = r.agent_id where r.status = 'running'");
  await client.end();
  for (const run of result.rows) {
    if (!run.pid || run.age < minAge || processIsAlive(run.pid)) continue;
    // A run the current server started may still be finishing; leave it alone.
    if (run.started != null && Number(run.started) >= before) continue;
    if (!apply) {
      console.log(`OLU ${run.name} pid ${run.pid}`);
      continue;
    }
    const response = await fetch(`${api}/heartbeat-runs/${run.id}/cancel`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
    });
    if (response.ok) {
      console.log(`OLU KAYIT KAPANDI ${run.name} (${response.status})`);
    } else {
      console.error(`OLU KAYIT KAPANMADI ${run.name} (${response.status})`);
      process.exitCode = 1;
    }
  }
}

main().catch((error) => { console.error('olu_calisma_kapat: ' + error.message); process.exit(1); });
