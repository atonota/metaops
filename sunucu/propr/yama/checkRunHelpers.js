/* eslint-disable max-lines */
import { Redis } from 'ioredis';
import { getAuthenticatedOctokit } from '../auth/githubAuth.js';
import logger from '../utils/logger.js';
import { db } from '../db/connection.js';
import { getIssueQueue } from '../queue/taskQueue.js';
import { getNonBlockingChecksForRepository } from '../daemon/configLoader.js';
import { isNonBlockingCheck } from './nonBlockingChecks.js';
import { fastForwardMerge } from './kimlikliBirlestirme.js';
/**
 * Attempts to merge a PR using the REST API.
 * This is used as a fallback when GitHub's native auto-merge isn't available
 * (e.g., when branch protection rules aren't configured).
 */
export async function mergePR(options) {
    // Owner rule (27 Kasım 2026): no merge commit by the App bot. The base moves to the
    // PR head, which already contains it, so main receives only the PR's own commits.
    // There is no fallback to GitHub's merge API.
    const { owner, repoName, prNumber, mergeMethod = 'squash', sha } = options;
    const octokit = await getAuthenticatedOctokit();
    logger.info({ owner, repoName, prNumber, mergeMethod }, 'Attempting to merge PR by fast-forward...');
    const result = await fastForwardMerge({ owner, repo: repoName, prNumber, sha, octokit });
    if (result.success) {
        logger.info({ owner, repoName, prNumber, sha: result.sha, merged: true }, 'PR merged successfully');
    }
    else {
        logger.warn({ owner, repoName, prNumber, error: result.error }, 'Failed to merge PR');
    }
    return result;
}
/**
 * Deletes the branch associated with a PR after merge.
 */
export async function deleteBranch(owner, repoName, prNumber, log) {
    try {
        const octokit = await getAuthenticatedOctokit();
        // Get the PR to find the branch name
        const prResponse = await octokit.request('GET /repos/{owner}/{repo}/pulls/{pull_number}', {
            owner,
            repo: repoName,
            pull_number: prNumber
        });
        const branchName = prResponse.data.head.ref;
        // Comparing owners alone would delete a same-named base branch for an
        // org/project-fork -> org/project pull request, so compare both repositories.
        const headRepository = prResponse.data.head.repo?.full_name;
        const baseRepository = `${owner}/${repoName}`;
        // Only delete if the branch is in the same repo (not a fork)
        if (headRepository?.toLowerCase() !== baseRepository.toLowerCase()) {
            log.debug({ owner, repoName, prNumber, headRepository }, 'Branch is from a fork, not deleting');
            return;
        }
        await octokit.request('DELETE /repos/{owner}/{repo}/git/refs/{ref}', {
            owner,
            repo: repoName,
            ref: `heads/${branchName}`
        });
        log.info({ owner, repoName, prNumber, branchName }, 'Deleted PR branch after merge');
    }
    catch (error) {
        // Non-fatal - branch might already be deleted or protected
        log.warn({
            owner,
            repoName,
            prNumber,
            error: error.message
        }, 'Failed to delete PR branch');
    }
}
/**
 * Gets the first commit message of a PR branch.
 */
export async function getFirstCommitMessage(owner, repoName, prNumber) {
    try {
        const octokit = await getAuthenticatedOctokit();
        const commitsResponse = await octokit.request('GET /repos/{owner}/{repo}/pulls/{pull_number}/commits', {
            owner,
            repo: repoName,
            pull_number: prNumber,
            per_page: 100
        });
        const commits = commitsResponse.data;
        if (commits.length === 0) {
            return null;
        }
        const firstCommit = commits[0];
        const fullMessage = firstCommit.commit.message;
        const lines = fullMessage.split('\n');
        const title = lines[0];
        const message = lines.slice(1).join('\n').trim();
        return { title, message };
    }
    catch (error) {
        logger.warn({
            owner,
            repoName,
            prNumber,
            error: error.message
        }, 'Failed to get first commit message');
        return null;
    }
}
/**
 * Gets the current HEAD SHA of a PR to verify checks are for the latest commit.
 */
