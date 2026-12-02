#!/usr/bin/env node
// substrate.mjs: instantiate and describe project-substrate projects. Zero dependencies (Node >= 20).
//
//   node substrate.mjs new <dir> --type <core|ec-model|design-project> --name <NAME> [--model <rel path>] [--size ansi-b|arch-d] [--kit <url|path>]
//   node substrate.mjs adopt <dir> --type <t> --dry-run [--json]
//   node substrate.mjs describe [--json]
//
// `new` vendors the type's profiles with the standards repo's own sync.mjs (the pinned dev dependency,
// `npm ci` first), copies the project-owned skeleton, writes project.json (the bim-project seam), runs
// git init and commits. It refuses a non-empty directory. `adopt` only plans (--dry-run is required):
// it lists moves, files to add, and conflicts, and never writes into the project.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)));
const NAME_RE = /^[A-Za-z0-9][A-Za-z0-9_-]*$/;
const VER_RE = /^\d+\.\d+\.\d+$/;
const AGENTS_LINE = 'Standards gate: `node .standards/check.mjs`; rules in `.standards/RULES.md`.';

// type -> overlay profile (null: project-core only). `base` is the standards machinery profile; sync.mjs requires it.
export const TYPES = {
  core: { overlay: null, standard: false },
  'ec-model': { overlay: 'ec-model', standard: true },
  'design-project': { overlay: 'design-project', standard: true },
};
const MOVES = [['_model', 'model']];

const cmpSemver = (a, b) => { const x = a.split('.').map(Number); const y = b.split('.').map(Number); for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] - y[i]; return 0; };
const fail = (msg) => { const e = new Error(msg); e.usage = true; throw e; };

export function releasedProfiles(repo = REPO) {
  const out = {};
  const dir = path.join(repo, 'profiles');
  if (!fs.existsSync(dir)) return out;
  for (const n of fs.readdirSync(dir)) {
    const v = path.join(dir, n, 'VERSIONS');
    if (!fs.existsSync(v)) continue;
    out[n] = fs.readFileSync(v, 'utf8').split('\n').map((s) => s.trim()).filter((s) => VER_RE.test(s)).sort(cmpSemver);
  }
  return out;
}

export function profilesFor(type, released) {
  const t = TYPES[type];
  if (!t) fail(`unknown type ${JSON.stringify(type)}; valid: ${Object.keys(TYPES).join(', ')}`);
  const names = ['base', 'project-core', ...(t.overlay ? [t.overlay] : [])];
  return names.map((n) => {
    const vs = released[n];
    if (!vs || !vs.length) fail(`profile ${n} is not released in this checkout (type ${type} needs it)`);
    return `${n}@${vs[vs.length - 1]}`;
  });
}

function standardsFile(...rel) {
  const cands = [process.env.STANDARDS_DIR && path.join(process.env.STANDARDS_DIR, ...rel), path.join(REPO, 'node_modules', 'standards', ...rel)].filter(Boolean);
  const f = cands.find((c) => fs.existsSync(c));
  if (!f) fail(`standards ${rel.join('/')} not found: run \`npm ci\` in the project-substrate clone (or set STANDARDS_DIR)`);
  return f;
}
const syncPath = () => standardsFile('sync.mjs');

// An overlay that has a working copy in src/profiles but no release yet (ec-model before its first release) is
// snapshotted as 0.0.0 into a throwaway kit, so `new` works from a clone. Released profiles are always preferred.
function devKit(names) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'substrate-devkit-'));
  fs.cpSync(path.join(REPO, 'profiles'), path.join(tmp, 'profiles'), { recursive: true });
  for (const n of names) {
    fs.cpSync(path.join(REPO, 'src', 'profiles', n), path.join(tmp, 'src', 'profiles', n), { recursive: true });
    fs.mkdirSync(path.join(tmp, 'profiles', n), { recursive: true });
    fs.writeFileSync(path.join(tmp, 'profiles', n, 'CHANGELOG.md'), `# ${n}

## 0.0.0

- Unreleased working copy.
`);
    const r = spawnSync(process.execPath, [path.join(REPO, 'scripts', 'release.mjs'), n, '0.0.0', '--kit-root', tmp], { encoding: 'utf8' });
    if (r.status !== 0) fail(`could not snapshot the ${n} working copy:
${r.stdout}${r.stderr}`);
  }
  return tmp;
}

