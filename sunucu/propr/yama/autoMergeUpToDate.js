/**
 * `auto_merge.require_up_to_date`: merge-queue-like behaviour for ProPR's own
 * auto-merge. A candidate that passed every other gate but whose head does not
 * contain the latest base commit is updated through GitHub's update-branch API
 * instead of merged; the check-run and sweep paths re-evaluate it once CI has
 * run on the updated head.
 *
 * Per repository only one PR is brought up to date at a time (the oldest
 * eligible one holds a turn until its updated head merges, fails CI or the
 * turn expires an hour after its last branch update), and each PR gets at most `max_branch_updates_per_hour`
 * updates per hour, so a busy base branch cannot cause an update loop.
 *
 * Independently of the update turn, {@link mergeWhenUpToDate} serialises
 * ProPR's comparison-through-merge per repository, so two current heads cannot
 * both be found up to date against the same base and then merge together. The
 * ownership is renewed while its holder works and checked again right before
 * the merge; a holder that lost it does not merge and compares again later.
 *
 * A candidate this feature defers (waiting for a turn, for the ownership, for an
 * update or its rate limit) is recorded for retry, so the auto-merge sweep
 * re-evaluates it even when no further check event arrives and the PR is not a
 * plan PR (see `autoMergeUpToDateRetry.ts`).
 */
import { randomUUID } from 'node:crypto';
import logger from '../utils/logger.js';
import { getAuthenticatedOctokit, getGitHubInstallationToken } from '../auth/githubAuth.js';
import { AI_COMMIT_AUTHOR } from '../git/commitOperations.js';
import { updateBranchAsAuthor } from './kimlikliBirlestirme.js';
import { getCheckRunsStatusForRepo, getUltrafixStateRedis } from './checkRunHelpers.js';
import { recordAutoMergeDecisionEvent } from '../services/autoMergeGate.js';
import { deferForRetry } from './autoMergeUpToDateRetry.js';
import { describeAutoMergeDecision } from '../workflow/autoMergePolicy.js';
const KEY_PREFIX = 'auto-merge:up-to-date';
const HOUR_MS = 60 * 60_000;
/** A requested update that has not produced a new head yet is not requested again for this long. */
export const BRANCH_UPDATE_PENDING_MS = 10 * 60_000;
/**
 * How long the repository's update turn survives after its holder's last
 * successful branch update. Only that progress renews it: observing the same
 * head still waiting for CI does not, so a stalled PR cannot keep the turn.
 */
export const UPDATE_TURN_TTL_SECONDS = 60 * 60;
/** How long a behind PR stays eligible for the turn without being re-evaluated. */
export const ELIGIBLE_TTL_SECONDS = 10 * 60;
/**
 * How long the repository's comparison-through-merge ownership survives when
 * its holder dies mid-operation; a live holder releases it when the merge
 * attempt finishes.
 */
