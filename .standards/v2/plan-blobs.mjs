import { createHash } from 'node:crypto';

function inventory(entries) {
  if (!Array.isArray(entries)) throw new Error();
  const files = new Map();
  for (let i = 0; i < entries.length; i++) {
    if (!Object.hasOwn(entries, i)) throw new Error();
    const entry = entries[i];
    if (entry === null || typeof entry !== 'object' ||
        ![Object.prototype, null].includes(Object.getPrototypeOf(entry))) throw new Error();
    const keys = Object.keys(entry);
    if (keys.length !== 3 || !['path', 'mode', 'bytes'].every((key) => keys.includes(key))) {
      throw new Error();
    }
    const { path, mode, bytes } = entry;
    if (typeof path !== 'string' || path.length === 0 ||
        /[^A-Za-z0-9._/\-]/.test(path) ||
        path.split('/').some((part) => !part || part === '.' || part === '..' ||
          part.toLowerCase() === '.git') ||
        (mode !== '100644' && mode !== '100755') || !Buffer.isBuffer(bytes) ||
        files.has(path)) throw new Error();
    const oid = createHash('sha1').update(`blob ${bytes.length}\0`, 'ascii')
      .update(bytes).digest('hex');
    files.set(path, { mode, oid });
  }
  for (const path of files.keys()) {
    let slash = path.indexOf('/');
    while (slash !== -1) {
      if (files.has(path.slice(0, slash))) throw new Error();
      slash = path.indexOf('/', slash + 1);
    }
  }
  return files;
}

// Inventories are supplied independently; no candidate tree is consulted.
export function planBlobs(before, after) {
  try {
    const oldFiles = inventory(before);
    const newFiles = inventory(after);
    const result = [];
    const paths = [...new Set([...oldFiles.keys(), ...newFiles.keys()])].sort();
    for (const path of paths) {
      const oldFile = oldFiles.get(path) ?? null;
      const newFile = newFiles.get(path) ?? null;
      if (oldFile?.mode === newFile?.mode && oldFile?.oid === newFile?.oid) continue;
      result.push({ path, before: oldFile, after: newFile });
    }
    return result;
  } catch {
    throw new Error('Unable to plan blobs');
  }
}
