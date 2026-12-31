import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';

import { declaredRootPaths } from './inventory.mjs';

const failure = 'Unable to collect inventory';
const validName = (name) => /^[A-Za-z0-9_.-]+(?![\s\S])/.test(name) && !name.endsWith('.');

/** Collect an offline managed subtree from a stable checkout with trusted ancestors. */
export function collectInventory(root, selection) {
  try {
    const roots = selection === undefined ? [] : declaredRootPaths(selection);
    if (typeof root !== 'string' || root.includes('\0') || !path.isAbsolute(root)
      || path.normalize(root) !== root
      || (root !== path.parse(root).root && root.endsWith(path.sep))) throw new Error();
    if (!fs.lstatSync(root).isDirectory()) throw new Error();
    const rootNames = fs.readdirSync(root);
    if (!rootNames.includes('.standards')
      || rootNames.some((name) => name !== '.standards' && name.toLowerCase() === '.standards')) {
      throw new Error();
    }
    const managed = path.join(root, '.standards');
    if (!fs.lstatSync(managed).isDirectory()) throw new Error();
    const files = [];
    for (const name of roots) {
      if (!rootNames.includes(name)
        || rootNames.some((sibling) => sibling !== name && sibling.toLowerCase() === name)) throw new Error();
      const absolute = path.join(root, name);
      const stat = fs.lstatSync(absolute);
      if (!stat.isFile() || stat.nlink !== 1) throw new Error();
      files.push({ absolute, path: name });
    }
    function visit(directory, relative, top = false) {
      const names = fs.readdirSync(directory);
      const folded = new Set();
      // Validate the entire sibling namespace before inspecting its entries.
      for (const name of names) {
        const lower = name.toLowerCase();
        if (!validName(name) || folded.has(lower)
          || (top && lower === 'lock.json' && name !== 'lock.json')) throw new Error();
        folded.add(lower);
      }
      if (top && !names.includes('lock.json')) throw new Error();
      for (const name of names) {
        const absolute = path.join(directory, name);
        const repoPath = `${relative}/${name}`;
        const stat = fs.lstatSync(absolute);
        if (top && name === 'lock.json') {
          if (!stat.isFile() || stat.nlink !== 1) throw new Error();
        } else if (stat.isDirectory()) {
          visit(absolute, repoPath);
        } else if (stat.isFile() && stat.nlink === 1) {
          files.push({ absolute, path: repoPath });
        } else {
          throw new Error();
        }
      }
    }
    visit(managed, '.standards', true);
    files.sort((a, b) => a.path < b.path ? -1 : a.path > b.path ? 1 : 0);
    return files.map((file) => ({
      path: file.path,
      type: 'file',
      sha256: createHash('sha256').update(fs.readFileSync(file.absolute)).digest('hex'),
    }));
  } catch {
    throw new Error(failure);
  }
}