export const MERGE_OWNERSHIP_TTL_SECONDS = 5 * 60;
const MARKER_TTL_SECONDS = 24 * 60 * 60;
const LAST_DECISION_TTL_SECONDS = 24 * 60 * 60;
/** Renew the key's TTL only while it still holds the caller's token. */
const RENEW_IF_OWNER_SCRIPT = `
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('expire', KEYS[1], ARGV[2])
end
return 0
`;
/** Delete the key only while it still holds the caller's token. */
const RELEASE_IF_OWNER_SCRIPT = `
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
end
return 0
`;
const repoKey = (owner, repo) => `${owner}/${repo}`.toLowerCase();
const keys = (owner, repo, prNumber) => {
    const scope = repoKey(owner, repo);
    return {
        turn: `${KEY_PREFIX}:turn:${scope}`,
        merging: `${KEY_PREFIX}:merging:${scope}`,
        eligible: `${KEY_PREFIX}:eligible:${scope}`,
        seen: (pr) => `${KEY_PREFIX}:seen:${scope}#${pr}`,
        updates: `${KEY_PREFIX}:updates:${scope}#${prNumber}`,
        marker: `${KEY_PREFIX}:marker:${scope}#${prNumber}`,
        last: `${KEY_PREFIX}:last:${scope}#${prNumber}`,
    };
};
function defaultRedis(deps) {
    return deps.redis ?? getUltrafixStateRedis();
}
async function defaultOctokit(deps) {
    return deps.octokit ?? await getAuthenticatedOctokit();
}
async function defaultQueueConflictResolution(input) {
    // Loaded lazily: the detector pulls in queue and settings modules the merge path does not otherwise need.
    const { maybeQueueConflictResolution } = await import('./mergeConflictAutoResolve.js');
    const result = await maybeQueueConflictResolution({
        owner: input.owner, repoName: input.repo, prNumber: input.prNumber, trigger: 'auto_merge',
        redisClient: getUltrafixStateRedis(), correlationId: randomUUID(),
    });
    // A resolution already queued for this conflict state is as good as a new one.
    return { queued: result.outcome === 'queued' || result.reason === 'already_queued', reason: result.reason };
}
async function defaultChecksFailed(owner, repo, ref) {
    return (await getCheckRunsStatusForRepo(owner, repo, ref)).anyFailed;
}
function parseJson(raw) {
    if (!raw)
        return null;
    try {
        return JSON.parse(raw);
    }
    catch {
        return null;
    }
}
async function readMarker(redis, key) {
    const marker = parseJson(await redis.get(key));
    return marker && typeof marker.fromHead === 'string' && Number.isFinite(marker.requestedAt) ? marker : null;
}
async function recentUpdates(redis, key, now) {
    const stored = parseJson(await redis.get(key));
    return Array.isArray(stored) ? stored.filter((at) => typeof at === 'number' && now - at < HOUR_MS && at <= now) : [];
}
async function countUpdate(redis, key, now) {
    const updates = [...await recentUpdates(redis, key, now), now];
    await redis.set(key, JSON.stringify(updates), 'EX', HOUR_MS / 1000);
}
/** Give up the repository turn if this PR holds it, and leave the eligible set. */
async function leaveTurn(redis, target) {
    const k = keys(target.owner, target.repo, target.prNumber);
    if (await redis.get(k.turn) === String(target.prNumber))
        await redis.del(k.turn);
    await redis.zrem(k.eligible, String(target.prNumber));
    await redis.del(k.seen(target.prNumber));
}
/** The oldest (lowest-numbered) PR that was recently found eligible for an update. */
async function oldestEligible(redis, owner, repo) {
    const k = keys(owner, repo);
    for (const member of await redis.zrange(k.eligible, 0, -1)) {
        if (await redis.get(k.seen(member)))
            return Number(member);
        await redis.zrem(k.eligible, member);
    }
    return null;
}
async function isPullRequestOpen(octokit, owner, repo, prNumber) {
    try {
        const { data } = await octokit.request('GET /repos/{owner}/{repo}/pulls/{pull_number}', { owner, repo, pull_number: prNumber });
        return data.state === 'open';
    }
    catch {
        // Unknown: keep the turn rather than let two updates race.
        return true;
    }
}
/**
 * Record a `require_up_to_date` decision with the auto-merge decision event.
 * The check-run and sweep paths re-evaluate a waiting PR often, so a decision
 * repeated for the same head and base is recorded (and commented) only once.
 */