export async function getCurrentPRHead(owner, repoName, prNumber) {
    try {
        const octokit = await getAuthenticatedOctokit();
        const prResponse = await octokit.request('GET /repos/{owner}/{repo}/pulls/{pull_number}', {
            owner,
            repo: repoName,
            pull_number: prNumber
        });
        return prResponse.data.head.sha;
    }
    catch (error) {
        logger.warn({
            owner,
            repoName,
            prNumber,
            error: error.message
        }, 'Failed to get current PR head');
        return null;
    }
}
function isIntegrationAccessError(error) {
    const err = error;
    return err.status === 403 || err.message.includes('Resource not accessible by integration');
}
// eslint-disable-next-line @typescript-eslint/no-explicit-any
async function getCommitStatusInfo(octokit, owner, repoName, ref) {
    const statusResponse = await octokit.request('GET /repos/{owner}/{repo}/commits/{ref}/status', {
        owner,
        repo: repoName,
        ref,
        per_page: 100,
    });
    const statuses = Array.isArray(statusResponse.data.statuses) ? statusResponse.data.statuses : [];
    return {
        state: statusResponse.data.state,
        totalCount: (statusResponse.data.total_count ?? statusResponse.data.statuses?.length ?? 0),
        statuses,
    };
}
async function fetchCheckSignals(owner, repoName, ref, client) {
    const octokit = client ?? await getAuthenticatedOctokit();
    const [checkRunsResult, commitStatusResult] = await Promise.allSettled([
        octokit.request('GET /repos/{owner}/{repo}/commits/{ref}/check-runs', {
            owner,
            repo: repoName,
            ref
        }),
        getCommitStatusInfo(octokit, owner, repoName, ref)
    ]);
    if (checkRunsResult.status === 'rejected' && commitStatusResult.status === 'rejected') {
        throw checkRunsResult.reason;
    }
    const checkRuns = checkRunsResult.status === 'fulfilled'
        ? (checkRunsResult.value.data.check_runs ?? [])
        : [];
    const commitStatus = commitStatusResult.status === 'fulfilled'
        ? commitStatusResult.value
        : { state: 'pending', totalCount: 0, statuses: [] };
    if (checkRunsResult.status === 'rejected') {
        logger.warn({ owner, repoName, ref, error: checkRunsResult.reason.message }, 'Failed to get check runs data');
    }
    if (commitStatusResult.status === 'rejected') {
        const error = commitStatusResult.reason;
        const logMethod = isIntegrationAccessError(error) ? 'info' : 'warn';
        logger[logMethod]({ owner, repoName, ref, error: error.message }, 'Legacy commit status unavailable, continuing with check-runs only');
    }
    return {
        checkRuns,
        commitStatus,
        complete: checkRunsResult.status === 'fulfilled' && commitStatusResult.status === 'fulfilled',
    };
}
const FAILED_STATUS_STATES = new Set(['failure', 'error']);
function summarizeCommitStatus(commitStatus, nonBlockingPatterns) {
    if (commitStatus.totalCount === 0)
        return { pending: [], failed: [], nonBlocking: 0 };
    const contexts = commitStatus.statuses;
    const blocking = contexts.filter(status => !isNonBlockingCheck(status.context, nonBlockingPatterns));
    const nonBlocking = contexts.length - blocking.length;
    // Only trust per-context states when the response listed every context;
    // otherwise the combined state is the only complete signal.
    if (nonBlocking > 0 && contexts.length >= commitStatus.totalCount) {
        return {
            pending: blocking.filter(status => status.state === 'pending').map(status => status.context || 'commit status'),
            failed: blocking.filter(status => FAILED_STATUS_STATES.has(status.state ?? '')).map(status => status.context || 'commit status'),
            nonBlocking,
        };
    }
    const named = (states) => {
        const names = contexts.filter(status => states(status.state ?? '')).map(status => status.context || 'commit status');
        return names.length > 0 ? names : ['commit status'];
    };
    if (commitStatus.state === 'pending')
        return { pending: named(state => state === 'pending'), failed: [], nonBlocking: 0 };
    if (FAILED_STATUS_STATES.has(commitStatus.state))
        return { pending: [], failed: named(state => FAILED_STATUS_STATES.has(state)), nonBlocking: 0 };
    return { pending: [], failed: [], nonBlocking: 0 };
}
/**
 * Reduce check runs and legacy commit statuses to one readiness summary.
 * Check runs and status contexts whose names match a non-blocking pattern
 * neither fail nor hold the result, whether they failed or are still pending.
 */
export function summarizeCheckSignals(checkRuns, commitStatus, nonBlockingPatterns = []) {
    const blockingRuns = checkRuns.filter(run => !isNonBlockingCheck(run.name, nonBlockingPatterns));
    const runPending = blockingRuns.filter(run => run.status !== 'completed').map(run => run.name || 'check run');
    const runFailed = blockingRuns.filter(run => run.status === 'completed' && run.conclusion !== 'success' && run.conclusion !== 'skipped').map(run => run.name || 'check run');
    const status = summarizeCommitStatus(commitStatus, nonBlockingPatterns);
    const blockingPending = [...runPending, ...status.pending];
    const blockingFailed = [...runFailed, ...status.failed];
    const anyPending = blockingPending.length > 0;
    const anyFailed = blockingFailed.length > 0;
    return {
        count: checkRuns.length + commitStatus.totalCount,
        allPassing: !anyPending && !anyFailed,
        anyPending,
        anyFailed,
        blockingFailed,
        blockingPending,
        nonBlockingCount: checkRuns.length - blockingRuns.length + status.nonBlocking,
    };
}
/**
 * Gets detailed status of check runs for a commit.
 * Always queries both the check-runs API and the legacy commit status API
 * so repos that publish both signal types are handled correctly.
 *
 * Pass the repository's nonBlockingChecks patterns to exclude matching check
 * runs and status contexts from the result; see getCheckRunsStatusForRepo.
 */
