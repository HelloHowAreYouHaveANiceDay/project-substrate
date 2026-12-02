#!/usr/bin/env node
// Privacy gate for the public project-substrate repo (SUBSTRATE.md section 5). Zero dependencies.
//
//   node scripts/privacy.mjs [--root <dir>] [--denylist <file>] [--require-denylist] [--no-git] [--json]
//
// Scans every tracked file (git ls-files; --no-git walks the directory instead). Binary files are scanned through
// string extraction (ASCII and UTF-16LE runs), so a path baked into an .rte or .rfa is found too.
//   1. public patterns (below): host paths, private IPs, token shapes, emails, APNs, street addresses, Slack ids
//   2. private denylist: names of projects, people, orgs and hosts. Never stored in the repo (a public list would
//      leak what it guards): --denylist <file>, else the SUBSTRATE_DENYLIST env var (newline-separated).
//      Matching is case-insensitive. Hits report the entry NUMBER, never the word.
//   3. allowlist: privacy-allow.txt, lines `<path-glob>:<pattern-id>:<reason>`; a line without a reason is an error.
// Exit 0 clean, 1 on any hit or a bad allowlist, 2 on usage. Without a denylist the gate prints `denylist: skipped`
// (and fails under --require-denylist, which CI uses on main).
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const PATTERNS = [
  { id: 'win-path', re: /\b[A-Za-z]:[\\/]/ },
  { id: 'unc-path', re: /\\\\[A-Za-z0-9._-]+\\[A-Za-z0-9$._-]+/ },
  { id: 'mac-home', re: /(?<![A-Za-z:])\/Users\/[A-Za-z0-9._-]+/ },
  { id: 'ipv4-private', re: /\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3})\b/ },
  { id: 'token-github', re: /\bgh[pousr]_[A-Za-z0-9]{36,}\b/ },
  { id: 'token-sk', re: /\bsk-[A-Za-z0-9_-]{20,}/ },
  { id: 'token-slack', re: /\bxox[bap]-[A-Za-z0-9-]{10,}/ },
  { id: 'token-aws', re: /\bAKIA[0-9A-Z]{16}\b/ },
  { id: 'token-jwt', re: /\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}/ },
  { id: 'email', re: /[A-Za-z0-9._%+-]+@(?!example\.(?:com|org)\b)[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}/ },
  { id: 'apn', re: /\b\d{3}-\d{3}-\d{3}(?:-\d{3})?\b/ },
  { id: 'street-address', re: /\b\d+ [A-Z][a-z]+ (?:St|Ave|Rd|Dr|Cir|Ln|Blvd|Way)\b/ },
  { id: 'slack-id', re: /\bU0[A-Z0-9]{8,}\b/ },
];

const SELF_SKIP = new Set(['.git']);

export function parseAllowlist(text) {
  const rules = []; const errors = [];
  text.split(/\r?\n/).forEach((raw, i) => {
    const line = raw.trim();
    if (!line || line.startsWith('#')) return;
    const m = /^([^:]+):([a-z0-9-]+|\*):(.+)$/.exec(line);
    if (!m || !m[3].trim()) { errors.push(`privacy-allow.txt:${i + 1}: need <path-glob>:<pattern-id>:<reason>`); return; }
    const glob = m[1].trim();
    const re = new RegExp(`^${glob.split('*').map((s) => s.replace(/[.+?^${}()|[\]\\]/g, '\\$&')).join('.*')}$`);
    rules.push({ glob, re, id: m[2], reason: m[3].trim() });
  });
  return { rules, errors };
}

export function allowed(rules, file, id) {
  return rules.some((r) => r.re.test(file) && (r.id === '*' || r.id === id));
}

// Printable runs of >= 6 chars, ASCII and UTF-16LE: what `strings` and `strings -el` would show.
export function extractStrings(buf) {
  const out = [];
  let cur = '';
  for (const b of buf) {
    if (b >= 32 && b < 127) cur += String.fromCharCode(b);
    else { if (cur.length >= 6) out.push(cur); cur = ''; }
  }
  if (cur.length >= 6) out.push(cur);
  cur = '';
  for (let i = 0; i + 1 < buf.length; i += 2) {
    const b = buf[i];
    if (buf[i + 1] === 0 && b >= 32 && b < 127) cur += String.fromCharCode(b);
    else { if (cur.length >= 6) out.push(cur); cur = ''; }
  }
  if (cur.length >= 6) out.push(cur);
  return out;
}

const isBinary = (buf) => buf.subarray(0, 8000).includes(0);

