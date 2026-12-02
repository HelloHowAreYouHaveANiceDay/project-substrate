import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

// X4: the Revit scripts cannot run here (no Revit). These tests pin what can be checked without it:
// where each script lives, that the shared region of check.cs and apply.cs is byte-identical, that every .cs
// is lexically sound C#, and that the P1-1/3/4/5/6/7 fixes are in the text.
const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const CORE = path.join(REPO, 'src/profiles/project-core/.standards/project-core');
const EC = path.join(REPO, 'src/profiles/ec-model/.standards/ec-model');
const read = (p) => fs.readFileSync(p, 'utf8').replace(/\r\n/g, '\n');

const CORE_SCRIPTS = ['probe.cs', 'check.cs', 'apply.cs'];
const KIT_SCRIPTS = ['subdiv_tiled.cs', 'copy_proto.cs', 'shell_from_footprint.cs', 'key_schedule_fill.cs', 'plan_section.cs', 'qa_counts.cs', 'openings_from_module.cs'];
const EC_SCRIPTS = ['sheetset.cs', 'paramcheck.cs', ...KIT_SCRIPTS];

function walk(dir) {
  const out = [];
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) out.push(...walk(p)); else out.push(p);
  }
  return out;
}

// A small C# lexer: strips comments and string/char literals (regular, verbatim, interpolated, raw), then checks
// that (), [], {} balance. Not a compiler; it catches the truncated/garbled file class of error.
export function lexCs(src) {
  const stack = [];
  const pairs = { ')': '(', ']': '[', '}': '{' };
  let i = 0; let line = 1;
  const fail = (m) => { throw new Error(`${m} at line ${line}`); };
  while (i < src.length) {
    const c = src[i]; const n = src[i + 1];
    if (c === '\n') { line++; i++; continue; }
    if (c === '/' && n === '/') { while (i < src.length && src[i] !== '\n') i++; continue; }
    if (c === '/' && n === '*') {
      const e = src.indexOf('*/', i + 2); if (e < 0) fail('unterminated block comment');
      line += src.slice(i, e).split('\n').length - 1; i = e + 2; continue;
    }
    if (c === '"' || ((c === '$' || c === '@') && /^[$@]{1,2}"/.test(src.slice(i, i + 3)))) {
      const m = /^([$@]*)"/.exec(src.slice(i, i + 4)); const prefix = m[1]; i += prefix.length + 1;
      if (src.startsWith('""', i) && !prefix) { // """ raw string
        const e = src.indexOf('"""', i + 2); if (e < 0) fail('unterminated raw string');
        line += src.slice(i, e).split('\n').length - 1; i = e + 3; continue;
      }
      const verbatim = prefix.includes('@');
      for (;;) {
        if (i >= src.length) fail('unterminated string');
        const d = src[i];
        if (d === '\n') { line++; if (!verbatim) fail('newline in string'); }
        if (!verbatim && d === '\\') { i += 2; continue; }
        if (verbatim && d === '"' && src[i + 1] === '"') { i += 2; continue; }
        if (d === '"') { i++; break; }
        i++;
      }
      continue;
    }
    if (c === "'") {
      let j = i + 1; if (src[j] === '\\') j++; j++;
      while (src[j] !== "'" && j < i + 12) j++;
      if (src[j] !== "'") fail('bad char literal');
      i = j + 1; continue;
    }
    if ('([{'.includes(c)) stack.push([c, line]);
    else if (')]}'.includes(c)) {
      const top = stack.pop();
      if (!top || top[0] !== pairs[c]) fail(`unbalanced ${c}`);
    }
    i++;
  }
  if (stack.length) fail(`unclosed ${stack[stack.length - 1][0]} opened at line ${stack[stack.length - 1][1]}`);
  return true;
}

test('the lexer catches a truncated script', () => {
  assert.ok(lexCs('var a = new[] { 1, "}" }; // {\nreturn a;'));
  assert.throws(() => lexCs('void F() { if (x) { return; }'), /unclosed/);
  assert.throws(() => lexCs('var s = "abc;'), /newline in string|unterminated/);
});

test('probe, check and apply live once in project-core/revit; the EC scripts live in ec-model/revit', () => {
  for (const f of CORE_SCRIPTS) assert.ok(fs.existsSync(path.join(CORE, 'revit', f)), `project-core/revit/${f}`);
  for (const f of EC_SCRIPTS) {
    const p = KIT_SCRIPTS.includes(f) ? path.join(EC, 'kit', f) : path.join(EC, 'revit', f);
    assert.ok(fs.existsSync(p), p);
  }
  for (const f of CORE_SCRIPTS) assert.ok(!fs.existsSync(path.join(EC, 'revit', f)), `${f} must not be copied into ec-model`);
  assert.ok(!fs.existsSync(path.join(CORE, 'revit', 'frame.cs')), 'frame.cs is retired: the frame is the layout.json title block');
});

test('every .cs under src/profiles is balanced C#', () => {
  const files = walk(path.join(REPO, 'src/profiles')).filter((f) => f.endsWith('.cs'));
  assert.ok(files.length >= 7, `expected the 7 X4 scripts plus the sheet scripts, found ${files.length}`);
  for (const f of files) {
    try { lexCs(read(f)); } catch (e) { assert.fail(`${path.relative(REPO, f)}: ${e.message}`); }
  }
});

function region(text, name) {
  const a = text.indexOf(`// <<<shared:${name}`); const b = text.indexOf(`// >>>shared:${name}`);
  assert.ok(a >= 0 && b > a, `shared region ${name} missing`);
  return text.slice(a, b);
}

test('shared regions REV and CHECK are byte-identical in check.cs and apply.cs (the shared-drift rule)', () => {
  const chk = read(path.join(CORE, 'revit/check.cs')); const app = read(path.join(CORE, 'revit/apply.cs'));
  for (const r of ['REV', 'CHECK']) assert.equal(region(chk, r), region(app, r), `region ${r} drifted`);
});

test('P1-4: the strip and the frame come from layout.json; no hard-coded stock geometry', () => {
  const chk = read(path.join(CORE, 'revit/check.cs'));
  const shared = region(chk, 'CHECK');
  assert.match(shared, /\"strip\"/);
  assert.match(shared, /LoadLayout/);
  assert.doesNotMatch(shared, /right_pt|width_pt|frame\.cs|"frame"/, 'no project-specific frame spec fields');
  assert.doesNotMatch(chk + read(path.join(CORE, 'revit/apply.cs')), /expected 9 curves/, 'P1-7');
});

test('P1-1: set sheets that do not exist are planned (a warning); --final makes them errors', () => {
  const shared = region(read(path.join(CORE, 'revit/check.cs')), 'CHECK');
  assert.match(shared, /planned/);
  assert.match(shared, /final/);
  assert.match(shared, /warnings/);
});

test('P1-3: strip content written by fill_sheet.cs is allowed', () => {
  const shared = region(read(path.join(CORE, 'revit/check.cs')), 'CHECK');
  assert.match(shared, /text_prefix/);
  assert.match(shared, /ec-strip|StripAllowed/);
});

test('P1-5/P1-6: replaces is a list; origin offset is per layout from the standard', () => {
  const shared = region(read(path.join(CORE, 'revit/check.cs')), 'CHECK');
  assert.match(shared, /replaces/);
  assert.match(shared, /origin_offsets_ft/);
  const probe = read(path.join(CORE, 'revit/probe.cs'));
  assert.match(probe, /offset_min/);
  assert.match(probe, /title_block_families/);
  assert.match(probe, /a15c864/, 'header names the commit it was generalised from');
  assert.match(read(path.join(CORE, 'revit/check.cs')), /a15c864/);
  assert.match(read(path.join(CORE, 'revit/apply.cs')), /a15c864/);
});

test('apply.cs is one transaction, idempotent, refuses on blocked, and keeps a revert path', () => {
  const app = read(path.join(CORE, 'revit/apply.cs'));
  assert.match(app, /SubTransaction/);
  assert.match(app, /revert/);
  assert.match(app, /changed/);
  assert.match(app, /refused/);
});

test('sheetset.cs rebuilds EC-ISSUE from sheet.set', () => {
  const s = read(path.join(EC, 'revit/sheetset.cs'));
  assert.match(s, /EC-ISSUE/);
  assert.match(s, /ViewSheetSet/);
  assert.match(s, /sheet/);
});

test('paramcheck.cs reports blank EC_Source / EC_Confidence', () => {
  const s = read(path.join(EC, 'revit/paramcheck.cs'));
  assert.match(s, /EC_Source/);
  assert.match(s, /EC_Confidence/);
  assert.match(s, /OST_Subdivision|Subdivision/);
});

test('subdiv_tiled.cs caps each tile at 200 vertices, one transaction per tile, with a save hook', () => {
  const s = read(path.join(EC, 'kit/subdiv_tiled.cs'));
  assert.match(s, /200/);
  assert.match(s, /TransactionGroup|new Transaction\(/);
  assert.match(s, /save/i);
});

test('copy_proto.cs is generalised by args (no fixed ids or names)', () => {
  const s = read(path.join(EC, 'kit/copy_proto.cs'));
  assert.match(s, /args\.ContainsKey|args\[/);
  assert.doesNotMatch(s, /\b\d{6,}\b/, 'no literal element ids');
});

function runPy(args) {
  return spawnSync('uv', ['run', '--no-project', 'python', path.join(CORE, 'kit/run.py'), ...args], { encoding: 'utf8', cwd: REPO });
}

test('run.py --dry-run prints the argv with --timeout 300 and the pinned instance (no Revit)', () => {
  const r = runPy(['x.cs', '--instance', 'rv9', '--dry-run']);
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.match(r.stdout, /--timeout 300/);
  assert.match(r.stdout, /--instance rv9/);
  assert.match(r.stdout, /--dismiss-stale-dialogs/);
});

test('run.py goes rollback-first above 20 elements', () => {
  const small = runPy(['x.cs', '--instance', 'rv9', '--dry-run', '--elements', '20']);
  const big = runPy(['x.cs', '--instance', 'rv9', '--dry-run', '--elements', '21']);
  assert.equal(small.status, 0); assert.equal(big.status, 0);
  assert.doesNotMatch(small.stdout, /--rollback/);
  assert.match(big.stdout, /rollback: .*--rollback/);
});

test('paramcheck.cs walks only the categories EC_Source is bound to (sheets and Project Information have no EC_Source)', () => {
  const s = read(path.join(EC, 'revit/paramcheck.cs'));
  assert.match(s, /GetString\(\) == "EC_Source"/);
});

// Patterson P1 (SB-P1, SB-P2): a TextNote has no Comments parameter in Revit 2026
test('SB-P1: fill_sheet.cs does not use ALL_MODEL_INSTANCE_COMMENTS on text notes', () => {
  const s = read(path.join(EC, 'sheet/fill_sheet.cs'));
  assert.doesNotMatch(s, /ALL_MODEL_INSTANCE_COMMENTS/);
  assert.match(s, /ec-fill/);
});

test('SB-P2: firm-name edit lives in sheet/set_firm.cs (--no-transaction), not fill_sheet.cs', () => {
  const s = read(path.join(EC, 'sheet/fill_sheet.cs'));
  assert.doesNotMatch(s, /EditFamily\(/);
  assert.match(s, /set_firm\.cs/);
  const f = path.join(EC, 'sheet/set_firm.cs');
  assert.ok(fs.existsSync(f), 'set_firm.cs exists');
  const sf = read(f);
  assert.match(sf, /--no-transaction/);
  assert.match(sf, /EditFamily/);
  assert.match(sf, /FIRM NAME/);
});

test('SB-P3: fill_sheet.cs writes the disclaimer field', () => {
  assert.match(read(path.join(EC, 'sheet/fill_sheet.cs')), /disclaimer_sources/);
});

// P2 (SB-P4, SB-P5, SB-P6, SB-P9): string tests, since the scripts cannot run without Revit.
const codeOf = (s) => s.split('\n').filter((l) => !l.trim().startsWith('//')).join('\n');

test('shell_from_footprint.cs dry run reads areas before the rollback and guards the catch (SB-P4)', () => {
  const code = codeOf(read(path.join(EC, 'kit/shell_from_footprint.cs')));
  const i = code.indexOf('if (dry) sp.RollBack()');
  assert.ok(i > 0, 'sub-transaction rollback present');
  const after = code.slice(i).split('\n').slice(1).join('\n').split('if (dry) tx.RollBack')[0];
  assert.doesNotMatch(after, /\.Area\b/, 'no .Area read after the rollback line');
  assert.match(code, /catch \(Exception ex\) \{ if \(sp\.GetStatus\(\) == TransactionStatus\.Started\) sp\.RollBack\(\)/);
});

test('shell_from_footprint.cs places rooms in the target phase through plan topology, never ROOM_PHASE .Set (SB-P5)', () => {
  const code = codeOf(read(path.join(EC, 'kit/shell_from_footprint.cs')));
  assert.match(code, /get_PlanTopology\(lvl, phase\)/);
  assert.match(code, /NewRoom\(phase\)/);
  assert.match(code, /NewRoom\(t, circ\)/);
  assert.doesNotMatch(code, /rph\.Set\(/);
  assert.doesNotMatch(code, /NewRoom\(lvl,/);
  assert.match(code, /throw new InvalidOperationException\("room " \+ k \+ " is in phase/);
});

test('key_schedule_fill.cs uses the positional ~tmp rename method (SB-P6)', () => {
  const s = read(path.join(EC, 'kit/key_schedule_fill.cs'));
  assert.match(s, /"~tmp" \+ i/);
  assert.match(s, /InsertRow\(1\)/);
  assert.doesNotMatch(s, /\bpool\b/, 'the old pool hand-out is gone');
});

test('qa_counts.cs emits the five survival counts and fails on a drop (SB-P9)', () => {
  const s = read(path.join(EC, 'kit/qa_counts.cs'));
  for (const k of ['toposolids', 'subdivisions', 'rooms', 'roofs', 'sheets']) assert.match(s, new RegExp(`\\["${k}"\\]`));
  assert.match(s, /expect/);
  assert.match(s, /drops/);
  assert.match(read(path.join(EC, 'qa/MODEL.md')), /No bulk SketchPlane deletes/);
  assert.match(read(path.join(EC, 'kit/subdiv_tiled.cs')), /Never delete SketchPlanes in bulk/);
});