export async function getCheckRunsStatus(owner, repoName, ref, nonBlockingPatterns = []) {
    try {
        const { checkRuns, commitStatus } = await fetchCheckSignals(owner, repoName, ref);
        const summary = summarizeCheckSignals(checkRuns, commitStatus, nonBlockingPatterns);
        logger.debug({
            owner, repoName, ref, ...summary, commitStatus: commitStatus.state, statusContexts: commitStatus.totalCount,
        }, 'Check runs status');
        return summary;
    }
    catch (error) {
        logger.warn({ owner, repoName, ref, error: error.message }, 'Failed to get check runs status');
        return { count: 0, allPassing: false, anyPending: false, anyFailed: false };
    }
}
/**
 * "Is this PR ready" view of getCheckRunsStatus: resolves the repository's
 * nonBlockingChecks patterns so those checks never gate readiness.
 */
export async function getCheckRunsStatusForRepo(owner, repoName, ref, loadNonBlockingChecks = getNonBlockingChecksForRepository) {
    let patterns = [];
    try {
        patterns = await loadNonBlockingChecks(owner, repoName);
    }
    catch (error) {
        logger.warn({ owner, repoName, error: error.message }, 'Failed to load nonBlockingChecks; treating every check as blocking');
    }
    return getCheckRunsStatus(owner, repoName, ref, patterns);
}
/**
 * Checks if all check runs have passed for a PR.
 * Always queries both the check-runs API and the legacy commit status API
 * so repos that publish both signal types are handled correctly.
 */
export async function areAllChecksPassing(owner, repoName, ref, loadNonBlockingChecks = getNonBlockingChecksForRepository) {
    try {
        const { checkRuns, commitStatus } = await fetchCheckSignals(owner, repoName, ref);
        // Checks the repository marked non-blocking never hold automation back,
        // but they still count as CI signal below.
        const nonBlockingChecks = await loadNonBlockingChecks(owner, repoName);
        const summary = summarizeCheckSignals(checkRuns, commitStatus, nonBlockingChecks);
        // Do not treat a commit with no CI signal at all as safe to merge.
        const hasCheckSignal = checkRuns.length > 0 || commitStatus.totalCount > 0;
        const allPass = hasCheckSignal && summary.allPassing;
        logger.debug({
            owner,
            repoName,
            ref,
            totalCheckRuns: checkRuns.length,
            nonBlockingChecks: summary.nonBlockingCount,
            commitStatus: commitStatus.state,
            statusContexts: commitStatus.totalCount,
            hasCheckSignal,
            blockingFailed: summary.blockingFailed,
            blockingPending: summary.blockingPending,
            allPass
        }, 'Checked PR status');
        return allPass;
    }
    catch (error) {
        logger.warn({
            owner,
            repoName,
            ref,
            error: error.message
        }, 'Failed to check PR status');
        return false;
    }
}
/** How long a PR head may go without any CI signal before ProPR treats the repository as having no CI for it. */
export const NO_CI_GRACE_MS = 2 * 60_000;
const HEAD_OBSERVATION_KEY_PREFIX = 'auto-merge:head-observed';
const HEAD_OBSERVATION_TTL_SECONDS = 30 * 24 * 60 * 60;
function headObservationKey(owner, repoName, prNumber) {
    return `${HEAD_OBSERVATION_KEY_PREFIX}:${owner}:${repoName}:${prNumber}`;
}
/**
 * When ProPR first saw `headSha` as the head of the PR without CI signal. The
 * first call for a head records `now`; a different head starts a new
 * observation. Concurrent writers can only move the observation later.
 */
export async function observePRHead(store, head, now) {
    const { owner, repoName, prNumber, headSha } = head;
    const observedAt = await readPRHeadObservation(store, head);
    if (observedAt !== null)
        return observedAt;
    await store.set(headObservationKey(owner, repoName, prNumber), JSON.stringify({ sha: headSha, observedAt: now }), 'EX', HEAD_OBSERVATION_TTL_SECONDS);
    return now;
}
/** Forgets the PR's head observation: its head has CI now, so a later return to a head without CI waits a fresh grace period. */
export async function clearPRHeadObservation(store, head) {
    await store.del(headObservationKey(head.owner, head.repoName, head.prNumber));
}
function hasCheckSignal(signals) {
    return signals.checkRuns.length > 0 || signals.commitStatus.totalCount > 0;
}
/**
 * Pure classification behind {@link getCiMergeReadiness}: the same verdict for
 * the same signals, with no reads or writes. `nonBlockingPatterns` applies when
 * the head has CI signal; `observedAt` (when ProPR first saw this head without
 * signal, or null when it never did) applies when it has none. A head never
 * observed before is classified as observed `now`, as the merge path's first
 * observation would record it.
 */
