---
name: dev-standard
description:
  Entry point for all work in this repository. Settles the kind of work, checks what
  exists, names the branch and the gate, and names the skill of the field (odoo-addon,
  odoo-tests, gates, paperclip). Use as soon as code, structure, build or gate is
  touched.
---

# Development standard

The rules stand in `AGENTS.md` of the repository and the development standard in
`.agents/rules.md`. This skill turns them into the questions to answer before the first
write and the checks before work counts as done.

## Before the first write

Answer these questions in the first status message. No code without these answers.

1. **What kind of work is it?** A change of the addon `openems`, or a gate or test. Load
   the matching skill from the table below.
2. **Does it exist already?** Search this repository first, then the Odoo core of the
   series of the branch and the pinned sources of `tools/gates/oca-addons.json`. Extend
   what you find.
3. **Where does it belong?** The addon `openems`, a fork of an OCA repository (never
   changed here) or `tools/gates/`.
4. **Which gate proves it?** `tools/gates/verify.ps1`. If no stage covers the new
   invariant, the gate is part of the work.
5. **Branch?** Nobody works on `18.0` or `20.0` directly. A change that applies to the
   code of `origin/18.0` starts on `feature/<name>` or `fix/<name>` from `origin/18.0`
   and reaches each series through an integration branch `<branch>-18.0` or
   `<branch>-20.0` from `oros/<series>`. A change that builds only on code of the fork
   starts from `oros/<series>` (`AGENTS.md`, section Branches). Work in a worktree of
   your own when other sessions share the checkout. When others have open changes, stage
   only your own files one by one.
6. **Process?** This repository has no Paperclip project at present, so work runs in
   interactive sessions. When it gets one, work that runs without the operator is
   steered through Paperclip (skill `paperclip`). In Claude Code it runs with
   oh-my-claudecode. Delegated tasks name the skill of the field and the rules that
   apply.

## Principles

| No. | Principle                                                                                | Skill                        |
| --- | ---------------------------------------------------------------------------------------- | ---------------------------- |
| G1  | The addon follows the Odoo series of its branch, every term is translated                | `odoo-addon`                 |
| G2  | OCA code changes only in its fork, the pin is raised here                                | `odoo-addon`                 |
| G3  | Gates as code, one entry point, baselines only shrink                                    | `gates`, `odoo-tests`        |
| G4  | A change is done when `tools/gates/verify.ps1` is green and every unchecked stage named  | `odoo-tests`                 |
| G5  | No demo or roadmap content in production                                                 | `demo-vs-production-honesty` |
| G6  | Claude and Codex follow the same rules in `AGENTS.md`                                    | this skill                   |
| G7  | Once there is a Paperclip project: ticket, worktree, review in a separate lane, approval | `paperclip`                  |

## Closing every piece of work

- The gate ran and its result is stated with every stage. Red findings are never hidden.
- The branch is merged or left open with a reason. Nothing uncommitted is left behind.
- Everything the work created is cleaned up: worktree, merged branches locally and on
  `oros`, containers, volumes, filestores and build output (`AGENTS.md`, rule Clean up).
