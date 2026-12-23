// Tests for kimlikliBirlestirme.js with real git and local bare repositories.
// Run inside the ProPR image: node --test kimlikliBirlestirme.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { updateBranchAsAuthor, fastForwardMerge } from './kimlikliBirlestirme.js';

const YAZAR = { name: 'karacaismail', email: '35493655+karacaismail@users.noreply.github.com' };

function git(cwd, ...args) {
    return execFileSync('git', args, { cwd, encoding: 'utf8', env: { ...process.env, GIT_AUTHOR_NAME: 'Dev', GIT_AUTHOR_EMAIL: 'dev@example.invalid', GIT_COMMITTER_NAME: 'Dev', GIT_COMMITTER_EMAIL: 'dev@example.invalid' } }).trim();
}

function depo() {
    const kok = mkdtempSync(path.join(os.tmpdir(), 'yama-test-'));
    const uzak = path.join(kok, 'uzak.git');
    const is = path.join(kok, 'is');
    git(kok, 'init', '-q', '--bare', '-b', 'main', uzak);
    git(kok, 'clone', '-q', uzak, is);
    writeFileSync(path.join(is, 'a.txt'), 'bir\n');
    git(is, 'add', '.'); git(is, 'commit', '-qm', 'ilk'); git(is, 'push', '-q', 'origin', 'HEAD:main');
    git(is, 'checkout', '-qb', 'task/x'); writeFileSync(path.join(is, 'b.txt'), 'pr\n');
    git(is, 'add', '.'); git(is, 'commit', '-qm', 'pr işi'); git(is, 'push', '-q', 'origin', 'task/x');
    git(is, 'checkout', '-q', 'main'); writeFileSync(path.join(is, 'c.txt'), 'ana\n');
    git(is, 'add', '.'); git(is, 'commit', '-qm', 'ana dal ilerledi'); git(is, 'push', '-q', 'origin', 'main');
    return { uzak, is, head: git(uzak, 'rev-parse', 'task/x'), base: git(uzak, 'rev-parse', 'main') };
}

function sahteGithub(d, ek = {}) {
    const istekler = [];
    return {
        istekler,
        async request(rota, p) {
            istekler.push([rota, p]);
            if (rota.startsWith('GET /repos/{owner}/{repo}/pulls/')) {
                return { data: { state: 'open', head: { ref: 'task/x', sha: git(d.uzak, 'rev-parse', 'task/x'), repo: { full_name: 'o/r' } }, base: { ref: 'main', repo: { full_name: 'o/r' } } } };
            }
            if (rota.startsWith('GET /repos/{owner}/{repo}/compare/')) {
                const [b, h] = p.basehead.split('...');
                const behind = Number(git(d.uzak, 'rev-list', '--count', `${h}..${b}`));
                return { data: { behind_by: behind } };
            }
            if (rota.startsWith('PATCH /repos/{owner}/{repo}/git/refs/')) {
                if (ek.refHatasi) throw Object.assign(new Error(ek.refHatasi), { status: 422 });
                git(d.uzak, 'update-ref', `refs/${p.ref}`, p.sha);
                return { data: { object: { sha: p.sha } } };
            }
            throw new Error('beklenmeyen istek ' + rota);
        },
    };
}

const secenek = (d, gh) => ({ owner: 'o', repo: 'r', prNumber: 7, octokit: gh, author: YAZAR, remoteUrl: async () => d.uzak });

test('dal güncellemesinin yazarı ve committer\'ı karacaismail olur', async () => {
    const d = depo();
    await updateBranchAsAuthor({ ...secenek(d, sahteGithub(d)), headSha: d.head });
    const bilgi = git(d.uzak, 'log', '-1', '--format=%an <%ae>|%cn <%ce>|%P', 'task/x');
    const [yazar, committer, ebeveyn] = bilgi.split('|');
    assert.equal(yazar, `${YAZAR.name} <${YAZAR.email}>`);
    assert.equal(committer, `${YAZAR.name} <${YAZAR.email}>`);
    assert.deepEqual(ebeveyn.split(' ').sort(), [d.head, d.base].sort());
});

test('dal bu arada değiştiyse güncelleme 422 ve expected head sha verir', async () => {
    const d = depo();
    await assert.rejects(updateBranchAsAuthor({ ...secenek(d, sahteGithub(d)), headSha: d.base }),
        e => e.status === 422 && /expected head sha/i.test(e.message));
});

test('çakışmada 422 ve conflict verir, dal değişmez', async () => {
    const d = depo();
    writeFileSync(path.join(d.is, 'b.txt'), 'ana dalda başka\n');
    git(d.is, 'add', '.'); git(d.is, 'commit', '-qm', 'çakışan'); git(d.is, 'push', '-q', 'origin', 'main');
    await assert.rejects(updateBranchAsAuthor({ ...secenek(d, sahteGithub(d)), headSha: d.head }),
        e => e.status === 422 && /conflict/i.test(e.message));
    assert.equal(git(d.uzak, 'rev-parse', 'task/x'), d.head);
});

test('yazar tanımlı değilse hiçbir commit oluşmaz', async () => {
    const d = depo();
    await assert.rejects(updateBranchAsAuthor({ ...secenek(d, sahteGithub(d)), headSha: d.head, author: { name: '', email: '' } }));
    assert.equal(git(d.uzak, 'rev-parse', 'task/x'), d.head);
});

test('güncel PR ileri sarılarak birleşir, yeni commit oluşmaz', async () => {
    const d = depo();
    await updateBranchAsAuthor({ ...secenek(d, sahteGithub(d)), headSha: d.head });
    const yeniHead = git(d.uzak, 'rev-parse', 'task/x');
    const sonuc = await fastForwardMerge({ ...secenek(d, sahteGithub(d)), sha: yeniHead });
    assert.equal(sonuc.success, true);
    assert.equal(git(d.uzak, 'rev-parse', 'main'), yeniHead);
});

test('ana dalı içermeyen PR ileri sarılmaz ve başka yolla da birleşmez', async () => {
    const d = depo();
    const gh = sahteGithub(d);
    const sonuc = await fastForwardMerge({ ...secenek(d, gh), sha: d.head });
    assert.equal(sonuc.success, false);
    assert.equal(git(d.uzak, 'rev-parse', 'main'), d.base);
    assert.ok(!gh.istekler.some(([r]) => r.includes('/merge')));
});

test('koruma ileri sarmayı reddederse birleşme olmaz', async () => {
    const d = depo();
    await updateBranchAsAuthor({ ...secenek(d, sahteGithub(d)), headSha: d.head });
    const yeniHead = git(d.uzak, 'rev-parse', 'task/x');
    const gh = sahteGithub(d, { refHatasi: 'Changes must be made through a pull request.' });
    const sonuc = await fastForwardMerge({ ...secenek(d, gh), sha: yeniHead });
    assert.equal(sonuc.success, false);
    assert.match(sonuc.error, /pull request/);
    assert.ok(!gh.istekler.some(([r]) => r.includes('/merge')));
});
