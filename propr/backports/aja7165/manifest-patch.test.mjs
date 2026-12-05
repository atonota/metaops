import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';
import {
  buildServiceSpec, resolveConfig, startService, startServiceAsync,
} from './packaged-orchestrator.mjs';

const image = 'sha256:d4838988355ea538258767633d2f13483fd8a50fd672d99eec83b36a454a97a4';
const here = fileURLToPath(new URL('.', import.meta.url));
const sourcePath = join(here, 'manifest-source.json');
const source = readFileSync(sourcePath);
const services = ['daemon', 'worker', 'indexing-worker', 'api'];
const patch = (input) => spawnSync(process.execPath, [join(here, 'manifest-patch.mjs'), input], {
  encoding: 'utf8',
  timeout: 5000,
});

test('patch changes only images.app, adds localBackport and refuses a one-byte source change', () => {
  const result = patch(sourcePath);
  assert.equal(result.status, 0, result.stderr);
  const before = JSON.parse(source);
  const after = JSON.parse(result.stdout);
  assert.deepEqual(after, {
    ...before,
    images: { ...before.images, app: image },
    localBackport: {
      schemaVersion: 1,
      baseAppImage: before.images.app,
      patchedImage: image,
      modulePath: '/usr/src/app/dist/src/jobs/mergeConflictHelpers.js',
      baseModuleSha256: '8bf07cee595e3b01a4d21350c823c837f8b17f28a67b65a71d087a87f84b2bdc',
      patchedModuleSha256: '7c1bd6a06fa59b7bf08e4a4770e2b1c3e4b699d77f2e851e0e612d4017d68369',
      baseManifestSha256: 'dc39485896ad40d556556bd170909862c2f5bd7f72eeec19990b61c182ea2e16',
    },
  });

  const dir = mkdtempSync(join(here, '.manifest-test-'));
  try {
    const changed = join(dir, 'manifest.json');
    writeFileSync(changed, Buffer.concat([source, Buffer.from('\n')]));
    const rejected = patch(changed);
    assert.equal(rejected.status, 1);
    assert.equal(rejected.stdout, '');
    assert.match(rejected.stderr, /SHA-256 mismatch/);
  } finally {
    rmSync(dir, { recursive: true });
  }
});

test('packaged launcher uses the same ID on fresh worker starts', async () => {
  const result = patch(sourcePath);
  assert.equal(result.status, 0, result.stderr);
  const dir = mkdtempSync(join(here, '.manifest-test-'));
  const oldPath = process.env.PATH;
  try {
    const manifestPath = join(dir, 'manifest.json');
    const tracePath = join(dir, 'docker.log');
    writeFileSync(manifestPath, result.stdout);
    writeFileSync(join(dir, 'docker'), [
      '#!/bin/sh',
      'printf "%s\n" "$*" >> ' + JSON.stringify(tracePath),
      'case "$1 $2 $4" in',
      '  "image inspect {{.Id}}") [ "$5" = "' + image + '" ] || exit 2; printf "%s\n" "$5" ;;',
      '  "image inspect {{json .RepoDigests}}") [ "$5" = "' + image + '" ] || exit 2; printf "[]\n" ;;',
      '  "inspect "*) exit 1 ;;',
      '  "ps "*) exit 0 ;;',
      '  "run "*) exit 0 ;;',
      '  *) exit 99 ;;',
      'esac',
    ].join('\n') + '\n', { mode: 0o700 });

    // All Docker calls hit this local fixture. It has no network or daemon code.
    process.env.PATH = dir;
    const config = () => resolveConfig({}, {
      manifestPath, envFileValues: { NODE_ENV: 'production' },
      envFileLocal: join(dir, 'unused.env'),
    });
    const cfg = config();
    for (const service of services) assert.equal(buildServiceSpec(cfg, service).image, image);
    startService(cfg, 'worker');
    await startServiceAsync(config(), 'worker');

    const commands = readFileSync(tracePath, 'utf8').trim().split('\n');
    assert.equal(commands.filter(line => line === 'image inspect --format {{.Id}} ' + image).length, 2);
    assert.equal(commands.filter(line => line === 'image inspect --format {{json .RepoDigests}} ' + image).length, 2);
    const runs = commands.filter(line => line.startsWith('run '));
    assert.equal(runs.length, 2);
    for (const line of runs) assert.ok(line.split(' ').includes(image));
    assert.ok(commands.every(line => /^(image inspect |inspect |ps |run )/.test(line)));
  } finally {
    if (oldPath === undefined) delete process.env.PATH;
    else process.env.PATH = oldPath;
    rmSync(dir, { recursive: true });
  }
});
