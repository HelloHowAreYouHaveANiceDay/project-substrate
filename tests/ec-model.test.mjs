import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SUB = path.join(REPO, 'substrate.mjs');
const scratch = () => fs.mkdtempSync(path.join(os.tmpdir(), 'substrate-ec-'));
const sub = (args) => spawnSync(process.execPath, [SUB, ...args], { encoding: 'utf8', cwd: REPO });
const run = (cmd, args, cwd) => spawnSync(cmd, args, { encoding: 'utf8', cwd });
const py = (cwd, ...args) => run('uv', ['run', '--no-project', 'python', ...args], cwd);

test('new --type ec-model makes a project that passes check.mjs and check_standard.py', () => {
  const d = path.join(scratch(), 'demo');
  const r = sub(['new', d, '--type', 'ec-model', '--name', 'demo']);
  assert.equal(r.status, 0, r.stdout + r.stderr);
  for (const f of ['project.json', 'NEXT.md', 'BRIEF.md', 'AGENTS.md', 'model/standards/standard.json',
    '.standards/ec-model/check.json', '.standards/ec-model/RULES.md', '.standards/ec-model/firm.json',
    '.standards/ec-model/schema/standard.schema.json', '.standards/ec-model/sheet/layout-ansi-b.json',
    '.standards/ec-model/sheet/layout-arch-d.json', '.standards/ec-model/params/bindings.json',
    '.standards/ec-model/export/check_standard.py', '.standards/ec-model/qa/MODEL.md',
    '.standards/ec-model/templates/MODEL-PLAN.md', '.standards/ec-model/agents/AGENTS.ec-model.md']) {
    assert.ok(fs.existsSync(path.join(d, f)), `missing ${f}`);
  }
  const pj = JSON.parse(fs.readFileSync(path.join(d, 'project.json'), 'utf8'));
  assert.equal(pj.standard, 'model/standards/standard.json');
  assert.ok(pj.substrate.profiles.some((p) => p.startsWith('ec-model@')));
  const check = run(process.execPath, [path.join(d, '.standards', 'check.mjs')], d);
  assert.equal(check.status, 0, check.stdout + check.stderr);
  const cs = py(d, '.standards/ec-model/export/check_standard.py', 'model/standards/standard.json');
  assert.equal(cs.status, 0, cs.stdout + cs.stderr);
  assert.match(cs.stdout, /standard_chain/);
  assert.equal(run('git', ['status', '--porcelain'], d).stdout.trim(), '');
});

test('--size arch-d selects the 24x36 layout in project.json and the standard', () => {
  const d = path.join(scratch(), 'big');
  const r = sub(['new', d, '--type', 'ec-model', '--name', 'big', '--size', 'arch-d']);
  assert.equal(r.status, 0, r.stdout + r.stderr);
  const std = JSON.parse(fs.readFileSync(path.join(d, 'model/standards/standard.json'), 'utf8'));
  assert.equal(std.layout, 'arch-d');
  assert.deepEqual(std.sheet.size_in, [36, 24]);
});

test('the default size is ANSI B (D8)', () => {
  const d = path.join(scratch(), 'dflt');
  assert.equal(sub(['new', d, '--type', 'ec-model', '--name', 'dflt']).status, 0);
  const std = JSON.parse(fs.readFileSync(path.join(d, 'model/standards/standard.json'), 'utf8'));
  assert.equal(std.layout, 'ansi-b');
  assert.deepEqual(std.sheet.size_in, [17, 11]);
});