export function classifyCiMergeReadiness(signals, input) {
    // An unreadable endpoint may hide pending or failing CI, so neither the
    // passing signals of the other endpoint nor their absence prove anything.
    if (!signals.complete)
        return { ready: false, reason: 'unavailable', summary: null };
    if (hasCheckSignal(signals)) {
        const summary = summarizeCheckSignals(signals.checkRuns, signals.commitStatus, input.nonBlockingPatterns ?? []);
        return summary.allPassing
            ? { ready: true, reason: 'checks_passing', summary }
            : { ready: false, reason: 'checks_not_passing', summary };
    }
    const observedAt = input.observedAt ?? input.now;
    return input.now - observedAt >= NO_CI_GRACE_MS
        ? { ready: true, reason: 'no_ci', summary: null }
        : { ready: false, reason: 'waiting_for_ci', summary: null };
}
/**
 * When ProPR first saw `headSha` as the PR's head without CI signal, or null
 * when the recorded observation is for another head (or there is none). Reads
 * only; {@link observePRHead} is the writer.
 */
export async function readPRHeadObservation(store, head) {
    const raw = await store.get(headObservationKey(head.owner, head.repoName, head.prNumber));
    if (!raw)
        return null;
    const observation = JSON.parse(raw);
    return observation.sha === head.headSha && typeof observation.observedAt === 'number' && Number.isFinite(observation.observedAt)
        ? observation.observedAt
        : null;
}
/**
 * Whether CI allows merging `ref`, the current head of the PR: every blocking
 * check passed, or no CI ran for it at all. No CI counts only when both CI
 * endpoints answered, and only once ProPR has seen the head without signal for
 * {@link NO_CI_GRACE_MS}, so checks that have not registered yet after a push
 * are not mistaken for missing CI. The commit date says nothing about when it
 * was pushed, so the grace runs from ProPR's own first observation, which this
 * function records (and clears once the head has CI). See
 * {@link readCiMergeReadiness} for the same verdict without those writes.
 */
export async function getCiMergeReadiness(owner, repoName, ref, options) {
    const { prNumber, now = Date.now(), loadNonBlockingChecks = getNonBlockingChecksForRepository } = options;
    try {
        const signals = await fetchCheckSignals(owner, repoName, ref);
        if (!signals.complete)
            return { ready: false, reason: 'unavailable' };
        if (hasCheckSignal(signals)) {
            // The PR's head now has CI, so any earlier no-CI observation is over:
            // a later return to that earlier head must wait out a fresh grace period.
            await clearPRHeadObservation(options.observations ?? getUltrafixStateRedis(), { owner, repoName, prNumber });
            const { ready, reason } = classifyCiMergeReadiness(signals, { now, nonBlockingPatterns: await loadNonBlockingChecks(owner, repoName) });
            return { ready, reason };
        }
        const observedAt = await observePRHead(options.observations ?? getUltrafixStateRedis(), { owner, repoName, prNumber, headSha: ref }, now);
        const { ready, reason } = classifyCiMergeReadiness(signals, { now, observedAt });
        return { ready, reason };
    }
    catch (error) {
        logger.warn({ owner, repoName, ref, error: error.message }, 'Failed to check CI merge readiness');
        return { ready: false, reason: 'unavailable' };
    }
}
/**
 * The verdict {@link getCiMergeReadiness} would reach for `ref`, read without
 * side effects: the head observation is read but never recorded or cleared, so
 * a head never observed without CI reads as `waiting_for_ci`.
 */
