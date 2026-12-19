---
name: dev-standard
description:
  Entry point for all work in this repository. Settles the kind of work, checks what
  exists, names the branch and the gate, and names the skill of the field (odoo-addon,
  odoo-tests). Use as soon as code, structure, build or gate is touched.
---

# Development standard

The rules stand in `AGENTS.md` of the repository and the development standard in
`.agents/rules.md`. This skill turns them into the questions to answer before the first
write and the checks before work counts as done.

## Before the first write

Answer these questions in the first status message. No code without these answers.

1. **What kind of work is it?** A change of the addon `openems` (skill `odoo-addon`), or
   a gate or test (skill `odoo-tests`). Load the matching skill.
2. **Does it exist already?** Search this repository first, then the Odoo 20.0 core and
   the pinned sources of `tools/gates/oca-addons.json`. Extend what you find.
3. **Where does it belong?** The addon `openems`, a fork of an OCA repository (never
   changed here) or `tools/gates/`.
4. **Which gate proves it?** `tools/gates/check.py` and `tools/gates/odoo_tests.py`. If
   no step covers the new invariant, the gate is part of the work.
5. **Branch?** Nobody works on `20.0` directly. A change that applies to the code of
   `<upstream>/18.0` starts on `feature/<name>` or `fix/<name>` from `<upstream>/18.0`
   and reaches the fork through an integration branch `<branch>-20.0` from
   `<fork>/20.0`. A change that builds only on code of the fork starts on
   `feature/<name>`, `fix/<name>` or `chore/<name>` from `<fork>/20.0` (`AGENTS.md`,
   section Branches). Work in a worktree of the main checkout when other sessions share
   it, never in a clone. When others have open changes, stage only your own files one by
   one.
6. **Process?** Work runs in sessions of Claude Code and Codex. Delegated tasks name the
   skill of the field and the rules that apply.

## Principles

| No. | Principle                                                                 | Where        |
| --- | ------------------------------------------------------------------------- | ------------ |
| G1  | The addon follows Odoo 20.0, every term is translated                     | `odoo-addon` |
| G2  | OCA code changes only in its fork, the pin is raised here                 | `odoo-addon` |
| G3  | Gates as code, baselines only shrink                                      | `odoo-tests` |
| G4  | A change is done when the gate is green and every unchecked step named    | `odoo-tests` |
| G5  | Every pull request gets a code review in a separate lane before its merge | `AGENTS.md`  |
| G6  | Claude and Codex follow the same rules in `AGENTS.md`                     | this skill   |

## Closing every piece of work

- The gate ran and its result is stated with every step. Red findings are never hidden.
- The review in a separate lane read the diff against `<fork>/20.0` before the Odoo
  tests ran, and its findings are fixed, answered or named as left open.
- Every change to the user interface is shown with screenshots in the summary and in the
  pull request.
- The branch is merged or left open with a reason that waits for the operator. Nothing
  uncommitted is left behind.
- Everything the work created is cleaned up as `AGENTS.md` says.
