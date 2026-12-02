import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SKILLS = path.join(REPO, 'skills');
const EXPECTED = ['bim-project-setup', 'site-research', 'ec-model-build', 'revit-via-bim', 'sheet-set-qa', 'slice-workflow', 'reference-intake'];

// Words that mark a fleet-internal source leaking into a portable skill.
// Whole-word, case-insensitive. Host paths are covered by privacy.mjs.
const LEAK = /\b(tot|haus|hermes|kanban|slack|libo|pyline|delegate_task|sonnet|opus|fable)\b|\bH:[\\/]/i;

function frontmatter(text) {
  const m = /^---\r?\n([\s\S]*?)\r?\n---\r?\n/.exec(text);
  if (!m) return null;
  const fm = {};
  for (const line of m[1].split(/\r?\n/)) {
    const kv = /^([A-Za-z_-]+):\s*(.*)$/.exec(line);
    if (kv) fm[kv[1]] = kv[2].replace(/^"(.*)"$/, '$1').replace(/^'(.*)'$/, '$1');
  }
  return fm;
}

const dirs = fs.existsSync(SKILLS) ? fs.readdirSync(SKILLS, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name).sort() : [];

test('skills/ holds exactly the seven expected skills', () => {
  assert.deepEqual(dirs, [...EXPECTED].sort());
});

for (const name of EXPECTED) {
  test(`skill ${name}: agentskills frontmatter`, () => {
    const file = path.join(SKILLS, name, 'SKILL.md');
    assert.ok(fs.existsSync(file), `${file} missing`);
    const text = fs.readFileSync(file, 'utf8');
    const fm = frontmatter(text);
    assert.ok(fm, 'no frontmatter');
    assert.equal(fm.name, name);
    assert.match(fm.description ?? '', /^Use when /);
    assert.ok(fm.description.length <= 60, `description is ${fm.description.length} chars`);
    assert.ok(/^# /m.test(text.replace(/^---[\s\S]*?---/, '')), 'no H1');
    assert.ok(/TL;DR/.test(text), 'no TL;DR line');
  });
}

test('skills/ carry no fleet-internal words or host paths', () => {
  const hits = [];
  const walk = (d) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      if (e.isDirectory()) walk(p);
      else fs.readFileSync(p, 'utf8').split(/\r?\n/).forEach((l, i) => { if (LEAK.test(l)) hits.push(`${path.relative(REPO, p)}:${i + 1}: ${l.trim().slice(0, 80)}`); });
    }
  };
  if (fs.existsSync(SKILLS)) walk(SKILLS);
  assert.deepEqual(hits, []);
});

test('relative links inside skills resolve', () => {
  const bad = [];
  for (const name of dirs) {
    const walk = (d) => {
      for (const e of fs.readdirSync(d, { withFileTypes: true })) {
        const p = path.join(d, e.name);
        if (e.isDirectory()) { walk(p); continue; }
        if (!p.endsWith('.md')) continue;
        for (const m of fs.readFileSync(p, 'utf8').matchAll(/\]\((?!https?:|#|mailto:)([^)#]+)\)/g)) {
          if (!fs.existsSync(path.resolve(path.dirname(p), m[1]))) bad.push(`${path.relative(REPO, p)} -> ${m[1]}`);
        }
      }
    };
    walk(path.join(SKILLS, name));
  }
  assert.deepEqual(bad, []);
});

test('agents/README.md lists every fragment shipped by the profiles', () => {
  const readme = path.join(REPO, 'agents', 'README.md');
  assert.ok(fs.existsSync(readme), 'agents/README.md missing');
  const text = fs.readFileSync(readme, 'utf8');
  assert.match(text, /TL;DR/);
  for (const f of ['AGENTS.project.md', 'AGENTS.revit-safety.md', 'AGENTS.ec-model.md', 'AGENTS.design-project.md']) assert.ok(text.includes(f), `README does not mention ${f}`);
});