function walk(dir, rel = '') {
  const out = [];
  for (const e of fs.readdirSync(path.join(dir, rel), { withFileTypes: true })) {
    const r = rel ? `${rel}/${e.name}` : e.name;
    if (e.isDirectory()) out.push(...walk(dir, r)); else out.push(r);
  }
  return out;
}

// dot_gitignore -> .gitignore (a real .gitignore/.gitattributes inside the vendored skeleton would act on the vendored copy)
const outName = (rel) => rel.split('/').map((s) => (s.startsWith('dot_') ? `.${s.slice(4)}` : s)).join('/');

const subst = (text, name) => text.replaceAll('<NAME>', name).replaceAll('<slug>', name.toLowerCase());

function skeletonFiles(root, profiles) {
  const m = new Map(); // out rel -> abs source (later profiles win)
  for (const p of profiles) {
    const sk = path.join(root, '.standards', p.split('@')[0], 'skeleton');
    if (!fs.existsSync(sk)) continue;
    for (const f of walk(sk)) m.set(outName(f), path.join(sk, ...f.split('/')));
  }
  return m;
}

function git(cwd, args) {
  const r = spawnSync('git', args, { cwd, encoding: 'utf8' });
  if (r.status !== 0) fail(`git ${args.join(' ')} failed: ${(r.stderr || r.stdout).trim()}`);
  return r.stdout;
}

export async function cmdNew(argv, out = console) {
  const o = parseOpts(argv, ['type', 'name', 'model', 'size', 'kit']);
  const [dirArg] = o.rest;
  if (!dirArg) fail('usage: new <dir> --type <type> --name <NAME> [--model <rel path>] [--size ansi-b|arch-d] [--kit <url|path>]');
  if (!o.type) fail('--type is required');
  if (!o.name || !NAME_RE.test(o.name)) fail(`--name must match ${NAME_RE}`);
  if (o.size && !['ansi-b', 'arch-d'].includes(o.size)) fail('--size must be ansi-b or arch-d');
  const type = TYPES[o.type] ? o.type : fail(`unknown type ${JSON.stringify(o.type)}; valid: ${Object.keys(TYPES).join(', ')}`);
  const model = o.model ?? `model/rvt/${o.name}.rvt`;
  if (/^([A-Za-z]:|[\\/]|~)/.test(model) || model.replaceAll('\\', '/').split('/').includes('..')) fail(`--model must be relative to the project dir and stay inside it (got ${JSON.stringify(model)})`);
  const dir = path.resolve(dirArg);
  if (fs.existsSync(dir) && fs.readdirSync(dir).length) fail(`${dir} is not empty`);
  const released = releasedProfiles();
  const dev = ['base', 'project-core', TYPES[type].overlay].filter((n) => n && !released[n]?.length && fs.existsSync(path.join(REPO, 'src', 'profiles', n)));
  const profiles = profilesFor(type, { ...released, ...Object.fromEntries(dev.map((n) => [n, ['0.0.0']])) });
  fs.mkdirSync(dir, { recursive: true });
  const kit = o.kit || pathToFileURL(dev.length ? devKit(dev) : REPO).href;
  if (dev.length) out.log(`substrate: ${dev.join(', ')} not released yet; using a 0.0.0 snapshot of the working copy`);
  const r = spawnSync(process.execPath, [syncPath(), 'init', ...profiles, '--kit', kit, '--root', dir], { encoding: 'utf8' });
  if (r.status !== 0) fail(`sync.mjs init failed:\n${r.stdout}${r.stderr}`);
  // sync wrote .standards.json with kit = the default; point it at this kit so `sync` and `bump` follow the substrate
  const mf = path.join(dir, '.standards.json');
  const manifest = JSON.parse(fs.readFileSync(mf, 'utf8'));
  manifest.kit = o.kit || 'https://raw.githubusercontent.com/HelloHowAreYouHaveANiceDay/project-substrate/main';
  fs.writeFileSync(mf, `${JSON.stringify(manifest, null, 2)}\n`);
  for (const [rel, src] of skeletonFiles(dir, profiles)) {
    const dst = path.join(dir, ...rel.split('/'));
    if (fs.existsSync(dst) && rel !== 'AGENTS.md') continue;
    fs.mkdirSync(path.dirname(dst), { recursive: true });
    const buf = fs.readFileSync(src);
    fs.writeFileSync(dst, buf.includes(0) ? buf : Buffer.from(subst(buf.toString('utf8'), o.name)));
  }
  if (TYPES[type].standard) patchStandard(dir, TYPES[type].overlay, profiles[profiles.length - 1], o.size);
  const ag = path.join(dir, 'AGENTS.md');
  const agText = fs.readFileSync(ag, 'utf8');
  if (!agText.includes(AGENTS_LINE)) fs.writeFileSync(ag, `${agText.replace(/\s*$/, '')}\n\n${AGENTS_LINE}\n`);
  const pj = { name: o.name, model, ...(TYPES[type].standard ? { standard: 'model/standards/standard.json' } : {}), substrate: { profiles } };
  if (o.size) pj.substrate.size = o.size;
  fs.writeFileSync(path.join(dir, 'project.json'), `${JSON.stringify(pj, null, 2)}\n`);
  git(dir, ['init', '-q', '-b', 'main']);
  git(dir, ['add', '-A']);
  const ident = spawnSync('git', ['config', 'user.email'], { cwd: dir, encoding: 'utf8' }).stdout.trim()
    ? [] : ['-c', 'user.name=substrate', '-c', 'user.email=substrate@example.org'];
  git(dir, [...ident, 'commit', '-q', '-m', `chore: substrate new ${type} ${profiles[profiles.length - 1]}`]);
  out.log(`substrate: created ${dir} (${profiles.join(', ')})`);
  out.log('next: cd into it, run `node .standards/check.mjs`, then `bim project status`; read BRIEF.md and fill it in.');
  return 0;
}

