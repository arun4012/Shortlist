import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

// ---------------------------------------------------------------------------
// Configuration (adjust thresholds or poll interval here if needed)
// ---------------------------------------------------------------------------
const THRESHOLDS = {
  '5h': { warn: 0.15, handoff: 0.08, label: '5-hour' },
  weekly: { warn: 0.10, handoff: 0.03, label: 'weekly' },
};
const POLL_TTL_MS = 300_000; // Cache agy usage output for 5 minutes
const AGY_TIMEOUT_MS = 12_000;
const GIT_TIMEOUT_MS = 3_000;
const EPOCH_PLACEHOLDER = '1970-01-01T00:00:00Z';
const STOP_SNAPSHOT_REASONS = new Set([
  'ERROR',
  'MAX_TOKEN_BUDGET_EXCEEDED',
  'MAX_INVOCATIONS',
  'MAX_FORCED_INVOCATIONS',
]);

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
function readStdinJson() {
  try {
    const raw = fs.readFileSync(0, 'utf8').replace(/^\uFEFF/, '').trim();
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

function writeJson(obj) {
  process.stdout.write(`${JSON.stringify(obj)}\n`);
}

function getStateFilePath(input) {
  if (typeof input.artifactDirectoryPath === 'string' && input.artifactDirectoryPath.trim()) {
    return path.join(input.artifactDirectoryPath, 'scratch', '.quota_handoff_state.json');
  }
  return path.join(os.tmpdir(), 'antigravity-quota-handoff-state.json');
}

function readState(filePath) {
  try {
    if (!fs.existsSync(filePath)) return { conversations: {}, cache: null };
    const parsed = JSON.parse(fs.readFileSync(filePath, 'utf8'));
    if (!parsed || typeof parsed !== 'object') return { conversations: {}, cache: null };
    return {
      conversations:
        parsed.conversations && typeof parsed.conversations === 'object' ? parsed.conversations : {},
      cache: parsed.cache && typeof parsed.cache === 'object' ? parsed.cache : null,
    };
  } catch {
    return { conversations: {}, cache: null };
  }
}

function writeState(filePath, state) {
  try {
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, JSON.stringify(state, null, 2), 'utf8');
  } catch {
    // Fail open: state persistence errors must never block the agent loop.
  }
}

function resolveAgyCandidates() {
  const candidates = [];
  if (process.platform === 'win32' && process.env.LOCALAPPDATA) {
    const winDefault = path.join(process.env.LOCALAPPDATA, 'agy', 'bin', 'agy.exe');
    if (fs.existsSync(winDefault)) candidates.push(winDefault);
  }
  candidates.push('agy');
  return candidates;
}

function fetchUsagePayload(state) {
  const fixturePath = process.env.QUOTA_HANDOFF_FIXTURE;
  if (typeof fixturePath === 'string' && fixturePath.length > 0) {
    try {
      const raw = fs.readFileSync(fixturePath, 'utf8').replace(/^\uFEFF/, '');
      return JSON.parse(raw);
    } catch {
      return null;
    }
  }

  const now = Date.now();
  if (
    state.cache &&
    typeof state.cache.fetchedAtMs === 'number' &&
    now - state.cache.fetchedAtMs < POLL_TTL_MS &&
    state.cache.data &&
    typeof state.cache.data === 'object'
  ) {
    return state.cache.data;
  }

  for (const bin of resolveAgyCandidates()) {
    try {
      const res = spawnSync(bin, ['usage', '--json'], {
        encoding: 'utf8',
        stdio: ['ignore', 'pipe', 'pipe'],
        timeout: AGY_TIMEOUT_MS,
        windowsHide: true,
        shell: false,
      });
      if (res.error) {
        // Missing binary: try next candidate. Timeout/other error: stop and fail open.
        if (res.error.code === 'ENOENT') continue;
        return null;
      }
      if (res.status !== 0 || !res.stdout) return null;
      const parsed = JSON.parse(res.stdout.replace(/^\uFEFF/, '').trim());
      state.cache = { fetchedAtMs: now, data: parsed };
      return parsed;
    } catch {
      return null;
    }
  }

  return null;
}

function classifyWindow(bucket) {
  if (typeof bucket.window === 'string') {
    const w = bucket.window.toLowerCase();
    if (w === '5h' || w === 'weekly') return w;
  }
  if (typeof bucket.id !== 'string') return null;
  const lower = bucket.id.toLowerCase();
  if (lower.endsWith('-5h')) return '5h';
  if (lower.endsWith('-weekly')) return 'weekly';
  return null;
}

function extractTrackedBuckets(usagePayload) {
  const groups = usagePayload?.command?.data?.groups;
  if (!Array.isArray(groups)) return [];

  const buckets = [];
  for (const group of groups) {
    if (!group || !Array.isArray(group.buckets)) continue;
    for (const bucket of group.buckets) {
      if (!bucket || typeof bucket !== 'object') continue;
      const windowKey = classifyWindow(bucket);
      if (!windowKey) continue;

      // Missing remaining_fraction means unavailable — never coerce to 0.
      if (
        typeof bucket.remaining_fraction !== 'number' ||
        !Number.isFinite(bucket.remaining_fraction)
      ) {
        continue;
      }

      const resetTime = typeof bucket.reset_time === 'string' ? bucket.reset_time : '';
      // Ignore uninitialized epoch placeholder windows.
      if (resetTime === EPOCH_PLACEHOLDER) continue;
      // Without a reset time, ignore unused 100% buckets to avoid stale noise.
      if (!resetTime && bucket.remaining_fraction >= 1) continue;

      const clampedFraction = Math.max(0, Math.min(1, bucket.remaining_fraction));
      buckets.push({
        id: String(bucket.id),
        windowKey,
        label: THRESHOLDS[windowKey].label,
        remainingFraction: clampedFraction,
        resetTime: resetTime || 'unknown',
      });
    }
  }
  return buckets;
}

function formatResetTime(resetTime) {
  if (!resetTime || resetTime === 'unknown') return 'unknown reset time';
  const date = new Date(resetTime);
  if (Number.isNaN(date.getTime())) return resetTime;
  return date.toLocaleString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZoneName: 'short',
  });
}

