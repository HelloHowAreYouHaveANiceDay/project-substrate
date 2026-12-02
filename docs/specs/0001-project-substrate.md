---
id: 0001
title: project-substrate kit
status: draft
version: v1
---

# project-substrate kit

## TL;DR
- Public, Apache-2.0 repo laid out as a standards-format kit (`profiles/<name>/<x.y.z>/`).
- Profiles planned: `project-core`, `ec-model`, `design-project`.
- Projects vendor it with the standards repo's `sync.mjs --kit`; no new vendoring machinery.
- A CI privacy gate keeps every project's data out of this public repo.
- This spec is a stub; the kit layout lands in slice X1.

## What you need to decide now
(none)

## Decided
- D1: the repo is named `project-substrate` and is public under Apache-2.0.
- D2: CI is builder-ci (`ci/suites.json`); the repo has no GitHub Actions workflows.

## Acceptance criteria
- AC1 [must] WHEN CI runs THE SYSTEM SHALL fail on any project data (names, addresses, host paths, internal IPs, tokens) in tracked files.
- AC2 [nice] WHEN a project runs `sync.mjs init --kit` against this repo THE SYSTEM SHALL vendor the named profiles.

## Build order (hints -- the slicing worker defines the scopes)
| # | Slice hint | ACs | Done when |
|---|------------|-----|-----------|
| X0 | Repo, standards, builder-ci | AC1 | onboarding PR merged |
| X1 | Kit layout, `project-core`, privacy gate | AC1, AC2 | `project-core@1.0.0` released |

## Risks / Out
- Out: project data of any kind.
