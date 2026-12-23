/**
 * Branch updates and merges whose commits carry the configured author.
 *
 * Owner rule, 27 Kasım 2026: every commit ProPR creates has
 * karacaismail as author and committer. GitHub's update-branch and merge
 * APIs create commits whose author is the GitHub App bot, so ProPR uses
 * these two operations instead:
 *
 * - updateBranchAsAuthor merges the base into the PR branch with local git,
 *   as PROPR_AGENT_COMMIT_AUTHOR_NAME / _EMAIL, and pushes with a lease on the
 *   head ProPR evaluated.
 * - fastForwardMerge moves the base branch to the PR head. No commit is
 *   created. It runs only when the head already contains the base; otherwise
 *   nothing merges, and there is no fallback to GitHub's merge API.
 *
 * Errors use the update-branch API's shape (status 422 and "conflict" or
 * "expected head sha"), so ProPR's existing handling applies unchanged.
 */
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { mkdtemp, rm } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

const run = promisify(execFile);
const GIT_TIMEOUT_MS = 10 * 60 * 1000;

function hata(status, message) {
    return Object.assign(new Error(message), { status, response: { data: { message } } });
}

function gizle(metin, gizliler) {
    let sonuc = String(metin || '');
    for (const g of gizliler) if (g) sonuc = sonuc.split(g).join('***');
    return sonuc.replace(/x-access-token:[^@\s]+@/g, 'x-access-token:***@');
}

function yazarDenetle(author) {
    if (!author?.name || !author?.email || /\[bot\]/i.test(author.name) || /\[bot\]/i.test(author.email)) {
        throw hata(500, 'Commit author is not configured (PROPR_AGENT_COMMIT_AUTHOR_NAME / _EMAIL); refusing to create a commit');
    }
}

async function prOku(octokit, owner, repo, prNumber) {
    const pr = (await octokit.request('GET /repos/{owner}/{repo}/pulls/{pull_number}', { owner, repo, pull_number: prNumber })).data;
    if (!pr.head?.repo || pr.head.repo.full_name !== pr.base?.repo?.full_name) {
        throw hata(403, 'The head ref is in another repository; ProPR updates only same-repository branches');
    }
    return pr;
}

export async function updateBranchAsAuthor({ owner, repo, prNumber, headSha, octokit, author, remoteUrl }) {
    yazarDenetle(author);
    const pr = await prOku(octokit, owner, repo, prNumber);
    if (pr.head.sha !== headSha) throw hata(422, 'expected head sha does not match the current head ref');
    const head = pr.head.ref;
    const base = pr.base.ref;
    const url = await remoteUrl();
    const dir = await mkdtemp(path.join(os.tmpdir(), 'propr-guncelle-'));
    const env = {
        ...process.env, GIT_TERMINAL_PROMPT: '0',
        GIT_AUTHOR_NAME: author.name, GIT_AUTHOR_EMAIL: author.email,
        GIT_COMMITTER_NAME: author.name, GIT_COMMITTER_EMAIL: author.email,
    };
    const git = (...args) => run('git', ['-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false', ...args],
        { cwd: dir, env, timeout: GIT_TIMEOUT_MS, maxBuffer: 64 * 1024 * 1024 });
    try {
        await git('init', '-q');
        await git('remote', 'add', 'origin', url);
        await git('fetch', '-q', 'origin', `+refs/heads/${base}:refs/remotes/origin/${base}`, `+refs/heads/${head}:refs/remotes/origin/${head}`);
        const uzakHead = (await git('rev-parse', `refs/remotes/origin/${head}`)).stdout.trim();
        if (uzakHead !== headSha) throw hata(422, 'expected head sha does not match the current head ref');
        await git('checkout', '-q', '-B', head, `refs/remotes/origin/${head}`);
        try {
            await git('merge', '--no-ff', '--no-edit', '-m', `Merge branch '${base}' into ${head}`, `refs/remotes/origin/${base}`);
        }
        catch {
            await git('merge', '--abort').catch(() => undefined);
            throw hata(422, 'Merge conflict between the base branch and the head branch');
        }
        try {
            await git('push', '-q', `--force-with-lease=refs/heads/${head}:${headSha}`, 'origin', `HEAD:refs/heads/${head}`);
        }
        catch (pushError) {
            if (/stale info|rejected|fetch first|non-fast-forward/i.test(pushError.stderr || pushError.message)) {
                throw hata(422, 'expected head sha does not match the current head ref');
            }
            throw pushError;
        }
        return { headSha: (await git('rev-parse', 'HEAD')).stdout.trim() };
    }
    catch (error) {
        if (error.status) throw error;
        throw hata(500, gizle(error.stderr || error.message, [url]));
    }
    finally {
        await rm(dir, { recursive: true, force: true }).catch(() => undefined);
    }
}

export async function fastForwardMerge({ owner, repo, prNumber, sha, octokit }) {
    try {
        const pr = await prOku(octokit, owner, repo, prNumber);
        if (pr.state !== 'open') return { success: false, error: 'Pull request is not open' };
        if (sha && pr.head.sha !== sha) return { success: false, error: 'Head branch was modified. Review and try the merge again.' };
        const headSha = pr.head.sha;
        const cmp = (await octokit.request('GET /repos/{owner}/{repo}/compare/{basehead}', { owner, repo, basehead: `${pr.base.ref}...${headSha}` })).data;
        if (cmp.behind_by !== 0) {
            return { success: false, error: `Head is ${cmp.behind_by} commit(s) behind ${pr.base.ref}; a fast-forward is not possible` };
        }
        await octokit.request('PATCH /repos/{owner}/{repo}/git/refs/{ref}', { owner, repo, ref: `heads/${pr.base.ref}`, sha: headSha, force: false });
        return { success: true, merged: true, sha: headSha };
    }
    catch (error) {
        return { success: false, error: error.response?.data?.message || error.message };
    }
}
