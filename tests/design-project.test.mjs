import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SUB = path.join(REPO, 'substrate.mjs');
const scratch = () => fs.mkdtempSync(path.join(os.tmpdir(), 'substrate-dp-'));
const sub = (args) => spawnSync(process.execPath, [SUB, ...args], { encoding: 'utf8', cwd: REPO });
const run = (cmd, args, cwd) => spawnSync(cmd, args, { encoding: 'utf8', cwd });
const checkStd = (d, file = 'model/standards/standard.json') => run('uv', ['run', '--no-project', 'python', '.standards/design-project/export/check_design.py', file], d);

function make() {
  const d = path.join(scratch(), 'demo');
  const r = sub(['new', d, '--type', 'design-project', '--name', 'demo']);
  assert.equal(r.status, 0, r.stdout + r.stderr);
  return d;
}

test('new --type design-project makes a project that passes check.mjs and check_design.py', () => {
  const d = make();
  for (const f of ['project.json', 'NEXT.md', 'BRIEF.md', 'AGENTS.md', 'model/standards/standard.json',
    '.standards/design-project/check.json', '.standards/design-project/RULES.md', '.standards/design-project/firm.json',
    '.standards/design-project/schema/standard.schema.json', '.standards/design-project/export/check_design.py',
    '.standards/design-project/qa/DESIGN.md', '.standards/design-project/agents/AGENTS.design-project.md',
    '.standards/design-project/templates/STANDARDS-PLAN.md', '.standards/design-project/templates/DESIGN-OPTION.md',
    '.standards/design-project/templates/MARKUP-ROUND.md']) {
    assert.ok(fs.existsSync(path.join(d, f)), `missing ${f}`);
  }
  const pj = JSON.parse(fs.readFileSync(path.join(d, 'project.json'), 'utf8'));
  assert.equal(pj.standard, 'model/standards/standard.json');
  assert.ok(pj.substrate.profiles.some((p) => p.startsWith('design-project@')));
  const check = run(process.execPath, [path.join(d, '.standards', 'check.mjs')], d);
  assert.equal(check.status, 0, check.stdout + check.stderr);
  const cs = checkStd(d);
  assert.equal(cs.status, 0, cs.stdout + cs.stderr);
  assert.match(cs.stdout, /standard_chain/);
  assert.equal(run('git', ['status', '--porcelain'], d).stdout.trim(), '');
});

test('the overlay ships no stamp scripts and no host paths', () => {
  const root = path.join(REPO, 'src', 'profiles', 'design-project');
  const files = [];
  (function walk(p) { for (const e of fs.readdirSync(p, { withFileTypes: true })) { const f = path.join(p, e.name); e.isDirectory() ? walk(f) : files.push(f); } })(root);
  assert.ok(!files.some((f) => /stamp[^/\\]*\.(cs|py|json)$/i.test(f)), 'a stamp script/config is in the overlay');
  for (const f of files) assert.ok(!/[A-Za-z]:[\\/](Users|ProgramData)/.test(fs.readFileSync(f, 'utf8')), `host path in ${f}`);
});

test('a design-project-shaped standard (synthetic, names scrubbed) validates; stamp keys optional', () => {
  const d = make();
  const std = {
    extends: '../../.standards/design-project/firm.json', profile: JSON.parse(fs.readFileSync(path.join(d, '.standards/design-project/check.json'), 'utf8')).version ? `design-project@${JSON.parse(fs.readFileSync(path.join(d, '.standards/design-project/check.json'), 'utf8')).version}` : '',
    standard: 'p1', schema: 1,
    sheet: { size_in: [42, 30], set: ['A103', 'A301', 'A302'] },
    frame: { family: 'STD Frame E1', template: '<family template path>', replaces: ['E1 30 x 42 Horizontal'], origin_offset_ft: [0, 0],
      border: { inset_in: 0.5, style: '<Medium Lines>' }, region: { right_pt: 36, width_pt: 306, top_pt: 36, bottom_pt: 36 },
      reserved_line: { subcategory: 'Reserved', weight: 1, rgb: [160, 160, 160] } },
    gate: { waivers: [{ sheet: 'A103', element: 1, kind: 'viewport-annotation', reason: 'a line runs under the strip' }] },
    stamp_layout: 'stamp-a/1', stamp_config: 'stamp.json',
    export: { media_box_pt: [3024.24, 2160], media_box_tol_pt: 0.5, raster_images_per_page: 0 },
    pending: [{ item: 'waiver A103', decision: 'shorten the line', status: 'open' }],
  };
  fs.writeFileSync(path.join(d, 'model/standards/full.json'), JSON.stringify(std, null, 2));
  const ok = checkStd(d, 'model/standards/full.json');
  assert.equal(ok.status, 0, ok.stdout + ok.stderr);
  delete std.stamp_layout; delete std.stamp_config;
  fs.writeFileSync(path.join(d, 'model/standards/nostamp.json'), JSON.stringify(std, null, 2));
  const ns = checkStd(d, 'model/standards/nostamp.json');
  assert.equal(ns.status, 0, ns.stdout + ns.stderr);
  assert.match(ns.stdout, /D4/);
});

test('the checker rejects a half stamp, an unknown waiver sheet, a duplicate sheet and a wrong pin', () => {
  const d = make();
  const base = JSON.parse(fs.readFileSync(path.join(d, 'model/standards/standard.json'), 'utf8'));
  const bad = (patch, re) => {
    fs.writeFileSync(path.join(d, 'model/standards/bad.json'), JSON.stringify({ ...base, ...patch }));
    const r = checkStd(d, 'model/standards/bad.json');
    assert.equal(r.status, 1, r.stdout);
    assert.match(r.stdout, re);
  };
  bad({ stamp_layout: 'x' }, /set both stamp_layout and stamp_config/);
  bad({ gate: { waivers: [{ sheet: 'Z999', reason: 'r' }] } }, /not a sheet of sheet.set/);
  bad({ sheet: { size_in: [36, 24], set: ['A101', 'A101'] } }, /duplicate sheet/);
  bad({ profile: 'design-project@9.9.9' }, /D1 profile pin/);
});
