import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SUB = path.join(REPO, 'substrate.mjs');
const scratch = () => fs.mkdtempSync(path.join(os.tmpdir(), 'substrate-new-'));
const sub = (args, opts = {}) => spawnSync(process.execPath, [SUB, ...args], { encoding: 'utf8', cwd: REPO, ...opts });
const py = (cwd, ...args) => spawnSync('uv', ['run', '--no-project', 'python', ...args], { encoding: 'utf8', cwd });

test('new --type core makes a project that passes the gate', () => {
  const d = path.join(scratch(), 'demo');
  const r = sub(['new', d, '--type', 'core', '--name', 'demo']);
  assert.equal(r.status, 0, r.stdout + r.stderr);
  for (const f of ['project.json', 'BRIEF.md', 'AGENTS.md', 'CLAUDE.md', '.gitignore', '.gitattributes', '.standards.json',
    'reference/manifest.csv', 'reference/standard.json', 'reference/.gitattributes', 'issued/.gitattributes',
    '.standards/check.mjs', '.standards/project-core/check.json', 'work/notes/.gitkeep', 'model/.gitkeep']) {
    assert.ok(fs.existsSync(path.join(d, f)), `missing ${f}`);
  }
  const pj = JSON.parse(fs.readFileSync(path.join(d, 'project.json'), 'utf8'));
  assert.equal(pj.name, 'demo');
  assert.equal(pj.model, 'model/rvt/demo.rvt');
  assert.deepEqual(pj.substrate.profiles, ['base@1.0.0', 'project-core@1.0.0']);
  assert.ok(!/<NAME>|<slug>/.test(fs.readFileSync(path.join(d, 'README.md'), 'utf8') + fs.readFileSync(path.join(d, 'reference/standard.json'), 'utf8')));
  const check = spawnSync(process.execPath, [path.join(d, '.standards', 'check.mjs')], { encoding: 'utf8', cwd: d });
  assert.equal(check.status, 0, check.stdout + check.stderr);
  const cr = py(d, '.standards/project-core/reference/check_reference.py', '.');
  assert.equal(cr.status, 0, cr.stdout + cr.stderr);
  const log = spawnSync('git', ['log', '--format=%s'], { encoding: 'utf8', cwd: d });
  assert.match(log.stdout.trim(), /^chore: substrate new core project-core@1\.0\.0$/);
  assert.equal(spawnSync('git', ['status', '--porcelain'], { encoding: 'utf8', cwd: d }).stdout.trim(), '');
});

test('new refuses a non-empty dir', () => {
  const d = scratch();
  fs.writeFileSync(path.join(d, 'x.txt'), 'x');
  const r = sub(['new', d, '--type', 'core', '--name', 'demo']);
  assert.equal(r.status, 1);
  assert.match(r.stderr, /not empty/);
});

test('new rejects a bad name, an unknown type and an absolute or escaping --model', () => {
  assert.match(sub(['new', path.join(scratch(), 'a'), '--type', 'core', '--name', 'bad name']).stderr, /name/);
  assert.match(sub(['new', path.join(scratch(), 'b'), '--type', 'nope', '--name', 'x']).stderr, /unknown type/);
  const abs = sub(['new', path.join(scratch(), 'c'), '--type', 'core', '--name', 'x', '--model', 'C:' + '/models/x.rvt']);
  assert.match(abs.stderr, /relative/);
});

test('an overlay type with no release and no working copy fails with a clear message', () => {
  const r = sub(['new', path.join(scratch(), 'd'), '--type', 'design-project', '--name', 'x']);
  assert.equal(r.status, 1);
  assert.match(r.stderr, /design-project.*not released/);
});

test('describe --json lists types and released profiles', () => {
  const r = sub(['describe', '--json']);
  assert.equal(r.status, 0, r.stderr);
  const j = JSON.parse(r.stdout);
  assert.ok(j.types.some((t) => t.type === 'core' && t.released));
  assert.deepEqual(j.profiles['project-core'], ['1.0.0']);
});

test('adopt needs --dry-run, and lists moves, adds and conflicts for an existing project', () => {
  assert.equal(sub(['adopt', scratch(), '--type', 'core']).status, 1);
  const d = scratch();
  fs.mkdirSync(path.join(d, '_model'), { recursive: true });
  fs.mkdirSync(path.join(d, 'reference', 'docs'), { recursive: true });
  fs.writeFileSync(path.join(d, '_model', 'a.txt'), 'x');
  fs.writeFileSync(path.join(d, 'README.md'), 'mine');
  const r = sub(['adopt', d, '--type', 'core', '--dry-run', '--json']);
  assert.equal(r.status, 0, r.stderr);
  const j = JSON.parse(r.stdout);
  assert.equal(j.dryRun, true);
  assert.deepEqual(j.moves, [{ from: '_model', to: 'model' }]);
  assert.ok(j.adds.includes('BRIEF.md'));
  assert.ok(!j.adds.includes('README.md'));
  assert.ok(j.conflicts.some((c) => c.path === 'README.md'));
  assert.ok(fs.existsSync(path.join(d, '_model', 'a.txt')), 'dry run must not touch the project');
});