export function scanText(text, denylist) {
  const hits = [];
  text.split(/\r?\n/).forEach((line, i) => {
    for (const p of PATTERNS) if (p.re.test(line)) hits.push({ line: i + 1, id: p.id });
    if (denylist.length) {
      const low = line.toLowerCase();
      denylist.forEach((w, k) => { if (low.includes(w)) hits.push({ line: i + 1, id: `denylist#${k + 1}` }); });
    }
  });
  return hits;
}

export function listFiles(root, useGit) {
  if (useGit) {
    try {
      const out = execFileSync('git', ['-C', root, 'ls-files', '-z'], { encoding: 'utf8', maxBuffer: 1 << 28 });
      return out.split('\0').filter(Boolean);
    } catch { /* fall through to a directory walk */ }
  }
  const files = [];
  const walk = (rel) => {
    for (const e of fs.readdirSync(path.join(root, rel), { withFileTypes: true })) {
      if (SELF_SKIP.has(e.name) || e.name === 'node_modules') continue;
      const r = rel ? `${rel}/${e.name}` : e.name;
      if (e.isDirectory()) walk(r); else files.push(r);
    }
  };
  walk('');
  return files;
}

export function loadDenylist(file, env = process.env) {
  let text = '';
  if (file) text = fs.readFileSync(file, 'utf8');
  else if (env.SUBSTRATE_DENYLIST) text = env.SUBSTRATE_DENYLIST;
  return text.split(/\r?\n/).map((s) => s.trim().toLowerCase()).filter((s) => s && !s.startsWith('#'));
}

export function scan({ root, denylist = [], useGit = true }) {
  const al = fs.existsSync(path.join(root, 'privacy-allow.txt'))
    ? parseAllowlist(fs.readFileSync(path.join(root, 'privacy-allow.txt'), 'utf8')) : { rules: [], errors: [] };
  const hits = []; let scanned = 0;
  for (const f of listFiles(root, useGit)) {
    const abs = path.join(root, ...f.split('/'));
    if (!fs.existsSync(abs) || !fs.statSync(abs).isFile()) continue;
    const buf = fs.readFileSync(abs);
    scanned++;
    const found = [];
    if (isBinary(buf)) {
      extractStrings(buf).forEach((s, i) => { for (const h of scanText(s, denylist)) found.push({ line: `str${i + 1}`, id: h.id }); });
    } else {
      found.push(...scanText(buf.toString('utf8'), denylist));
    }
    // a path itself may name a project
    const low = f.toLowerCase();
    denylist.forEach((w, k) => { if (low.includes(w)) found.push({ line: 'path', id: `denylist#${k + 1}` }); });
    for (const h of found) if (!allowed(al.rules, f, h.id)) hits.push({ file: f, ...h });
  }
  return { hits, scanned, allowErrors: al.errors, allowRules: al.rules.length };
}

function main(argv) {
  const args = [...argv];
  const opt = (n) => { const i = args.indexOf(n); return i >= 0 ? args.splice(i, 2)[1] : undefined; };
  const flag = (n) => { const i = args.indexOf(n); if (i >= 0) args.splice(i, 1); return i >= 0; };
  const root = path.resolve(opt('--root') || path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..'));
  const dfile = opt('--denylist');
  const requireDeny = flag('--require-denylist');
  const useGit = !flag('--no-git');
  const json = flag('--json');
  if (args.length) { console.error(`privacy: unknown argument ${args[0]}`); return 2; }
  let denylist;
  try { denylist = loadDenylist(dfile); } catch (e) { console.error(`privacy: cannot read denylist: ${e.message}`); return 2; }
  const { hits, scanned, allowErrors, allowRules } = scan({ root, denylist, useGit });
  const denyNote = denylist.length ? `denylist: ${denylist.length} entries` : 'denylist: skipped';
  const missingDeny = requireDeny && !denylist.length;
  if (json) {
    console.log(JSON.stringify({ ok: !hits.length && !allowErrors.length && !missingDeny, scanned, denylist: denylist.length, hits, errors: allowErrors }));
  } else {
    for (const e of allowErrors) console.log(`privacy: ${e}`);
    for (const h of hits) console.log(`privacy: ${h.file}:${h.line}: ${h.id}`);
    if (missingDeny) console.log('privacy: --require-denylist set but no denylist given (SUBSTRATE_DENYLIST / --denylist)');
    console.log(`privacy: ${scanned} files, ${hits.length} hit(s), ${allowRules} allowlist rule(s), ${denyNote}`);
  }
  return hits.length || allowErrors.length || missingDeny ? 1 : 0;
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) process.exitCode = main(process.argv.slice(2));
