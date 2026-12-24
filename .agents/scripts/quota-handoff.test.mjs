import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { describe, it } from 'node:test';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SCRIPT_PATH = path.join(__dirname, 'quota-handoff.mjs');
const RESET_5H = '2026-12-25T03:00:00Z';
const RESET_5H_NEXT = '2026-12-25T08:00:00Z';
const RESET_WEEKLY = '2026-12-31T00:00:00Z';

function makeTempDir() {
  return fs.mkdtempSync(path.join(os.tmpdir(), 'quota-handoff-test-'));
}

function writeFixture(dir, buckets) {
  const fixturePath = path.join(dir, 'usage-fixture.json');
  const payload = {
    command: {
      data: {
        groups: [
          {
            name: 'Default',
            buckets,
          },
        ],
      },
    },
  };
  fs.writeFileSync(fixturePath, JSON.stringify(payload), 'utf8');
  return fixturePath;
}

function runHook(mode, input, { fixturePath } = {}) {
  const env = { ...process.env };
  if (fixturePath !== undefined) {
    env.QUOTA_HANDOFF_FIXTURE = fixturePath;
  } else {
    delete env.QUOTA_HANDOFF_FIXTURE;
  }

  const res = spawnSync(process.execPath, [SCRIPT_PATH, mode], {
    input: JSON.stringify(input),
    encoding: 'utf8',
    env,
    windowsHide: true,
    timeout: 10_000,
  });

  assert.equal(res.status, 0, `Hook exited non-zero: ${res.status} stderr=${res.stderr}`);
  const parsed = JSON.parse(res.stdout.trim());
  assertValidSchema(mode, parsed);
  return parsed;
}

function assertValidSchema(mode, obj) {
  assert.equal(typeof obj, 'object');
  assert.notEqual(obj, null);
  const keys = Object.keys(obj);
  if (mode === 'pre') {
    for (const k of keys) {
      assert.ok(['injectSteps', 'terminationBehavior'].includes(k), `Unexpected pre key: ${k}`);
    }
    if (obj.injectSteps !== undefined) {
      assert.ok(Array.isArray(obj.injectSteps));
      for (const step of obj.injectSteps) {
        assert.ok(
          step.systemMessage && typeof step.systemMessage.systemMessage === 'string',
          'Expected nested systemMessage.systemMessage string'
        );
      }
    }
  } else {
    assert.deepEqual(keys, ['decision'], `Unexpected stop keys: ${keys.join(',')}`);
    assert.equal(typeof obj.decision, 'string');
  }
}