export async function readCiMergeReadiness(owner, repoName, ref, options) {
    const { prNumber, now = Date.now(), loadNonBlockingChecks = getNonBlockingChecksForRepository } = options;
    try {
        const signals = await fetchCheckSignals(owner, repoName, ref, options.octokit);
        if (!signals.complete)
            return classifyCiMergeReadiness(signals, { now });
        if (hasCheckSignal(signals)) {
            return classifyCiMergeReadiness(signals, { now, nonBlockingPatterns: await loadNonBlockingChecks(owner, repoName) });
        }
        const observedAt = await readPRHeadObservation(options.observations ?? getUltrafixStateRedis(), { owner, repoName, prNumber, headSha: ref });
        return classifyCiMergeReadiness(signals, { now, observedAt });
    }
    catch (error) {
        logger.warn({ owner, repoName, ref, error: error.message }, 'Failed to read CI merge readiness');
        return { ready: false, reason: 'unavailable', summary: null };
    }
}
const ULTRAFIX_STATE_KEY_PREFIX = 'ultrafix:state';
const ULTRAFIX_DEFERRED_KEY_PREFIX = 'ultrafix:deferred';
const ULTRAFIX_AUTOMATIC_WORK_EPOCH_KEY_PREFIX = 'ultrafix:automatic-work-epoch';
let ultrafixStateRedis = null;
export function buildRedisRuntimeConfig() {
    const options = {
        maxRetriesPerRequest: null,
        enableReadyCheck: false
    };
    if (process.env.REDIS_URL) {
        const parsedUrl = new URL(process.env.REDIS_URL);
        options.host = parsedUrl.hostname;
        options.port = parsedUrl.port ? parseInt(parsedUrl.port, 10) : (parsedUrl.protocol === 'rediss:' ? 6380 : 6379);
        if (parsedUrl.username) {
            options.username = decodeURIComponent(parsedUrl.username);
        }
        if (parsedUrl.password) {
            options.password = decodeURIComponent(parsedUrl.password);
        }
        if (parsedUrl.protocol === 'rediss:') {
            options.tls = {
                rejectUnauthorized: process.env.REDIS_TLS_REJECT_UNAUTHORIZED !== 'false'
            };
        }
        if (parsedUrl.pathname && parsedUrl.pathname !== '/') {
            const db = parseInt(parsedUrl.pathname.slice(1), 10);
            if (!Number.isNaN(db)) {
                options.db = db;
            }
        }
        return {
            url: process.env.REDIS_URL,
            options
        };
    }
    const redisOptions = {
        ...options,
        host: process.env.REDIS_HOST || 'redis',
        port: parseInt(process.env.REDIS_PORT || '6379', 10),
    };
    if (process.env.REDIS_USERNAME) {
        redisOptions.username = process.env.REDIS_USERNAME;
    }
    if (process.env.REDIS_PASSWORD) {
        redisOptions.password = process.env.REDIS_PASSWORD;
    }
    if (process.env.REDIS_TLS === 'true' || process.env.REDIS_TLS === '1') {
        redisOptions.tls = {
            rejectUnauthorized: process.env.REDIS_TLS_REJECT_UNAUTHORIZED !== 'false'
        };
    }
    return { options: redisOptions };
}
export function getUltrafixStateRedis() {
    if (!ultrafixStateRedis) {
        const { url, options } = buildRedisRuntimeConfig();
        ultrafixStateRedis = url ? new Redis(url, options) : new Redis(options);
    }
    return ultrafixStateRedis;
}
export async function closeUltrafixStateRedis() {
    const client = ultrafixStateRedis;
    ultrafixStateRedis = null;
    if (!client)
        return;
    try {
        await client.quit();
    }
    catch {
        client.disconnect(false);
    }
}
export function resetUltrafixStateRedisForTests() {
    ultrafixStateRedis?.disconnect(false);
    ultrafixStateRedis = null;
}
function getUltrafixStateKey(owner, repoName, prNumber) {
    return `${ULTRAFIX_STATE_KEY_PREFIX}:${owner}:${repoName}:${prNumber}`;
}
function getUltrafixDeferredKey(owner, repoName, prNumber) {
    return `${ULTRAFIX_DEFERRED_KEY_PREFIX}:${owner}:${repoName}:${prNumber}`;
}
function getUltrafixAutomaticWorkEpochKey(owner, repoName, prNumber) {
    return `${ULTRAFIX_AUTOMATIC_WORK_EPOCH_KEY_PREFIX}:${owner}:${repoName}:${prNumber}`;
}
export async function hasActiveUltrafixLoop(owner, repoName, prNumber) {
    const state = await getUltrafixLoopState(owner, repoName, prNumber);
    return state?.unavailable === true ? true : state?.active === true;
}
export async function clearUltrafixLoopState(owner, repoName, prNumber) {
    try {
        await getUltrafixStateRedis().del(getUltrafixStateKey(owner, repoName, prNumber), getUltrafixDeferredKey(owner, repoName, prNumber));
    }
    catch (error) {
        logger.warn({
            owner,
            repoName,
            prNumber,
            error: error.message,
        }, 'Failed to clear ultrafix loop state');
    }
}
export async function getUltrafixLoopState(owner, repoName, prNumber) {
    try {
        const [rawState, rawCurrentWorkEpoch] = await getUltrafixStateRedis().mget(getUltrafixStateKey(owner, repoName, prNumber), getUltrafixAutomaticWorkEpochKey(owner, repoName, prNumber));
        if (!rawState)
            return null;
        const parsedState = JSON.parse(rawState);
        const stateWorkEpoch = typeof parsedState.workEpoch === 'number' ? parsedState.workEpoch : 0;
        const currentWorkEpoch = Number(rawCurrentWorkEpoch ?? '0');
        const isCurrentWorkEpoch = stateWorkEpoch === currentWorkEpoch;
        return {
            active: parsedState.active === true && isCurrentWorkEpoch,
            completionStatus: isCurrentWorkEpoch && (parsedState.completionStatus === 'succeeded' || parsedState.completionStatus === 'failed')
                ? parsedState.completionStatus
                : null
        };
    }
    catch (error) {
        logger.warn({
            owner,
            repoName,
            prNumber,
            error: error.message
        }, 'Failed to load ultrafix loop state');
        return {
            active: false,
            completionStatus: null,
            unavailable: true
        };
    }
}
/**
 * Checks if a PR has the auto-merge label, if it's a draft, and gets the base/head branches.
 */
