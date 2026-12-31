import { planBlobs } from './plan-blobs.mjs';
import { resolve } from './resolve.mjs';

/** Plan canonical explicit selections against an independently supplied baseline. */
export function planManifest(before, manifest, catalog) {
  try {
    if (before !== null && before.path !== '.standards.json') throw new Error();
    const resolved = resolve(manifest, catalog);
    const components = Object.fromEntries(Object.keys(manifest.components).sort().map((name) => {
      const choice = manifest.components[name];
      return [name, Object.fromEntries([
        ['version', choice.version],
        ...Object.keys(choice).filter((key) => key !== 'version').sort()
          .map((key) => [key, choice[key]]),
      ])];
    }));
    const after = {
      path: '.standards.json',
      mode: before === null ? '100644' : before.mode,
      bytes: Buffer.from(`${JSON.stringify({ schema: manifest.schema, components }, null, 2)}\n`, 'utf8'),
    };
    const plan = planBlobs(before === null ? [] : [before], [after]);
    return { resolved, after, plan };
  } catch {
    throw new Error('Unable to plan manifest');
  }
}