async function recordDecision(target, reason, options, deps) {
    const { owner, repo, prNumber, headSha } = target;
    const log = target.log ?? logger;
    const redis = defaultRedis(deps);
    const lastKey = keys(owner, repo, prNumber).last;
    const fingerprint = `${reason}:${headSha}:${options.baseSha ?? ''}:${options.detail ?? ''}`;
    if (await redis.get(lastKey) === fingerprint)
        return;
    await redis.set(lastKey, fingerprint, 'EX', LAST_DECISION_TTL_SECONDS);
    const decision = { arm: false, reason, opportunity: 'check_merge', ...(options.detail ? { detail: options.detail } : {}) };
    log.info({ owner, repo, prNumber, headSha, reason, detail: options.detail }, 'Auto-merge up-to-date decision');
    await (deps.recordDecision ?? recordAutoMergeDecisionEvent)({
        repository: `${owner}/${repo}`, prNumber, opportunity: 'check_merge', decision, action: options.action,
        headSha, ...(target.baseRef ? { baseRef: target.baseRef } : {}), ...(options.baseSha ? { baseSha: options.baseSha } : {}),
    }, {}, log);
    if (!options.comment)
        return;
    const body = describeAutoMergeDecision(decision)
        .replace('**Auto-merge not armed**', '**Auto-merge waiting**')
        .replace(/The `auto-merge` label stays in place.*$/, `\`auto_merge.require_up_to_date\` is enabled, so ProPR merges only a head that contains the latest \`${target.baseRef ?? 'base'}\` commit. `
        + 'Resolve the conflicts (or enable automatic merge-conflict resolution); auto-merge continues once CI passes on the updated head.');
    try {
        await (await defaultOctokit(deps)).request('POST /repos/{owner}/{repo}/issues/{issue_number}/comments', { owner, repo, issue_number: prNumber, body });
    }
    catch (error) {
        log.warn({ owner, repo, prNumber, error: error.message }, 'Failed to post auto-merge waiting comment');
    }
}
async function compareWithBase(octokit, target) {
    const { data } = await octokit.request('GET /repos/{owner}/{repo}/compare/{basehead}', {
        owner: target.owner, repo: target.repo, basehead: `${target.baseRef}...${target.headSha}`,
    });
    const comparison = data;
    if (typeof comparison.behind_by !== 'number' || !Number.isInteger(comparison.behind_by) || comparison.behind_by < 0) {
        throw new Error('comparison did not report behind_by');
    }
    return { behindBy: comparison.behind_by, ...(typeof comparison.base_commit?.sha === 'string' ? { baseSha: comparison.base_commit.sha } : {}) };
}
/** Whether this PR may take (or already holds) the repository's update turn; returns the PR it waits for otherwise. */
async function claimTurn(redis, octokit, target) {
    const k = keys(target.owner, target.repo, target.prNumber);
    const me = String(target.prNumber);
    const holder = await redis.get(k.turn);
    // Holding the turn already does not renew it; only a successful update does.
    if (holder === me)
        return { claimed: true };
    if (holder) {
        if (await isPullRequestOpen(octokit, target.owner, target.repo, Number(holder)))
            return { claimed: false, waitingFor: `PR #${holder}` };
        // The holder was merged or closed outside ProPR; its turn is over.
        if (await redis.get(k.turn) === holder)
            await redis.del(k.turn);
        await redis.zrem(k.eligible, holder);
        await redis.del(k.seen(holder));
    }
    const oldest = await oldestEligible(redis, target.owner, target.repo);
    if (oldest !== null && oldest !== target.prNumber)
        return { claimed: false, waitingFor: `PR #${oldest} (older)` };
    const acquired = await redis.set(k.turn, me, 'EX', UPDATE_TURN_TTL_SECONDS, 'NX');
    if (!acquired)
        return { claimed: false, waitingFor: `PR #${await redis.get(k.turn) ?? '?'}` };
    // The holder is no longer waiting for a turn.
    await redis.zrem(k.eligible, me);
    return { claimed: true };
}
async function handleUpdateFailure(error, target, seen, deps) {
    const { baseSha, now } = seen;
    const log = target.log ?? logger;
    const redis = defaultRedis(deps);
    const err = error;
    const message = err.response?.data?.message || err.message || 'unknown error';
    await leaveTurn(redis, target);
    if (err.status === 422 && /expected head sha|head ref/i.test(message)) {
        // The head moved; its own CI and the sweep re-evaluate the new head.
        log.info({ owner: target.owner, repo: target.repo, prNumber: target.prNumber, error: message }, 'PR head moved before the branch update; skipping');
        await deferForRetry(redis, target, now);
        return 'waiting';
    }
    if (err.status === 422 && /conflict/i.test(message)) {
        let resolution = { queued: false };
        try {
            resolution = await (deps.queueConflictResolution ?? defaultQueueConflictResolution)(target);
        }
        catch (queueError) {
            log.warn({ owner: target.owner, repo: target.repo, prNumber: target.prNumber, error: queueError.message }, 'Failed to queue conflict resolution for a behind PR');
        }
        const detail = resolution.queued
            ? 'automatic merge-conflict resolution was queued'
            : `automatic merge-conflict resolution did not start${resolution.reason ? ` (${resolution.reason})` : ''}`;
        await recordDecision(target, 'waiting_branch_update_conflict', { action: 'waiting', detail, baseSha, comment: !resolution.queued }, deps);
        return 'waiting';
    }
    await recordDecision(target, 'waiting_branch_update_failed', { action: 'waiting', detail: message, baseSha }, deps);
    await deferForRetry(redis, target, now);
    return 'waiting';
}
/**
 * Called when an auto-merge candidate passed every other gate and the policy
 * requires an up-to-date branch. Only `up_to_date` allows merging this head.
 * The comparison is only as fresh as the base it saw: callers that go on to
 * merge must hold the repository's merge ownership, as {@link mergeWhenUpToDate} does.
 */