function formatPercent(fraction) {
  return `${Math.round(fraction * 100)}%`;
}

function evaluateLevel(bucket) {
  const cfg = THRESHOLDS[bucket.windowKey];
  if (bucket.remainingFraction <= cfg.handoff) return 'handoff';
  if (bucket.remainingFraction <= cfg.warn) return 'warn';
  return null;
}

function buildMessage(alert) {
  const pct = formatPercent(alert.bucket.remainingFraction);
  const reset = formatResetTime(alert.bucket.resetTime);
  if (alert.level === 'handoff') {
    return (
      `QUOTA HANDOFF REQUIRED: ${alert.bucket.label} quota bucket (${alert.bucket.id}) ` +
      `is at ${pct} remaining (resets at ${reset}). Pause new feature work immediately. ` +
      `Follow the \`handoff\` skill (.agents/skills/handoff/SKILL.md) to write/update both ` +
      `HANDOFF.md and a user-facing handoff artifact with current progress, modified files, ` +
      `test status, and the exact next command/step, then tell the user you are ready to ` +
      `resume after the window resets.`
    );
  }
  return (
    `QUOTA NOTICE: ${alert.bucket.label} quota bucket (${alert.bucket.id}) is at ${pct} ` +
    `remaining (resets at ${reset}). Finish the current small step cleanly and avoid ` +
    `starting large multi-file tasks.`
  );
}

function handlePreInvocation(input) {
  const conversationId =
    typeof input.conversationId === 'string' && input.conversationId.trim()
      ? input.conversationId.trim()
      : 'default';
  const statePath = getStateFilePath(input);
  const state = readState(statePath);
  const usagePayload = fetchUsagePayload(state);
  if (!usagePayload) {
    writeState(statePath, state);
    return {};
  }

  const convState =
    state.conversations[conversationId] && typeof state.conversations[conversationId] === 'object'
      ? state.conversations[conversationId]
      : {};

  const buckets = extractTrackedBuckets(usagePayload);
  const pendingAlerts = [];

  for (const bucket of buckets) {
    const existing = convState[bucket.id];
    const sameWindow = existing && existing.resetTime === bucket.resetTime;
    const injectedLevels =
      sameWindow && Array.isArray(existing.levels) ? new Set(existing.levels) : new Set();

    const level = evaluateLevel(bucket);
    if (!level) {
      // Window reset or quota recovered above warning threshold: clear debounce state.
      delete convState[bucket.id];
      continue;
    }

    if (!sameWindow) {
      convState[bucket.id] = { resetTime: bucket.resetTime, levels: [] };
    }

    if (!injectedLevels.has(level)) {
      pendingAlerts.push({ bucket, level, existingLevels: injectedLevels });
    }
  }

  state.conversations[conversationId] = convState;

  if (pendingAlerts.length === 0) {
    writeState(statePath, state);
    return {};
  }

  // Prioritize handoff over warn; break ties by lowest remaining fraction.
  pendingAlerts.sort((a, b) => {
    const rankA = a.level === 'handoff' ? 0 : 1;
    const rankB = b.level === 'handoff' ? 0 : 1;
    if (rankA !== rankB) return rankA - rankB;
    return a.bucket.remainingFraction - b.bucket.remainingFraction;
  });

  const chosen = pendingAlerts[0];
  const updatedLevels = new Set(chosen.existingLevels);
  updatedLevels.add(chosen.level);
  if (chosen.level === 'handoff') updatedLevels.add('warn');

  convState[chosen.bucket.id] = {
    resetTime: chosen.bucket.resetTime,
    levels: Array.from(updatedLevels),
  };
  state.conversations[conversationId] = convState;
  writeState(statePath, state);

  return {
    injectSteps: [
      {
        systemMessage: {
          systemMessage: buildMessage(chosen),
        },
      },
    ],
  };
}

