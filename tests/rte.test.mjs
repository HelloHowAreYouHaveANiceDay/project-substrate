import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const EC = path.join(REPO, 'src/profiles/ec-model/.standards/ec-model');
const RTE = path.join(EC, 'revit', 'EC-Template-2026.rte');
const sha = (b) => crypto.createHash('sha256').update(b).digest('hex');

test('the .rte is committed, is a Revit/OLE file, and carries no host path (strings extraction)', () => {
  assert.ok(fs.existsSync(RTE), 'revit/EC-Template-2026.rte is missing: build it with sheet/build.sh + revit/phases_ui.py');
  const b = fs.readFileSync(RTE);
  assert.ok(b.length > 200_000 && b.length < 20_000_000, `unexpected size ${b.length}`);
  assert.deepEqual([...b.subarray(0, 8)], [0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1], 'not an OLE compound file');
  const r = spawnSync(process.execPath, [path.join(REPO, 'scripts', 'scrub-rte.mjs'), RTE, '--check'], { encoding: 'utf8' });
  assert.equal(r.status, 0, `host paths found in the .rte: run node scripts/scrub-rte.mjs\n${r.stdout}${r.stderr}`);
});

test('the template scripts exist and the build records the <None> base', () => {
  for (const f of ['revit/template.cs', 'revit/phases_ui.py', 'sheet/build.sh', 'sheet/project_template.cs']) assert.ok(fs.existsSync(path.join(EC, f)), f);
  const pt = fs.readFileSync(path.join(EC, 'sheet/project_template.cs'), 'utf8');
  assert.match(pt, /NewProjectDocument\(UnitSystem\.Imperial\)/, 'the template must start from <None>');
  assert.doesNotMatch(pt, /default\.rte|ProgramData/, 'no stock template path may be read');
  assert.match(fs.readFileSync(path.join(EC, 'RULES.md'), 'utf8'), /<None>/, 'RULES.md must record the template base (SUBSTRATE P2)');
});

test('scripts/release.mjs copies a .rte with CR bytes; a text file with CR is still refused', () => {
  const kit = fs.mkdtempSync(path.join(os.tmpdir(), 'rel-'));
  const mk = (name, files) => {
    const root = path.join(kit, 'src', 'profiles', name);
    for (const [f, buf] of Object.entries(files)) { fs.mkdirSync(path.dirname(path.join(root, f)), { recursive: true }); fs.writeFileSync(path.join(root, f), buf); }
    fs.mkdirSync(path.join(kit, 'profiles', name), { recursive: true });
    fs.writeFileSync(path.join(kit, 'profiles', name, 'CHANGELOG.md'), `# ${name}\n\n## 1.0.0\n\n- x\n`);
  };
  const check = JSON.stringify({ profile: 'binp', version: '0.0.0', commands: [] });
  const bin = Buffer.from([0xd0, 0xcf, 0x0d, 0x0a, 0x00, 0xff]);
  mk('binp', { '.standards/binp/check.json': check, '.standards/binp/revit/t.rte': bin });
  const run = (n) => spawnSync(process.execPath, [path.join(REPO, 'scripts', 'release.mjs'), n, '1.0.0', '--kit-root', kit], { encoding: 'utf8' });
  const ok = run('binp');
  assert.equal(ok.status, 0, ok.stdout + ok.stderr);
  const out = path.join(kit, 'profiles', 'binp', '1.0.0');
  assert.ok(fs.readFileSync(path.join(out, '.standards/binp/revit/t.rte')).equals(bin));
  assert.match(fs.readFileSync(path.join(out, 'SHA256SUMS'), 'utf8'), new RegExp(`${sha(bin)}  \\.standards/binp/revit/t\\.rte`));
  mk('txtp', { '.standards/txtp/check.json': JSON.stringify({ profile: 'txtp', version: '0.0.0', commands: [] }), '.standards/txtp/a.md': 'a\r\nb\r\n' });
  const bad = run('txtp');
  assert.notEqual(bad.status, 0);
  assert.match(bad.stderr, /CR bytes/);
});

test('once ec-model is released, its newest release carries the .rte byte for byte and SHA256SUMS lists it', (ctx) => {
  const vf = path.join(REPO, 'profiles', 'ec-model', 'VERSIONS');
  if (!fs.existsSync(vf)) return ctx.skip('ec-model is not released yet');
  const vs = fs.readFileSync(vf, 'utf8').trim().split('\n');
  // a rebuilt .rte is listed under "## Unreleased" until release.mjs cuts the next version: nothing to compare yet
  const cl = fs.readFileSync(path.join(REPO, 'profiles', 'ec-model', 'CHANGELOG.md'), 'utf8');
  const unreleased = (cl.split(/^## /m).find((s) => s.startsWith('Unreleased')) || '');
  if (/`\.rte`|\.rte\b/.test(unreleased)) return ctx.skip('the .rte is rebuilt under Unreleased: compared once ec-model is released');
  const rel = path.join(REPO, 'profiles', 'ec-model', vs[vs.length - 1], '.standards', 'ec-model', 'revit', 'EC-Template-2026.rte');
  assert.ok(fs.existsSync(rel), 'the release lacks the .rte');
  assert.equal(sha(fs.readFileSync(rel)), sha(fs.readFileSync(RTE)), 'released .rte differs from src');
  const sums = fs.readFileSync(path.join(REPO, 'profiles', 'ec-model', vs[vs.length - 1], 'SHA256SUMS'), 'utf8');
  assert.match(sums, /  \.standards\/ec-model\/revit\/EC-Template-2026\.rte$/m);
});
