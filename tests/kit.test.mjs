import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const sha = (f) => crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex');
const pinned = path.join(REPO, 'node_modules', 'standards', 'profiles', 'base');

function walk(dir, rel = '') {
  const out = [];
  for (const e of fs.readdirSync(path.join(dir, rel), { withFileTypes: true })) {
    const r = rel ? `${rel}/${e.name}` : e.name;
    if (e.isDirectory()) out.push(...walk(dir, r)); else out.push(r);
  }
  return out.sort();
}

test('check.mjs in the kit is a byte copy of the pinned standards base release', () => {
  const versions = fs.readFileSync(path.join(REPO, 'profiles', 'base', 'VERSIONS'), 'utf8').trim().split('\n');
  for (const v of versions) {
    const ours = path.join(REPO, 'profiles', 'base', v, '.standards', 'check.mjs');
    const theirs = path.join(pinned, v, '.standards', 'check.mjs');
    assert.ok(fs.existsSync(theirs), `pinned standards has no base ${v}: bump the pin`);
    assert.equal(sha(ours), sha(theirs), `base ${v} check.mjs drifted from the pinned standards release`);
    assert.equal(sha(path.join(REPO, 'profiles', 'base', v, 'SHA256SUMS')), sha(path.join(pinned, v, 'SHA256SUMS')));
  }
});

test('src/profiles/base equals the pinned standards src (no local edits)', () => {
  const a = path.join(REPO, 'src', 'profiles', 'base');
  const b = path.join(REPO, 'node_modules', 'standards', 'src', 'profiles', 'base');
  assert.deepEqual(walk(a), walk(b));
  for (const f of walk(a)) assert.equal(sha(path.join(a, f)), sha(path.join(b, f)), f);
});

test('every released profile dir matches its SHA256SUMS and the src (except the stamped version)', () => {
  const pdir = path.join(REPO, 'profiles');
  for (const name of fs.readdirSync(pdir)) {
    for (const v of fs.readFileSync(path.join(pdir, name, 'VERSIONS'), 'utf8').trim().split('\n')) {
      const rel = path.join(pdir, name, v);
      const sums = fs.readFileSync(path.join(rel, 'SHA256SUMS'), 'utf8').trim().split('\n').map((l) => /^([0-9a-f]{64}) {2}(.+)$/.exec(l));
      assert.ok(sums.every(Boolean), `${name}@${v}: bad SHA256SUMS line`);
      for (const [, h, f] of sums) assert.equal(sha(path.join(rel, f)), h, `${name}@${v} ${f}`);
      assert.deepEqual(walk(rel).filter((f) => f !== 'SHA256SUMS'), sums.map((m) => m[2]).sort());
      assert.match(fs.readFileSync(path.join(pdir, name, 'CHANGELOG.md'), 'utf8'), new RegExp(`^## ${v.replaceAll('.', '\\.')}\\b`, 'm'));
    }
  }
});

test('the newest project-core release equals src/profiles/project-core (cut a new version to change it)', (ctx) => {
  // Changes waiting for the next release are listed under `## Unreleased` in the CHANGELOG; the release step (X5) cuts the version.
  if (/^## Unreleased\b/m.test(fs.readFileSync(path.join(REPO, 'profiles', 'project-core', 'CHANGELOG.md'), 'utf8'))) return ctx.skip('unreleased changes listed in CHANGELOG');
  const vs = fs.readFileSync(path.join(REPO, 'profiles', 'project-core', 'VERSIONS'), 'utf8').trim().split('\n');
  const v = vs[vs.length - 1];
  const rel = path.join(REPO, 'profiles', 'project-core', v);
  const src = path.join(REPO, 'src', 'profiles', 'project-core');
  assert.deepEqual(walk(src), walk(rel).filter((f) => f !== 'SHA256SUMS'));
  for (const f of walk(src)) {
    if (f === '.standards/project-core/check.json') {
      assert.equal(JSON.parse(fs.readFileSync(path.join(rel, f), 'utf8')).version, v);
      continue;
    }
    assert.equal(sha(path.join(src, f)), sha(path.join(rel, f)), `${f} changed since ${v} was released`);
  }
});

test('project-core files are LF only, and the locked skeleton has no real dotfiles', () => {
  const src = path.join(REPO, 'src', 'profiles', 'project-core');
  for (const f of walk(src)) {
    assert.ok(!fs.readFileSync(path.join(src, f)).includes(13), `${f} has CR bytes`);
    if (f.includes('/skeleton/')) assert.ok(!/\/\.(gitignore|gitattributes)$/.test(f), `${f}: use dot_ prefix in the skeleton`);
  }
});

test('every project-core python tool compiles (stdlib syntax check)', async () => {
  const { spawnSync } = await import('node:child_process');
  const src = path.join(REPO, 'src', 'profiles', 'project-core');
  for (const f of walk(src).filter((x) => x.endsWith('.py'))) {
    const r = spawnSync('uv', ['run', '--no-project', 'python', '-c', 'import ast,sys; ast.parse(open(sys.argv[1], encoding="utf-8").read())', path.join(src, f)], { encoding: 'utf8' });
    assert.equal(r.status, 0, `${f}: ${r.stderr}`);
  }
});