// ---------------------------------------------------------------------------
// Zero-token Stop fallback
// ---------------------------------------------------------------------------
function redactSecrets(text) {
  if (typeof text !== 'string') return '';
  return text
    .replace(/Bearer\s+[A-Za-z0-9\-._~+/]+=*/gi, 'Bearer [REDACTED]')
    .replace(/AIza[0-9A-Za-z\-_]{20,}/g, '[REDACTED_GOOGLE_KEY]')
    .replace(/\b(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b/g, '[REDACTED_TOKEN]')
    .replace(/((?:api[_-]?key|token|secret|password)\s*[=:]\s*)[^\s,;'"`]+/gi, '$1[REDACTED]');
}

function truncate(text, maxLen) {
  if (!text) return '';
  return text.length > maxLen ? `${text.slice(0, maxLen)}…` : text;
}

function runGit(cwd, args) {
  try {
    const res = spawnSync('git', args, {
      cwd,
      encoding: 'utf8',
      timeout: GIT_TIMEOUT_MS,
      windowsHide: true,
      shell: false,
    });
    if (res.error || res.status !== 0) return '(unavailable)';
    return res.stdout.trim() || '(clean)';
  } catch {
    return '(unavailable)';
  }
}

function handleStop(input) {
  const reason = typeof input.terminationReason === 'string' ? input.terminationReason : '';
  if (!STOP_SNAPSHOT_REASONS.has(reason)) {
    return { decision: 'allow' };
  }

  const workspaceDir =
    (typeof input.cwd === 'string' && input.cwd.trim()) ||
    (Array.isArray(input.workspacePaths) && input.workspacePaths[0]) ||
    process.cwd();

  const nowIso = new Date().toISOString();
  const branch = runGit(workspaceDir, ['branch', '--show-current']);
  const status = runGit(workspaceDir, ['status', '--short']);
  const diffStat = runGit(workspaceDir, ['diff', '--stat']);
  const lastCommit = runGit(workspaceDir, ['log', '-1', '--oneline']);

  const safeError = truncate(redactSecrets(input.error || '').replace(/\s+/g, ' ').trim(), 400);
  const safePrompt = truncate(redactSecrets(input.lastUserInput || '').trim(), 500);

  const lines = [
    '# Auto-Generated Safety Handoff (`HANDOFF.auto.md`)',
    '',
    '> Zero-token snapshot created by `.agents/scripts/quota-handoff.mjs` after an unexpected stop.',
    '> Does not overwrite a manual or AI-written `HANDOFF.md`.',
    '',
    `- **Timestamp:** \`${nowIso}\``,
    `- **Termination Reason:** \`${reason}\``,
    `- **Conversation ID:** \`${input.conversationId || 'unknown'}\``,
    `- **Model:** \`${input.modelName || 'unknown'}\``,
    safeError ? `- **Error (sanitized):** \`${safeError}\`` : '- **Error (sanitized):** `(none)`',
    `- **Git Branch:** \`${branch}\``,
    `- **Last Commit:** \`${lastCommit}\``,
    '',
    '## Git Status',
    '```text',
    status,
    '```',
    '',
    '## Diff Summary',
    '```text',
    diffStat,
    '```',
    '',
    '## Last User Input (truncated & sanitized)',
    '```text',
    safePrompt || '(none)',
    '```',
    '',
    '## Session References',
    `- **Transcript Path:** \`${input.transcriptPath || 'unknown'}\``,
    `- **Artifact Directory:** \`${input.artifactDirectoryPath || 'unknown'}\``,
    '',
    '## Resume Tip',
    'Start a new session (or wait for quota reset) and ask: "Read `HANDOFF.md` if present and `HANDOFF.auto.md`, verify `git status`, and continue from the last step."',
    '',
  ];

  try {
    fs.mkdirSync(workspaceDir, { recursive: true });
    fs.writeFileSync(path.join(workspaceDir, 'HANDOFF.auto.md'), lines.join('\n'), 'utf8');
  } catch {
    // Fail open: never block termination if disk write fails.
  }

  return { decision: 'allow' };
}

// ---------------------------------------------------------------------------
// Entrypoint
// ---------------------------------------------------------------------------
function main() {
  const mode = process.argv[2] || 'pre';
  const input = readStdinJson();
  if (mode === 'stop') {
    writeJson(handleStop(input));
  } else {
    writeJson(handlePreInvocation(input));
  }
}

try {
  main();
} catch {
  // Always fail open with valid protojson.
  if (process.argv[2] === 'stop') {
    writeJson({ decision: 'allow' });
  } else {
    writeJson({});
  }
}
