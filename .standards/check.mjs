import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';

let phase;
try {
  const { verifyInstalled } = await import('./v2/verify-installed.mjs');
  const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
  const { manifest, catalog, expected } = JSON.parse(
    fs.readFileSync(new URL('../ci/standards-inputs.json', import.meta.url), 'utf8'),
  );
  if (verifyInstalled(root, manifest, catalog, expected) !== true) throw new Error();
  const child = spawnSync(process.execPath, ['.standards/ci-local/ci.mjs', 'check-manifest'], {
    cwd: root,
    shell: false,
    stdio: 'ignore',
  });
  if (child.error || child.signal || child.status !== 0) throw new Error();
  const { runCommand } = await import('./v2/profile-commands.mjs');
  const profiles = [];
  for (const file of expected.files) {
    const match = /^\.standards\/([^/]+)\/check\.json$/.exec(file.path);
    if (!match || match[1] === 'v2') continue;
    const fragment = JSON.parse(fs.readFileSync(path.join(root, file.path), 'utf8'));
    if (!fragment || typeof fragment !== 'object' || Array.isArray(fragment)
      || (fragment.commands !== undefined && !Array.isArray(fragment.commands))
      || (fragment.generate !== undefined && !Array.isArray(fragment.generate))) throw new Error();
    profiles.push({ name: match[1], fragment });
  }
  phase = { root, expected, profiles, runCommand };
} catch {
  console.error('portable check failed');
  process.exitCode = 1;
}

if (phase) {
  const { root, expected, profiles, runCommand } = phase;
  const failures = [];
  const declared = new Set(expected.files.map((file) => file.path));
  const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');
  // Header format ported from base 1.0.1 overlayStamp; compare sha only.
  const overlayStamp = (text) => {
    const m = /^# overlay: (\S+) (?:sha256:([0-9a-f]{64})|none)$/m.exec(text);
    return m ? { path: m[1], sha: m[2] || null } : null;
  };
  for (const { fragment } of profiles) {
    for (const g of fragment.generate || []) {
      if (!g.overlay) continue;
      const target = path.join(root, g.to);
      if (!declared.has(g.to) || !fs.existsSync(target) || !fs.lstatSync(target).isFile()) {
        failures.push(`standards: FAIL [generated] ${g.to}: missing`);
        continue;
      }
      const stamp = overlayStamp(fs.readFileSync(target, 'utf8'));
      const overlay = path.join(root, g.overlay);
      const now = fs.existsSync(overlay) ? sha256(fs.readFileSync(overlay)) : null;
      if (!stamp || stamp.sha !== now) failures.push(
        `standards: FAIL [generated] ${g.overlay}: changed since ${g.to} was generated -- re-run sync to regenerate ${g.to}`,
      );
    }
  }
  for (const { name, fragment } of profiles) {
    for (const cmd of fragment.commands || []) failures.push(...runCommand(root, name, cmd));
  }
  for (const failure of failures) console.log(failure);
  console.log(failures.length ? `standards: ${failures.length} failure(s)` : 'standards: OK');
  process.exitCode = failures.length ? 1 : 0;
}
