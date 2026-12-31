import fs from 'node:fs';
import path from 'node:path';
import { verifyLock } from './verify-lock.mjs';
import { planManifest } from './plan-manifest.mjs';

/** Verify a canonical installation against independently trusted expectations offline. */
export function verifyInstalled(root, manifest, catalog, expected) {
  try {
    if (verifyLock(root, manifest, catalog, expected) !== true) throw new Error();
    const names = fs.readdirSync(root);
    if (!names.includes('.standards.json')
      || names.some((name) => name !== '.standards.json' && name.toLowerCase() === '.standards.json')) {
      throw new Error();
    }
    const file = path.join(root, '.standards.json');
    const stat = fs.lstatSync(file);
    if (!stat.isFile() || stat.nlink !== 1) throw new Error();
    const bytes = planManifest(null, manifest, catalog).after.bytes;
    if (stat.size !== bytes.length || !fs.readFileSync(file).equals(bytes)) throw new Error();
    return true;
  } catch {
    throw new Error('Unable to verify installation');
  }
}