describe('quota-handoff hook', () => {
  it('1. emits {} when both 5-hour and weekly quotas are healthy', () => {
    const dir = makeTempDir();
    try {
      const fixturePath = writeFixture(dir, [
        { id: 'gemini-5h', remaining_fraction: 0.65, reset_time: RESET_5H },
        { id: 'gemini-weekly', remaining_fraction: 0.4, reset_time: RESET_WEEKLY },
      ]);
      const out = runHook(
        'pre',
        { conversationId: 'c1', artifactDirectoryPath: dir, invocationNum: 0 },
        { fixturePath }
      );
      assert.deepEqual(out, {});
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('2 & 3. injects 5-hour warning once at <= 15% and debounces repeat calls', () => {
    const dir = makeTempDir();
    try {
      const fixturePath = writeFixture(dir, [
        { id: 'gemini-5h', remaining_fraction: 0.14, reset_time: RESET_5H },
        { id: 'gemini-weekly', remaining_fraction: 0.6, reset_time: RESET_WEEKLY },
      ]);
      const first = runHook(
        'pre',
        { conversationId: 'c2', artifactDirectoryPath: dir, invocationNum: 0 },
        { fixturePath }
      );
      const msg = first.injectSteps[0].systemMessage.systemMessage;
      assert.match(msg, /QUOTA NOTICE/);
      assert.match(msg, /5-hour/);
      assert.match(msg, /gemini-5h/);
      assert.match(msg, /14%/);

      const second = runHook(
        'pre',
        { conversationId: 'c2', artifactDirectoryPath: dir, invocationNum: 1 },
        { fixturePath }
      );
      assert.deepEqual(second, {});
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('4. escalates from warn to handoff once at <= 8% remaining for 5-hour window', () => {
    const dir = makeTempDir();
    try {
      const warnFixture = writeFixture(dir, [
        { id: 'gemini-5h', remaining_fraction: 0.14, reset_time: RESET_5H },
      ]);
      const warnOut = runHook(
        'pre',
        { conversationId: 'c4', artifactDirectoryPath: dir, invocationNum: 0 },
        { fixturePath: warnFixture }
      );
      assert.match(warnOut.injectSteps[0].systemMessage.systemMessage, /QUOTA NOTICE/);

      const handoffFixture = writeFixture(dir, [
        { id: 'gemini-5h', remaining_fraction: 0.07, reset_time: RESET_5H },
      ]);
      const handoffOut = runHook(
        'pre',
        { conversationId: 'c4', artifactDirectoryPath: dir, invocationNum: 1 },
        { fixturePath: handoffFixture }
      );
      const msg = handoffOut.injectSteps[0].systemMessage.systemMessage;
      assert.match(msg, /QUOTA HANDOFF REQUIRED/);
      assert.match(msg, /7%/);
      assert.match(msg, /HANDOFF\.md/);

      const repeatOut = runHook(
        'pre',
        { conversationId: 'c4', artifactDirectoryPath: dir, invocationNum: 2 },
        { fixturePath: handoffFixture }
      );
      assert.deepEqual(repeatOut, {});
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('5. warns for weekly <= 10% and does NOT warn at 12%', () => {
    const dir = makeTempDir();
    try {
      const okFixture = writeFixture(dir, [
        { id: 'gemini-5h', remaining_fraction: 0.8, reset_time: RESET_5H },
        { id: 'gemini-weekly', remaining_fraction: 0.12, reset_time: RESET_WEEKLY },
      ]);
      assert.deepEqual(
        runHook(
          'pre',
          { conversationId: 'c5', artifactDirectoryPath: dir, invocationNum: 0 },
          { fixturePath: okFixture }
        ),
        {}
      );

      const warnFixture = writeFixture(dir, [
        { id: 'gemini-5h', remaining_fraction: 0.8, reset_time: RESET_5H },
        { id: 'gemini-weekly', remaining_fraction: 0.09, reset_time: RESET_WEEKLY },
      ]);
      const warnOut = runHook(
        'pre',
        { conversationId: 'c5', artifactDirectoryPath: dir, invocationNum: 1 },
        { fixturePath: warnFixture }
      );
      const msg = warnOut.injectSteps[0].systemMessage.systemMessage;
      assert.match(msg, /QUOTA NOTICE/);
      assert.match(msg, /weekly/);
      assert.match(msg, /gemini-weekly/);
      assert.match(msg, /9%/);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('6. prioritizes weekly handoff (<= 3%) over 5-hour warning (<= 15%)', () => {
    const dir = makeTempDir();
    try {
      const fixturePath = writeFixture(dir, [
        { id: 'gemini-5h', remaining_fraction: 0.14, reset_time: RESET_5H },
        { id: 'gemini-weekly', remaining_fraction: 0.02, reset_time: RESET_WEEKLY },
      ]);
      const out = runHook(
        'pre',
        { conversationId: 'c6', artifactDirectoryPath: dir, invocationNum: 0 },
        { fixturePath }
      );
      const msg = out.injectSteps[0].systemMessage.systemMessage;
      assert.match(msg, /QUOTA HANDOFF REQUIRED/);
      assert.match(msg, /gemini-weekly/);
      assert.match(msg, /2%/);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('7. debounces weekly and 5-hour buckets independently', () => {
    const dir = makeTempDir();
    try {
      const weeklyOnly = writeFixture(dir, [
        { id: 'gemini-5h', remaining_fraction: 0.8, reset_time: RESET_5H },
        { id: 'gemini-weekly', remaining_fraction: 0.09, reset_time: RESET_WEEKLY },
      ]);
      const first = runHook(
        'pre',
        { conversationId: 'c7', artifactDirectoryPath: dir, invocationNum: 0 },
        { fixturePath: weeklyOnly }
      );
      assert.match(first.injectSteps[0].systemMessage.systemMessage, /gemini-weekly/);

      const bothWarn = writeFixture(dir, [
        { id: 'gemini-5h', remaining_fraction: 0.13, reset_time: RESET_5H },
        { id: 'gemini-weekly', remaining_fraction: 0.09, reset_time: RESET_WEEKLY },
      ]);
      const second = runHook(
        'pre',
        { conversationId: 'c7', artifactDirectoryPath: dir, invocationNum: 1 },
        { fixturePath: bothWarn }
      );
      assert.match(second.injectSteps[0].systemMessage.systemMessage, /gemini-5h/);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('8. re-arms automatically when reset_time rolls over', () => {
    const dir = makeTempDir();
    try {
      const oldWin = writeFixture(dir, [
        { id: 'gemini-5h', remaining_fraction: 0.12, reset_time: RESET_5H },
      ]);
      assert.ok(
        runHook(
          'pre',
          { conversationId: 'c8', artifactDirectoryPath: dir, invocationNum: 0 },
          { fixturePath: oldWin }
        ).injectSteps
      );

      const newWin = writeFixture(dir, [
        { id: 'gemini-5h', remaining_fraction: 0.12, reset_time: RESET_5H_NEXT },
      ]);
      const nextOut = runHook(
        'pre',
        { conversationId: 'c8', artifactDirectoryPath: dir, invocationNum: 1 },
        { fixturePath: newWin }
      );
      assert.match(nextOut.injectSteps[0].systemMessage.systemMessage, /QUOTA NOTICE/);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('9. treats missing remaining_fraction as unavailable (not 0%)', () => {
    const dir = makeTempDir();
    try {
      const fixturePath = writeFixture(dir, [
        { id: 'gemini-5h', reset_time: RESET_5H },
        { id: 'gemini-weekly', remaining_fraction: null, reset_time: RESET_WEEKLY },
      ]);
      assert.deepEqual(
        runHook(
          'pre',
          { conversationId: 'c9', artifactDirectoryPath: dir, invocationNum: 0 },
          { fixturePath }
        ),
        {}
      );
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('10. ignores epoch placeholder 1970-01-01T00:00:00Z windows', () => {
    const dir = makeTempDir();
    try {
      const fixturePath = writeFixture(dir, [
        { id: '3p-5h', remaining_fraction: 0.01, reset_time: '1970-01-01T00:00:00Z' },
      ]);
      assert.deepEqual(
        runHook(
          'pre',
          { conversationId: 'c10', artifactDirectoryPath: dir, invocationNum: 0 },
          { fixturePath }
        ),
        {}
      );
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('11. fails open with {} when agy fixture/binary is unavailable', () => {
    const dir = makeTempDir();
    try {
      const out = runHook(
        'pre',
        { conversationId: 'c11', artifactDirectoryPath: dir, invocationNum: 0 },
        { fixturePath: path.join(dir, 'does-not-exist.json') }
      );
      assert.deepEqual(out, {});
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('12. Stop hook ignores NO_TOOL_CALL and does not create HANDOFF.auto.md', () => {
    const dir = makeTempDir();
    try {
      const out = runHook('stop', {
        conversationId: 'c12',
        terminationReason: 'NO_TOOL_CALL',
        cwd: dir,
      });
      assert.deepEqual(out, { decision: 'allow' });
      assert.equal(fs.existsSync(path.join(dir, 'HANDOFF.auto.md')), false);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it('13. Stop hook writes sanitized HANDOFF.auto.md on ERROR', () => {
    const dir = makeTempDir();
    try {
      const out = runHook('stop', {
        conversationId: 'c13',
        terminationReason: 'ERROR',
        modelName: 'gemini-test',
        error: 'Quota error Bearer secret-token-123 api_key=MYSECRETVALUE',
        lastUserInput: 'Finish step 2 using token=ANOTHERSECRET',
        cwd: dir,
        transcriptPath: path.join(dir, 'transcript.jsonl'),
        artifactDirectoryPath: dir,
      });
      assert.deepEqual(out, { decision: 'allow' });
      const autoPath = path.join(dir, 'HANDOFF.auto.md');
      assert.equal(fs.existsSync(autoPath), true);
      const content = fs.readFileSync(autoPath, 'utf8');
      assert.match(content, /Auto-Generated Safety Handoff/);
      assert.match(content, /ERROR/);
      assert.match(content, /\[REDACTED\]/);
      assert.doesNotMatch(content, /secret-token-123/);
      assert.doesNotMatch(content, /MYSECRETVALUE/);
      assert.doesNotMatch(content, /ANOTHERSECRET/);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });
});
