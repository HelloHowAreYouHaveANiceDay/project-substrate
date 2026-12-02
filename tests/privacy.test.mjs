import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const GATE = path.join(REPO, 'scripts', 'privacy.mjs');
const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'privacy-'));
const gate = (args, env = {}) => spawnSync(process.execPath, [GATE, ...args], { encoding: 'utf8', env: { ...process.env, SUBSTRATE_DENYLIST: '', ...env } });

// Fixture values are assembled at run time so this test file itself stays clean.
const win = 'C:' + '/Users/x';
const ip = ['192', '168', '1', '5'].join('.');
const token = 'gh' + 'p_' + 'a'.repeat(36);
const apn = ['123', '456', '789'].join('-');
const secretWord = 'zebrafish' + 'quartz';

function fixture() {
  const d = tmp();
  fs.writeFileSync(path.join(d, 'leak.txt'), [`path ${win}/proj`, `host ${ip}`, `tok ${token}`, `apn ${apn}`, `name ${secretWord} here`, ''].join('\n'));
  fs.writeFileSync(path.join(d, 'deny.txt'), `# private list\n${secretWord}\n`);
  return d;
}

test('five seeded leaks give exactly five hits', () => {
  const d = fixture();
  const r = gate(['--root', d, '--no-git', '--denylist', path.join(d, 'deny.txt'), '--json']);
  const j = JSON.parse(r.stdout);
  assert.equal(r.status, 1);
  assert.equal(j.hits.length, 5, JSON.stringify(j.hits));
  assert.deepEqual(j.hits.map((h) => h.id).sort(), ['apn', 'denylist#1', 'ipv4-private', 'token-github', 'win-path']);
});

test('a denylist hit never prints the word', () => {
  const d = fixture();
  const r = gate(['--root', d, '--no-git', '--denylist', path.join(d, 'deny.txt')]);
  assert.ok(!r.stdout.includes(secretWord));
  assert.match(r.stdout, /denylist#1/);
});

test('SUBSTRATE_DENYLIST env works and is case-insensitive', () => {
  const d = tmp();
  fs.writeFileSync(path.join(d, 'a.txt'), `Mentions ${secretWord.toUpperCase()}\n`);
  const r = gate(['--root', d, '--no-git', '--json'], { SUBSTRATE_DENYLIST: secretWord });
  assert.equal(JSON.parse(r.stdout).hits.length, 1);
});

test('without a denylist the gate runs the public patterns and says skipped', () => {
  const d = tmp();
  fs.writeFileSync(path.join(d, 'a.txt'), 'clean text, see user@example.com\n');
  const r = gate(['--root', d, '--no-git']);
  assert.equal(r.status, 0, r.stdout);
  assert.match(r.stdout, /denylist: skipped/);
});

test('--require-denylist fails when no denylist is given', () => {
  const d = tmp();
  fs.writeFileSync(path.join(d, 'a.txt'), 'clean\n');
  assert.equal(gate(['--root', d, '--no-git', '--require-denylist']).status, 1);
});

test('each public pattern fires', () => {
  const cases = {
    'unc-path': '\\\\' + 'fileserver\\share',
    'mac-home': 'open /Users/' + 'someone/notes',
    'token-sk': 'sk-' + 'b'.repeat(24),
    'token-slack': 'xox' + 'b-' + '1234567890-abcdef',
    'token-aws': 'AKIA' + 'ABCDEFGHIJKLMNOP',
    'token-jwt': 'eyJ' + 'hbGciOiJI.eyJ' + 'zdWIiOiIx.abcdefgh12',
    email: 'mail ' + 'person' + '@' + 'corp.net',
    'street-address': 'lives at 42 ' + 'Oak Street' + ' no; 42 Oak ' + 'Ave',
    'slack-id': 'ping U0' + 'ABCDEFGHI',
    'ipv4-private': 'at 10.' + '0.0.7 and 172.' + '16.4.4',
  };
  for (const [id, text] of Object.entries(cases)) {
    const d = tmp();
    fs.writeFileSync(path.join(d, 'a.txt'), text + '\n');
    const j = JSON.parse(gate(['--root', d, '--no-git', '--json']).stdout);
    assert.ok(j.hits.some((h) => h.id === id), `${id} did not fire on: ${text}`);
  }
});

test('example.com and example.org emails are fine', () => {
  const d = tmp();
  fs.writeFileSync(path.join(d, 'a.txt'), 'a@example.com b@example.org\n');
  assert.equal(gate(['--root', d, '--no-git']).status, 0);
});

test('binary files are scanned through string extraction (ASCII and UTF-16LE)', () => {
  const d = tmp();
  const ascii = Buffer.from(`\0\0\x01${win}/model.rvt\0\x02`);
  const wide = Buffer.concat([Buffer.from([0, 1, 2, 0]), Buffer.from(`${ip} host`, 'utf16le'), Buffer.from([0, 0])]);
  fs.writeFileSync(path.join(d, 'a.rte'), ascii);
  fs.writeFileSync(path.join(d, 'b.rfa'), wide);
  const j = JSON.parse(gate(['--root', d, '--no-git', '--json']).stdout);
  assert.deepEqual(j.hits.map((h) => `${h.file}:${h.id}`).sort(), ['a.rte:win-path', 'b.rfa:ipv4-private']);
});

test('allowlist needs a reason, and a matching line silences the hit', () => {
  const d = tmp();
  fs.writeFileSync(path.join(d, 'a.txt'), `${win}\n`);
  fs.writeFileSync(path.join(d, 'privacy-allow.txt'), 'a.txt:win-path:\n');
  const bad = gate(['--root', d, '--no-git']);
  assert.equal(bad.status, 1);
  assert.match(bad.stdout, /need <path-glob>:<pattern-id>:<reason>/);
  fs.writeFileSync(path.join(d, 'privacy-allow.txt'), '# why\na.txt:win-path:regex documentation\n');
  const ok = gate(['--root', d, '--no-git']);
  assert.equal(ok.status, 0, ok.stdout);
});

test('the repository itself is clean (public patterns; the CI secret adds the denylist)', () => {
  const r = gate(['--root', REPO]);
  assert.equal(r.status, 0, r.stdout);
});
