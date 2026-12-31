const isObject = (value) => value !== null && typeof value === 'object' && !Array.isArray(value);
const managedPath = /^\.standards\/[A-Za-z0-9_.-]+(?:\/[A-Za-z0-9_.-]+)*(?![\s\S])/;
const digest = /^[0-9a-f]{64}(?![\s\S])/;

const rootOwners = Object.freeze({
  '.editorconfig': 'base',
  '.gitattributes': 'base',
  '.clang-format': 'c-base',
  '.prettierrc.json': 'typescript',
  '.golangci.yml': 'go',
});

/** Validate resolved ownership and return only explicitly selected root files. */
export function declaredRootPaths(paths) {
  if (!isObject(paths)) throw new Error('Invalid input: path map required');
  validatePaths(Object.keys(paths));
  return Object.keys(paths).filter((path) => {
    if (!Object.hasOwn(rootOwners, path)) return false;
    if (paths[path] !== rootOwners[path]) throw new Error('Invalid root owner');
    return true;
  });
}

function validatePaths(paths) {
  const folded = new Set();
  for (const path of paths) {
    if (typeof path !== 'string' || (!managedPath.test(path) && !Object.hasOwn(rootOwners, path))
      || path.split('/').some((segment) => segment.endsWith('.'))) {
      throw new Error('Invalid path');
    }
    const lower = path.toLowerCase();
    if (lower === '.standards/lock.json' || lower.startsWith('.standards/lock.json/')) {
      throw new Error('Invalid path: reserved lock');
    }
    if (folded.has(lower)) throw new Error('Collision/duplicate path');
    folded.add(lower);
  }
  for (const path of folded) {
    const segments = path.split('/');
    segments.pop();
    while (segments.length > 1) {
      if (folded.has(segments.join('/'))) throw new Error('Collision/duplicate path');
      segments.pop();
    }
  }
}

function inventory(entries) {
  if (!Array.isArray(entries)) throw new Error('Invalid input: inventory array required');
  for (const entry of entries) {
    if (!isObject(entry) || Object.keys(entry).length !== 3
      || !['path', 'type', 'sha256'].every((key) => Object.hasOwn(entry, key))
      || entry.type !== 'file' || typeof entry.sha256 !== 'string' || !digest.test(entry.sha256)) {
      throw new Error('Invalid entry');
    }
  }
  validatePaths(entries.map((entry) => entry.path));
  return new Map(entries.map((entry) => [entry.path, entry.sha256]));
}

/** Compare managed file inventories against resolved ownership, without I/O or mutation. */
export function verifyInventory(paths, expected, observed) {
  if (!isObject(paths) || Object.keys(paths).length === 0) {
    throw new Error('Invalid input: nonempty path map required');
  }
  const keys = Object.keys(paths);
  declaredRootPaths(paths);
  const wanted = inventory(expected);
  const actual = inventory(observed);
  for (const files of [wanted, actual]) {
    if (files.size !== keys.length || keys.some((path) => !files.has(path))) {
      throw new Error('File-set mismatch');
    }
  }
  for (const path of keys) {
    if (wanted.get(path) !== actual.get(path)) throw new Error('Digest mismatch');
  }
  return true;
}
