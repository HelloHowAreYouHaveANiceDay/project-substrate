// Command phase ported verbatim from base 1.0.1; Node built-ins only.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawnSync } from 'node:child_process';

const sha256 = (buf) => crypto.createHash('sha256').update(buf).digest('hex');
const posix = (p) => p.split(path.sep).join('/');

function cacheDir() {
  if (process.env.STANDARDS_CACHE) return process.env.STANDARDS_CACHE;
  if (process.platform === 'win32') return path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), 'AppData', 'Local'), 'standards', 'cache');
  return path.join(process.env.XDG_CACHE_HOME || path.join(os.homedir(), '.cache'), 'standards');
}

function sh(cmd, args, opts = {}) {
  const r = spawnSync(cmd, args, { encoding: 'utf8', maxBuffer: 256 * 1024 * 1024, windowsHide: true, ...opts });
  return { code: r.error ? -1 : r.status, out: (r.stdout || '') + (r.stderr || ''), stdout: r.stdout || '', error: r.error };
}

// Build a Go tool for the HOST (GOOS/GOARCH of the job may target another OS), cached per module@version.
function installGoTool(root, install) {
  const host = sh('go', ['env', 'GOHOSTOS', 'GOHOSTARCH'], { cwd: root });
  if (host.code !== 0) return { error: `go env failed: ${host.out.trim() || host.error}` };
  const [goos, goarch] = host.stdout.trim().split(/\s+/);
  const dir = path.join(cacheDir(), 'go-tools', install.go.replace(/[^A-Za-z0-9.@-]+/g, '_'), `${goos}-${goarch}`);
  const bin = path.join(dir, install.bin + (goos === 'windows' ? '.exe' : ''));
  if (fs.existsSync(bin)) return { bin };
  fs.mkdirSync(dir, { recursive: true });
  console.log(`standards: installing ${install.go} for ${goos}/${goarch} into ${dir}`);
  // GOTOOLCHAIN auto: the tool's go.mod may need a newer Go than the follower's (e.g. go 1.23 repos).
  const tc = process.env.GOTOOLCHAIN;
  const env = { ...process.env, GOOS: goos, GOARCH: goarch, GOBIN: dir, GOFLAGS: '', GOTOOLCHAIN: !tc || tc === 'local' ? 'auto' : tc };
  const r = sh('go', ['install', install.go], { cwd: os.tmpdir(), env, stdio: ['ignore', 'pipe', 'pipe'] });
  if (r.code !== 0 || !fs.existsSync(bin)) return { error: `go install ${install.go} failed:\n${r.out}` };
  return { bin };
}

// `--new-from-merge-base=origin/main` needs origin/main and enough history to find the merge base.
function ensureRef(root, ref) {
  const [remote, ...rest] = ref.split('/');
  const branch = rest.join('/');
  const has = sh('git', ['rev-parse', '--verify', '--quiet', `refs/remotes/${ref}`], { cwd: root }).code === 0;
  const shallow = sh('git', ['rev-parse', '--is-shallow-repository'], { cwd: root }).stdout.trim() === 'true';
  if (has && !shallow) return null;
  const args = ['fetch', '--no-tags', ...(shallow ? ['--unshallow'] : []), remote, `+refs/heads/${branch}:refs/remotes/${ref}`];
  console.log(`standards: ${ref} ${has ? 'is shallow' : 'missing'} -> git fetch --no-tags ${shallow ? '--unshallow ' : ''}${remote} ${branch}`);
  const r = sh('git', args, { cwd: root });
  return r.code === 0 ? null : `git ${args.join(' ')} failed: ${r.out.trim()}`;
}