// The skeleton's model/standards/standard.json is a template: pin it to the vendored overlay and the chosen sheet size.
function patchStandard(dir, overlay, profile, size) {
  const f = path.join(dir, 'model', 'standards', 'standard.json');
  if (!fs.existsSync(f)) return;
  const std = JSON.parse(fs.readFileSync(f, 'utf8'));
  std.profile = profile;
  const key = size || 'ansi-b';
  const lf = path.join(dir, '.standards', overlay, 'sheet', `layout-${key}.json`);
  if (fs.existsSync(lf)) {
    std.layout = key;
    std.sheet = { ...std.sheet, size_in: JSON.parse(fs.readFileSync(lf, 'utf8')).sheet.size_in };
  }
  fs.writeFileSync(f, `${JSON.stringify(std, null, 2)}
`);
}

export function planAdopt(dir, type, released = releasedProfiles()) {
  const profiles = profilesFor(type, released);
  // The files `new` would write come from the released kit's skeleton dirs.
  const adds = []; const conflicts = []; const moves = [];
  for (const [from, to] of MOVES) {
    if (fs.existsSync(path.join(dir, from)) && !fs.existsSync(path.join(dir, to))) moves.push({ from, to });
  }
  const files = new Map();
  for (const p of profiles) {
    const [n, v] = p.split('@');
    const sk = path.join(REPO, 'profiles', n, v, '.standards', n, 'skeleton');
    if (!fs.existsSync(sk)) continue;
    for (const f of walk(sk)) files.set(outName(f), path.join(sk, ...f.split('/')));
  }
  const replaces = [];
  for (const [rel, src] of [...files].sort(([a], [b]) => a.localeCompare(b))) {
    const dst = path.join(dir, ...rel.split('/'));
    if (moves.some((m) => rel === m.to || rel.startsWith(`${m.to}/`))) { adds.push(rel); continue; } // the moved dir will not hold it yet
    if (!fs.existsSync(dst)) { adds.push(rel); continue; }
    if (!fs.readFileSync(dst).equals(fs.readFileSync(src)) && !rel.endsWith('.gitkeep')) conflicts.push({ path: rel, reason: 'exists and differs from the skeleton; kept as is' });
  }
  const vendored = [];
  for (const p of profiles) {
    const [n, v] = p.split('@');
    const sums = path.join(REPO, 'profiles', n, v, 'SHA256SUMS');
    if (!fs.existsSync(sums)) continue;
    for (const line of fs.readFileSync(sums, 'utf8').split('\n')) {
      const m = /^[0-9a-f]{64} {2}(.+)$/.exec(line);
      if (!m || m[1].includes('/skeleton/')) continue;
      vendored.push(m[1]);
      if (fs.existsSync(path.join(dir, ...m[1].split('/')))) replaces.push(m[1]);
    }
  }
  return { ok: true, dryRun: true, type, profiles, moves, adds, replaces, vendored: vendored.length, conflicts };
}

