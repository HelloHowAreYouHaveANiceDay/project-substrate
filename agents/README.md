# agents/

**TL;DR:** The agent rule fragments live inside the profiles, so they vendor into a project with the kit. A project's `AGENTS.md` lists the fragments it includes; each fragment is plain markdown that any coding agent can read. `CLAUDE.md` in a project is a shim that points at `AGENTS.md`.

| Fragment | Shipped by | Covers |
|---|---|---|
| `AGENTS.project.md` | `project-core` | The BRIEF wins, reference is immutable, one fact one source, pin the Revit instance, scripts as files with `exec --timeout 300`, dry run first, save and `warning list` before stopping, one LOG line per run, run the gate, no private data in shared places |
| `AGENTS.revit-safety.md` | `project-core` | Never touch an instance you did not launch, scratch-only smoke tests, sha256 backups, roll back first, save then check then quit, dialogs, read-only inputs |
| `AGENTS.ec-model.md` | `ec-model` | Existing-conditions rules: sources and conflicts, prototype then copy, orientation flags, area criteria |
| `AGENTS.design-project.md` | `design-project` | Design-job rules: options, markup rounds, standards plan |

After `node substrate.mjs new`, a project has them under `.standards/<profile>/agents/`. Edit the project's `AGENTS.md`, never the vendored fragment; re-sync to update.

Skills (procedures) are under `skills/<name>/SKILL.md` in this repo, in the agentskills.io format. Agents with a skills directory can load them from a clone; others can read them as plain markdown. Fragments hold rules that always apply; skills hold procedures loaded when the task calls for them.