export async function ensureUpToDateBeforeMerge(target, settings, deps = {}) {
    const { owner, repo, prNumber, headSha } = target;
    const redis = defaultRedis(deps);
    const octokit = await defaultOctokit(deps);
    const now = (deps.now ?? Date.now)();
    const k = keys(owner, repo, prNumber);
    let comparison;
    try {
        comparison = await compareWithBase(octokit, target);
    }
    catch (error) {
        await recordDecision(target, 'waiting_base_comparison_unavailable', { action: 'waiting', detail: error.message }, deps);
        await deferForRetry(redis, target, now);
        return 'waiting';
    }
    const { baseSha } = comparison;
    if (comparison.behindBy === 0) {
        await leaveTurn(redis, target);
        await redis.del(k.marker);
        return 'up_to_date';
    }
    const marker = await readMarker(redis, k.marker);
    if (marker && marker.fromHead === headSha && now - marker.requestedAt < BRANCH_UPDATE_PENDING_MS) {
        await recordDecision(target, 'waiting_branch_update_pending', { action: 'waiting', baseSha: marker.baseSha }, deps);
        await deferForRetry(redis, target, now);
        return 'waiting';
    }
    // A rate-limited PR is not eligible, so it cannot hold up younger PRs.
    if ((await recentUpdates(redis, k.updates, now)).length >= settings.maxBranchUpdatesPerHour) {
        await leaveTurn(redis, target);
        await recordDecision(target, 'waiting_branch_update_rate_limited', {
            action: 'waiting', baseSha, detail: `at most ${settings.maxBranchUpdatesPerHour} branch update(s) per hour`,
        }, deps);
        await deferForRetry(redis, target, now);
        return 'waiting';
    }
    await redis.zadd(k.eligible, prNumber, String(prNumber));
    await redis.set(k.seen(prNumber), String(now), 'EX', ELIGIBLE_TTL_SECONDS);
    const turn = await claimTurn(redis, octokit, target);
    if (!turn.claimed) {
        await recordDecision(target, 'waiting_branch_update_serialized', { action: 'waiting', baseSha, detail: `waiting for ${turn.waitingFor}` }, deps);
        // The holder's progress produces no event for this PR: the sweep retries it.
        await deferForRetry(redis, target, now);
        return 'waiting';
    }
    try {
        // Owner rule (27 Kasım 2026): the update commit carries the configured author, not the App bot.
        await updateBranchAsAuthor({
            owner, repo, prNumber, headSha, octokit, author: AI_COMMIT_AUTHOR,
            remoteUrl: async () => `https://x-access-token:${await getGitHubInstallationToken()}@github.com/${owner}/${repo}.git`,
        });
    }
    catch (error) {
        await countUpdate(redis, k.updates, now);
        return handleUpdateFailure(error, target, { baseSha, now }, deps);
    }
    await countUpdate(redis, k.updates, now);
    // Progress: the turn now lasts an hour from this update. A turn that already
    // expired (and may have been taken over) is not renewed.
    if (await redis.get(k.turn) === String(prNumber))
        await redis.expire(k.turn, UPDATE_TURN_TTL_SECONDS);
    await redis.set(k.marker, JSON.stringify({ fromHead: headSha, baseSha, requestedAt: now }), 'EX', MARKER_TTL_SECONDS);
    await recordDecision(target, 'updated_branch', {
        action: 'branch_updated', baseSha, detail: `head was ${comparison.behindBy} commit(s) behind ${target.baseRef}`,
    }, deps);
    // A repository without CI produces no check event for the updated head.
    await deferForRetry(redis, target, now);
    return 'updated';
}
/**
 * Compare the head with the latest base and, when it is current, run `merge`,
 * all while holding the repository's merge ownership: another ProPR candidate
 * in this repository can neither compare nor merge until this merge attempt
 * finished, so it compares against the base this merge produced. The ownership
 * is renewed (token-checked) while the attempt runs; `merge` receives a check
 * it must pass right before merging. When the ownership was lost (it expired
 * and may have been taken over, so the comparison may be stale) nothing merges:
 * the candidate is deferred and a later evaluation reacquires the ownership and
 * compares again. A candidate that finds the ownership taken is deferred too.
 * Returns `up_to_date` when `merge` ran without its ownership check refusing.
 * The retry entry of a merged PR is settled by the sweep, which finds it closed.
 */