export async function getPRAutoMergeInfo(owner, repoName, prNumber) {
    try {
        const octokit = await getAuthenticatedOctokit();
        const prResponse = await octokit.request('GET /repos/{owner}/{repo}/pulls/{pull_number}', {
            owner,
            repo: repoName,
            pull_number: prNumber
        });
        const labels = prResponse.data.labels;
        const hasLabel = labels.some(label => label.name === 'auto-merge');
        const hasUltrafixLabel = labels.some(label => label.name === 'ultrafix');
        const ultrafixState = await getUltrafixLoopState(owner, repoName, prNumber);
        const isDraft = prResponse.data.draft ?? false;
        const baseBranch = prResponse.data.base.ref;
        const headBranch = prResponse.data.head.ref;
        const mergeable = typeof prResponse.data.mergeable === 'boolean' ? prResponse.data.mergeable : null;
        const mergeableState = typeof prResponse.data.mergeable_state === 'string'
            ? prResponse.data.mergeable_state
            : 'unknown';
        return {
            state: prResponse.data.state,
            hasLabel,
            hasUltrafixLabel,
            hasActiveUltrafixLoop: ultrafixState?.active ?? false,
            ultrafixCompletionStatus: ultrafixState?.completionStatus ?? null,
            ultrafixStateUnavailable: ultrafixState?.unavailable === true,
            isDraft,
            baseBranch,
            headBranch,
            mergeable,
            mergeableState,
            autoMergeArmed: Boolean(prResponse.data.auto_merge),
            title: prResponse.data.title,
            headLabel: prResponse.data.head.label,
        };
    }
    catch (error) {
        logger.warn({
            owner,
            repoName,
            prNumber,
            error: error.message
        }, 'Failed to check PR info');
        return {
            hasLabel: false,
            hasUltrafixLabel: false,
            hasActiveUltrafixLoop: false,
            ultrafixCompletionStatus: null,
            ultrafixStateUnavailable: false,
            isDraft: false,
            baseBranch: '',
            headBranch: '',
            mergeable: null,
            mergeableState: 'unknown',
            unavailable: true,
        };
    }
}
/**
 * Checks if the linked issue (if any) has the auto-merge label.
 */
export async function linkedIssueHasAutoMergeLabel(owner, repoName, prNumber) {
    return await readLinkedIssueAutoMergeLabel(owner, repoName, prNumber) === true;
}
/**
 * Like {@link linkedIssueHasAutoMergeLabel}, but `null` when the PR or a linked
 * issue could not be read, so a caller can tell "no label" from "unknown".
 */