// .go files of every package dir `go list ./...` reports (skips testdata/, vendor/, _dirs), repo-relative.
function goFiles(root) {
  const r = sh('go', ['list', '-e', '-f', '{{.Dir}}', './...'], { cwd: root });
  if (r.code !== 0) return { error: `go list failed: ${r.out.trim()}` };
  const files = [];
  for (const dir of new Set(r.stdout.split(/\r?\n/).filter(Boolean))) {
    if (!fs.existsSync(dir)) continue;
    for (const f of fs.readdirSync(dir).sort()) {
      if (f.endsWith('.go') && fs.statSync(path.join(dir, f)).isFile()) files.push(posix(path.relative(root, path.join(dir, f))));
    }
  }
  return { files };
}

// A tool cache private to this checkout: <git dir>/standards-cache/<id>. golangci-lint keys its package cache by
// module path + file content but stores absolute file paths in the cached findings, so a cache shared between two
// checkouts of the same code (self-hosted runner workspaces, worktrees, `path:` checkouts, a fresh clone) hands
// back the other checkout's paths and `--new-from-merge-base` silently drops the finding. Always overrides the env.
function checkoutCache(root, id) {
  const g = sh('git', ['rev-parse', '--absolute-git-dir'], { cwd: root });
  const base = g.code === 0 && g.stdout.trim()
    ? path.resolve(g.stdout.trim(), 'standards-cache')
    : path.join(cacheDir(), 'checkouts', sha256(path.resolve(root)).slice(0, 16));
  const dir = path.join(base, id.replace(/[^A-Za-z0-9.-]+/g, '_'));
  fs.mkdirSync(dir, { recursive: true });
  return dir;
}

export function runCommand(root, profile, cmd) {
  const tag = `${profile}/${cmd.tool || cmd.id}`;
  const failures = [];
  const fail = (what) => failures.push(`standards: FAIL [${tag}] ${what}`);
  console.log(`standards: [${tag}] ${cmd.run.join(' ')}`);
  let bin = null;
  if (cmd.install && cmd.install.go) {
    const t = installGoTool(root, cmd.install);
    if (t.error) { fail(t.error); return failures; }
    bin = t.bin;
  }
  if (cmd.needsRef) {
    const err = ensureRef(root, cmd.needsRef);
    if (err) { fail(err); return failures; }
  }
  const env = { ...process.env };
  if (cmd.checkoutCacheEnv) env[cmd.checkoutCacheEnv] = checkoutCache(root, cmd.id);
  const argv = [];
  for (const a of cmd.run) {
    if (a === '{bin}') argv.push(bin);
    else if (a === '{goFiles}') {
      const g = goFiles(root);
      if (g.error) { fail(g.error); return failures; }
      if (g.files.length === 0) { console.log(`standards: [${tag}] no .go files -- skipped`); return failures; }
      argv.push(...g.files);
    } else argv.push(a);
  }
  // Long file lists: chunk to stay under Windows' command-line limit.
  const fixed = argv.slice(0, cmd.run.indexOf('{goFiles}') >= 0 ? cmd.run.indexOf('{goFiles}') : argv.length);
  const varying = argv.slice(fixed.length);
  const chunks = [];
  if (varying.length === 0) chunks.push(fixed);
  for (let i = 0; i < varying.length; i += 200) chunks.push([...fixed, ...varying.slice(i, i + 200)]);
  for (const a of chunks) {
    const r = sh(a[0], a.slice(1), { cwd: root, env, stdio: ['ignore', 'pipe', 'pipe'] });
    if (r.out) process.stdout.write(r.out.endsWith('\n') ? r.out : `${r.out}\n`);
    if (r.error) { fail(`could not start ${a[0]}: ${r.error.code || r.error.message}`); continue; }
    if (r.code !== 0) fail(`exit ${r.code} (findings above name file:line)`);
    else if (cmd.failOnOutput) {
      for (const line of r.out.split(/\r?\n/).map((l) => l.trim()).filter(Boolean)) {
        const rel = path.isAbsolute(line) ? posix(path.relative(root, line)) : posix(line);
        fail((cmd.outputLine || '{line}: reported').replaceAll('{line}', rel));
      }
    }
  }
  return failures;
}

