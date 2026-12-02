---
name: slice-workflow
description: "Use when planning work as reviewed, serial slices."
---

# Slice workflow (brief, slices, RED, log, dogfood, review)

**TL;DR:** One BRIEF that wins, work cut into small serial slices each with owned paths, a failing test first, an acceptance line and a log entry. Design decisions are made once, by the planner, and written into every slice that depends on them. Tool-agnostic: it works with any task board, issue tracker or a plain folder of markdown.

## Files (templates in `.standards/project-core/templates/`)
- `BUILD-BRIEF.md`: decisions taken, environment facts, rules every slice follows. It wins over a slice body, a plan and a spec. Owner answers received after planning are appended here before the slice that needs them is started.
- `SLICE-CARD.md`: the card shape (below).
- `LOG.md`: one line per run: slice id, what ran, counts, result. The last line is the precondition for the next slice ("S3 done").
- `DOGFOOD.md`: friction in the tooling and standards, one row each, with a proposed fix. It feeds the issues and releases of the substrate.
- `REVIEW.md`: QA outcome per slice and per set.

## Slice card shape
1. **Title and parent.** A slice whose parent is not merged or logged done stops with "parent not done" instead of guessing.
2. **Owned paths.** The files the slice may touch. Anything else is out of bounds; discovered work becomes a new card.
3. **Steps.** Short, numbered. The plan file carries detail, not the card, so a plan fix reaches every queued slice.
4. **RED.** The failing test or check, run and its output kept, committed before the fix.
5. **Accept.** Observable conditions: the check is green, the gate is clean, the artifact exists at this path.
6. **Log.** Append "S<n> done" only when the acceptance holds.

## Planning pass
1. Draft the design (what, why, non-goals). Keep a list of decide-now items, each with a recommendation.
2. Get independent reviews (at least two different reviewers or models) and fold findings in. Record which were taken and why.
3. Run a simplify pass (what can be dropped or reused) and a pressure pass (how does this fail in public, at scale, on a second project).
4. Cut into serial lanes per repository, with release and pin slices at the ends. Serial where one resource (a Revit instance, a lockfile) is shared.
5. Decisions that two slices could each make are made once, in the BRIEF, and copied into both cards.

## Running slices
- Read the BRIEF first, then the slice.
- Commit the failing test, then the fix. Open a change request with the failing output in its body. Land only on a green gate.
- Commit early and push; uncommitted work does not survive a restart.
- Read-only inputs stay read-only; copy from them.
- A corrections message sent to a running slice is usually not seen. Put it in the BRIEF and in the next unstarted card.
- A defect list that arrives after the next slice began becomes a dedicated fix slice linked ahead of the rest.
- Look at rendered output yourself (contact sheets, page images); do not rely on a slice's own claim.
- **Run-card environment (unattended runs):** `execute_code`, heredocs and `xargs` are blocked, so write a script file and run it. Long lidar/imagery fetches need `BIM_DRIVER_TIMEOUT_SECS=3600` until the pinned bim raises the 300 s default. Check tool preconditions as `"name": "<arg>"` in the JSON of `bim <verb> --help` (never grep for `--<flag>`). Render scanned PDFs at zoom 3 or more to read them.

## Review and handoff
A finished slice states: the change request link and head commit, tests run, deviations, and anything unverified. A reviewer approves that exact head. Releases need an explicit recorded go in the BRIEF; without it the slice reports "ready to tag <version> at <commit>".

## Pitfalls
- A done parent that only completed partially can promote its children early: gate dependents on a merged change request, not on a status.
- Do not scope-creep. Follow-up work is a new slice citing the same plan.
- Never put project data into a public repo's plan or log.