export async function readLinkedIssueAutoMergeLabel(owner, repoName, prNumber, client) {
    try {
        const octokit = client ?? await getAuthenticatedOctokit();
        const prResponse = await octokit.request('GET /repos/{owner}/{repo}/pulls/{pull_number}', {
            owner,
            repo: repoName,
            pull_number: prNumber
        });
        const prBody = prResponse.data.body || '';
        const issueRefs = prBody.match(/(?:fixes|closes|resolves|fix|close|resolve)\s*#(\d+)/gi);
        if (!issueRefs)
            return false;
        for (const ref of issueRefs) {
            const match = ref.match(/#(\d+)/);
            if (!match)
                continue;
            const issueNumber = parseInt(match[1], 10);
            const issueResponse = await octokit.request('GET /repos/{owner}/{repo}/issues/{issue_number}', {
                owner,
                repo: repoName,
                issue_number: issueNumber
            });
            const labels = issueResponse.data.labels;
            const hasLabel = labels.some(label => (typeof label === 'string' ? label : label.name) === 'auto-merge');
            if (hasLabel) {
                logger.debug({
                    owner,
                    repoName,
                    prNumber,
                    issueNumber
                }, 'Found auto-merge label on linked issue');
                return true;
            }
        }
        return false;
    }
    catch (error) {
        logger.warn({
            owner,
            repoName,
            prNumber,
            error: error.message
        }, 'Failed to check linked issue labels');
        return null;
    }
}
/**
 * Terminal task states - tasks in these states are considered complete
 */
const TERMINAL_TASK_STATES = ['completed', 'failed', 'cancelled'];
/**
 * Loads all active (non-terminal) tasks and queued/delayed jobs for a given PR,
 * with their identifiers and current states. Used both to block auto-merge while
 * follow-up work is running and to cancel that work when the PR is merged.
 */
export async function getActiveTasksForPR(repository, prNumber) {
    try {
        return await readActiveTasksForPR(repository, prNumber);
    }
    catch (error) {
        logger.warn({
            repository,
            prNumber,
            error: error.message
        }, 'Failed to check for active tasks');
        // On error, assume no active tasks to avoid blocking legitimate merges
        return { activeTasks: [], queuedJobs: [] };
    }
}
/**
 * {@link getActiveTasksForPR} without its fail-open fallback: a queue or
 * database error is thrown, so a read-only caller can report the active-work
 * state as unknown instead of as idle.
 */
export async function readActiveTasksForPR(repository, prNumber) {
    const queue = await getIssueQueue();
    const queueStates = ['waiting', 'active', 'delayed'];
    const queuedJobs = [];
    for (const queueState of queueStates) {
        const jobs = await queue.getJobs([queueState]);
        for (const job of jobs) {
            const jobData = job.data;
            const jobRepository = typeof jobData.repository === 'string'
                ? jobData.repository
                : (typeof jobData.repoOwner === 'string' &&
                    typeof jobData.repoName === 'string' &&
                    `${jobData.repoOwner}/${jobData.repoName}`);
            const jobPrNumber = typeof jobData.prNumber === 'number'
                ? jobData.prNumber
                : (typeof jobData.pullRequestNumber === 'number' ? jobData.pullRequestNumber : null);
            if (jobRepository === repository && jobPrNumber === prNumber) {
                queuedJobs.push({ jobId: String(job.id), state: queueState });
            }
        }
    }
    // Find tasks associated with this PR that are not in a terminal state
    // A task is active if its latest state is not terminal
    const activeTasks = await db('tasks')
        .select('tasks.task_id', 'task_history.state')
        .leftJoin('task_history', function () {
        this.on('tasks.task_id', '=', 'task_history.task_id')
            .andOn('task_history.history_id', '=', db.raw(`(
                    SELECT MAX(history_id) FROM task_history th2
                    WHERE th2.task_id = tasks.task_id
                )`));
    })
        .where('tasks.repository', repository)
        .where('tasks.pr_number', prNumber)
        .whereNotIn('task_history.state', TERMINAL_TASK_STATES);
    const result = {
        activeTasks: activeTasks.map(t => ({ taskId: t.task_id, state: t.state })),
        queuedJobs,
    };
    if (result.activeTasks.length > 0 || result.queuedJobs.length > 0) {
        logger.info({
            repository,
            prNumber,
            activeTasks: result.activeTasks,
            queuedJobs: result.queuedJobs,
        }, 'Found active or queued work for PR');
    }
    return result;
}
/**
 * Checks if there are any active (non-terminal) tasks for a given PR.
 * This is used to prevent auto-merge while a followup task is still running.
 * Thin wrapper around getActiveTasksForPR().
 */
export async function hasActiveTasksForPR(repository, prNumber, ignoreWorkIds = []) {
    const ignored = new Set(ignoreWorkIds);
    const work = await getActiveTasksForPR(repository, prNumber);
    const activeTasks = work.activeTasks.filter(task => !ignored.has(task.taskId));
    const queuedJobs = work.queuedJobs.filter(job => !ignored.has(job.jobId));
    return {
        hasActive: activeTasks.length > 0 || queuedJobs.length > 0,
        activeTasks,
        queuedJobs,
    };
}
async function requestOpenPRsForCommit(owner, repoName, commitSha) {
    const octokit = await getAuthenticatedOctokit();
    const { data: pulls } = await octokit.request('GET /repos/{owner}/{repo}/commits/{commit_sha}/pulls', { owner, repo: repoName, commit_sha: commitSha, headers: { accept: 'application/vnd.github.groot-preview+json' } });
    const openPRs = pulls
        .filter((pr) => pr.state === 'open')
        .map((pr) => ({ number: pr.number }));
    if (openPRs.length > 0)
        return openPRs;
    return requestOpenPRsWithHead(octokit, owner, repoName, commitSha);
}
/**
 * Upper bound on the open pull requests scanned when matching a commit to a
 * fork pull request by head SHA (pages of 100, most recently updated first).
 */
export const OPEN_PRS_HEAD_LOOKUP_MAX_PAGES = 5;
/**
 * The head commit of a fork pull request lives in the fork, so GitHub lists no
 * pull request for it in this repository and delivers its check runs with an
 * empty `pull_requests` array. The open pull requests themselves still carry
 * that head SHA, so they are scanned for it. A commit with no open pull request
 * at all (a default-branch push) pays this listing once per cached lookup.
 */
async function requestOpenPRsWithHead(octokit, owner, repoName, commitSha) {
    const wanted = commitSha.toLowerCase();
    const matches = [];
    for (let page = 1; page <= OPEN_PRS_HEAD_LOOKUP_MAX_PAGES; page++) {
        const { data: pulls } = await octokit.request('GET /repos/{owner}/{repo}/pulls', {
            owner,
            repo: repoName,
            state: 'open',
            sort: 'updated',
            direction: 'desc',
            per_page: 100,
            page,
        });
        const pagePulls = Array.isArray(pulls)
            ? pulls
            : [];
        for (const pr of pagePulls) {
            if (pr.head?.sha?.toLowerCase() === wanted)
                matches.push({ number: pr.number });
        }
        if (pagePulls.length < 100)
            break;
    }
    return matches;
}
/**
 * Finds open PRs whose head SHA matches the given commit.
 * Used by the status event handler to map a commit status update to PRs.
 */
export async function findPRsForCommit(owner, repoName, commitSha) {
    try {
        return await requestOpenPRsForCommit(owner, repoName, commitSha);
    }
    catch (error) {
        logger.warn({ owner, repoName, commitSha, error: error.message }, 'Failed to find PRs for commit');
        return [];
    }
}
const COMMIT_PRS_CACHE_KEY_PREFIX = 'propr:commit-open-prs';
/**
 * Long enough to absorb the burst of check runs one push produces, short enough
 * that a PR opened for the commit afterwards is soon seen. A run that misses it
 * meanwhile is covered by later check events and polling reconciliation.
 */
export const COMMIT_PRS_CACHE_TTL_SECONDS = 60;
/**
 * "No open PR" is kept much more briefly: a branch pushed and then opened as
 * a PR seconds later would otherwise have its remaining check runs (and the
 * suite completion) dropped for a whole minute. Ten seconds still collapses
 * the burst of a default-branch push, whose commits never have an open PR.
 */
export const COMMIT_PRS_EMPTY_CACHE_TTL_SECONDS = 10;
/**
 * A commit whose lookups keep coming back empty (a default-branch push whose
 * jobs finish over several minutes) is cached for longer each time: the TTL
 * doubles per consecutive empty result in this process, up to the TTL of a
 * found PR, so the window in which a newly opened PR goes unseen never
 * exceeds that of a cached positive result.
 */
const COMMIT_PRS_EMPTY_STREAK_LIMIT = 1_000;
const commitPREmptyStreaks = new Map();
const commitPRLookupsInFlight = new Map();
/** TTL for a lookup result, tracking consecutive empty results for the commit. */
function commitPRsCacheTtlSeconds(key, prs) {
    if (prs.length > 0) {
        commitPREmptyStreaks.delete(key);
        return COMMIT_PRS_CACHE_TTL_SECONDS;
    }
    const streak = (commitPREmptyStreaks.get(key) ?? 0) + 1;
    // Re-insert so the oldest commit is evicted first once the limit is hit.
    commitPREmptyStreaks.delete(key);
    commitPREmptyStreaks.set(key, streak);
    if (commitPREmptyStreaks.size > COMMIT_PRS_EMPTY_STREAK_LIMIT) {
        commitPREmptyStreaks.delete(commitPREmptyStreaks.keys().next().value);
    }
    return Math.min(COMMIT_PRS_EMPTY_CACHE_TTL_SECONDS * 2 ** (streak - 1), COMMIT_PRS_CACHE_TTL_SECONDS);
}
async function readCachedCommitPRs(cache, key) {
    try {
        const raw = await cache.get(key);
        return raw ? JSON.parse(raw) : null;
    }
    catch {
        return null;
    }
}
/**
 * `findPRsForCommit` behind a short-lived Redis cache keyed by repository and
 * commit, plus in-process sharing of a lookup already in flight. Every job of
 * a push (e.g. 20–30 check runs on the default branch, which list no PRs) then
 * costs one GitHub lookup instead of one each. A failed lookup is not cached,
 * and a cache failure falls back to the plain lookup.
 */
export async function findPRsForCommitCached(owner, repoName, commitSha, cache = getUltrafixStateRedis()) {
    const key = `${COMMIT_PRS_CACHE_KEY_PREFIX}:${owner}:${repoName}:${commitSha}`;
    const inFlight = commitPRLookupsInFlight.get(key);
    if (inFlight)
        return inFlight;
    const lookup = (async () => {
        const cached = await readCachedCommitPRs(cache, key);
        if (cached)
            return cached;
        let prs;
        try {
            prs = await requestOpenPRsForCommit(owner, repoName, commitSha);
        }
        catch (error) {
            logger.warn({ owner, repoName, commitSha, error: error.message }, 'Failed to find PRs for commit');
            return [];
        }
        try {
            await cache.set(key, JSON.stringify(prs), 'EX', commitPRsCacheTtlSeconds(key, prs));
        }
        catch (error) {
            logger.debug({ owner, repoName, commitSha, error: error.message }, 'Failed to cache PRs for commit');
        }
        return prs;
    })();
    commitPRLookupsInFlight.set(key, lookup);
    try {
        return await lookup;
    }
    finally {
        commitPRLookupsInFlight.delete(key);
    }
}