export function cmdAdopt(argv, out = console) {
  const o = parseOpts(argv, ['type']);
  const [dirArg] = o.rest;
  if (!dirArg || !o.type) fail('usage: adopt <dir> --type <type> --dry-run [--json]');
  if (!o.flags.has('dry-run')) fail('adopt only plans: pass --dry-run (executing an adoption is out of scope, see docs)');
  const dir = path.resolve(dirArg);
  if (!fs.existsSync(dir)) fail(`${dir} does not exist`);
  const plan = planAdopt(dir, o.type);
  if (o.flags.has('json')) out.log(JSON.stringify(plan, null, 2));
  else {
    out.log(`adopt (dry run) ${dir} as ${o.type}: ${plan.profiles.join(', ')}`);
    for (const m of plan.moves) out.log(`  move     ${m.from} -> ${m.to}`);
    for (const a of plan.adds) out.log(`  add      ${a}`);
    for (const r of plan.replaces) out.log(`  replace  ${r}`);
    for (const c of plan.conflicts) out.log(`  conflict ${c.path}: ${c.reason}`);
    out.log(`  ${plan.vendored} locked files would be vendored by sync.mjs`);
  }
  return 0;
}

export function describe(repo = REPO) {
  const released = releasedProfiles(repo);
  return {
    name: 'project-substrate',
    commands: ['new', 'adopt --dry-run', 'describe'],
    types: Object.entries(TYPES).map(([type, t]) => ({ type, profiles: ['base', 'project-core', ...(t.overlay ? [t.overlay] : [])], released: ['base', 'project-core', ...(t.overlay ? [t.overlay] : [])].every((n) => released[n]?.length) })),
    profiles: released,
  };
}

function parseOpts(argv, valued) {
  const o = { rest: [], flags: new Set() };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith('--')) {
      const k = a.slice(2);
      if (valued.includes(k)) { if (i + 1 >= argv.length) fail(`--${k} needs a value`); o[k] = argv[++i]; } else o.flags.add(k);
    } else o.rest.push(a);
  }
  return o;
}

export async function main(argv) {
  const [cmd, ...rest] = argv;
  try {
    if (cmd === 'new') return await cmdNew(rest);
    if (cmd === 'adopt') return cmdAdopt(rest);
    if (cmd === 'describe') {
      const d = describe();
      if (rest.includes('--json') || argv.includes('--json')) console.log(JSON.stringify(d, null, 2));
      else { console.log('project-substrate'); for (const t of d.types) console.log(`  ${t.type}: ${t.profiles.join(' + ')}${t.released ? '' : ' (not released)'}`); }
      return 0;
    }
    fail('usage: substrate.mjs new <dir> --type <t> --name <NAME> | adopt <dir> --type <t> --dry-run | describe [--json]');
  } catch (e) {
    console.error(`substrate: ${e.message}`);
    return e.usage ? 1 : 2;
  }
  return 0;
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) main(process.argv.slice(2)).then((c) => { process.exitCode = c; });
