const isObject = (value) => value !== null && typeof value === 'object' && !Array.isArray(value);
const exactVersion = (value) => typeof value === 'string' && /^[0-9]+\.[0-9]+\.[0-9]+(?![\s\S])/.test(value);
const componentName = /^[a-z][a-z0-9-]*(?![\s\S])/;
const optionName = /^[A-Za-z]+(?![\s\S])/;

/** Resolve an explicit v2 selection against a trusted fixture catalog, without I/O. */
export function resolve(manifest, catalog) {
  if (!isObject(manifest)) throw new Error('Malformed manifest object');
  if (Object.keys(manifest).some((key) => key !== 'schema' && key !== 'components')) {
    throw new Error('Unknown manifest field');
  }
  if (!Object.hasOwn(manifest, 'schema') || manifest.schema !== 2) throw new Error('Invalid schema');
  if (!Object.hasOwn(manifest, 'components') || !isObject(manifest.components)) {
    throw new Error('Malformed components object');
  }
  const explicit = manifest.components;
  if (!Object.hasOwn(explicit, 'base')) throw new Error('Explicit base required');
  const selected = new Map();
  const releases = new Map();

  function select(name, choice) {
    if (!componentName.test(name) || !Object.hasOwn(catalog, name)) throw new Error(`Unknown component: ${name}`);
    if (!isObject(choice)) throw new Error(`Malformed component: ${name}`);
    if (!Object.hasOwn(choice, 'version') || !exactVersion(choice.version)) throw new Error(`Invalid version: ${name}`);
    if (!Object.hasOwn(catalog[name].versions, choice.version)) throw new Error(`Unsupported version: ${name}`);
    const release = catalog[name].versions[choice.version];
    for (const key of Object.keys(choice)) {
      if (key === 'version') continue;
      if (!optionName.test(key) || !Object.hasOwn(release.options, key)) throw new Error(`Unknown option: ${name}.${key}`);
      if (!release.options[key].includes(choice[key])) throw new Error(`Invalid option: ${name}.${key}`);
    }
    const options = Object.keys(release.options).sort().map((key) => [
      key, Object.hasOwn(choice, key) ? choice[key] : release.options[key][0],
    ]);
    selected.set(name, Object.fromEntries([['version', choice.version], ...options]));
    releases.set(name, release);
  }

  for (const name of Object.keys(explicit).sort()) select(name, explicit[name]);
  const visiting = new Set();
  const visited = new Set();
  function visit(name) {
    if (visiting.has(name)) throw new Error(`Dependency cycle: ${name}`);
    if (visited.has(name)) return;
    visiting.add(name);
    for (const dependency of Object.keys(releases.get(name).requires).sort()) {
      if (!Object.hasOwn(catalog, dependency)) throw new Error(`Unknown requirement: ${dependency}`);
      if (!selected.has(dependency)) select(dependency, { version: catalog[dependency].default });
      if (!releases.get(name).requires[dependency].includes(selected.get(dependency).version)) {
        throw new Error(`Incompatible requirement: ${name} requires ${dependency}`);
      }
      visit(dependency);
    }
    visiting.delete(name);
    visited.add(name);
  }
  for (const name of Object.keys(explicit).sort()) visit(name);

  const names = [...selected.keys()].sort();
  const paths = new Map();
  const folded = new Map();
  for (const name of names) {
    const release = releases.get(name);
    for (const conflict of release.conflicts) {
      if (selected.has(conflict)) throw new Error(`Component conflict: ${name} and ${conflict}`);
    }
    for (const path of release.paths) {
      const lower = path.toLowerCase();
      if (folded.has(lower)) throw new Error(`Path collision: ${path}`);
      folded.set(lower, path);
      paths.set(path, name);
    }
  }
  for (const [lower, path] of folded) {
    const segments = lower.split('/');
    segments.pop();
    while (segments.length) {
      if (folded.has(segments.join('/'))) throw new Error(`Path collision: ${path}`);
      segments.pop();
    }
  }
  return {
    components: Object.fromEntries(names.map((name) => [name, selected.get(name)])),
    added: names.filter((name) => !Object.hasOwn(explicit, name)),
    paths: Object.fromEntries([...paths.keys()].sort().map((path) => [path, paths.get(path)])),
  };
}