export async function mergeWhenUpToDate(target, settings, merge, deps = {}) {
    const log = target.log ?? logger;
    const redis = defaultRedis(deps);
    const now = deps.now ?? Date.now;
    const k = keys(target.owner, target.repo, target.prNumber);
    const token = `${target.prNumber}:${randomUUID()}`;
    if (!await redis.set(k.merging, token, 'EX', MERGE_OWNERSHIP_TTL_SECONDS, 'NX')) {
        const holder = (await redis.get(k.merging))?.split(':')[0];
        log.debug({ owner: target.owner, repo: target.repo, prNumber: target.prNumber, holder }, 'Another auto-merge in this repository is comparing or merging; waiting');
        await recordDecision(target, 'waiting_branch_update_serialized', {
            action: 'waiting', detail: `waiting for the auto-merge of ${holder ? `PR #${holder}` : 'another PR'} to finish`,
        }, deps);
        // The holder's merge produces no event for this PR: the sweep retries it.
        await deferForRetry(redis, target, now());
        return 'waiting';
    }
    let lost = false;
    const stillOwned = async () => {
        if (lost)
            return false;
        try {
            lost = Number(await redis.eval(RENEW_IF_OWNER_SCRIPT, 1, k.merging, token, MERGE_OWNERSHIP_TTL_SECONDS)) !== 1;
        }
        catch (error) {
            // Unknown ownership is treated as lost: the merge must not rely on a stale comparison.
            log.warn({ owner: target.owner, repo: target.repo, prNumber: target.prNumber, error: error.message }, 'Failed to confirm auto-merge ownership');
            lost = true;
        }
        return !lost;
    };
    // Renew while the comparison and the merge are in flight; a failed renewal only marks the ownership lost.
    const renewal = setInterval(() => { void stillOwned(); }, deps.ownershipRenewIntervalMs ?? MERGE_OWNERSHIP_TTL_SECONDS * 1000 / 3);
    renewal.unref?.();
    try {
        let outcome = await ensureUpToDateBeforeMerge(target, settings, deps);
        if (outcome === 'up_to_date') {
            // The comparison is valid only while nobody else could have merged since.
            let refused = !await stillOwned();
            if (!refused) {
                // The callback's own last check decides; a renewal failing after it confirmed does not undo a sent merge.
                await merge(async () => {
                    const owned = await stillOwned();
                    refused = !owned;
                    return owned;
                });
            }
            if (refused) {
                outcome = 'waiting';
                log.warn({ owner: target.owner, repo: target.repo, prNumber: target.prNumber }, 'Auto-merge ownership was lost before the merge; not merging, the PR is compared again later');
                await recordDecision(target, 'waiting_branch_update_serialized', {
                    action: 'waiting', detail: 'the merge ownership expired before the merge; comparing again with the latest base',
                }, deps);
                await deferForRetry(redis, target, now());
            }
        }
        return outcome;
    }
    finally {
        clearInterval(renewal);
        try {
            // Only our own ownership is released; an expired one may have been taken over.
            await redis.eval(RELEASE_IF_OWNER_SCRIPT, 1, k.merging, token);
        }
        catch (error) {
            log.warn({ owner: target.owner, repo: target.repo, prNumber: target.prNumber, error: error.message }, 'Failed to release auto-merge ownership; it expires on its own');
        }
    }
}
/**
 * Called when CI does not allow merging yet. For a PR whose branch ProPR
 * updated, records that it waits for CI on the updated head. The turn is kept but
 * not renewed, so it still expires an hour after the update if CI never settles;
 * failed blocking checks end the turn so the next PR can be updated.
 */
export async function noteCiWaitAfterBranchUpdate(target, deps = {}) {
    const log = target.log ?? logger;
    try {
        const redis = defaultRedis(deps);
        const k = keys(target.owner, target.repo, target.prNumber);
        const marker = await readMarker(redis, k.marker);
        // No update, or the update has not produced a new head yet.
        if (!marker || marker.fromHead === target.headSha)
            return;
        if (await (deps.checksFailed ?? defaultChecksFailed)(target.owner, target.repo, target.headSha)) {
            await leaveTurn(redis, { ...target, baseRef: '' });
            await redis.del(k.marker);
            await recordDecision(target, 'waiting_for_ci_updated_head', {
                action: 'waiting', baseSha: marker.baseSha, detail: 'blocking checks failed on the updated head',
            }, deps);
            return;
        }
        await recordDecision(target, 'waiting_for_ci_updated_head', { action: 'waiting', baseSha: marker.baseSha }, deps);
    }
    catch (error) {
        log.warn({ owner: target.owner, repo: target.repo, prNumber: target.prNumber, error: error.message }, 'Failed to note CI wait after a branch update');
    }
}
