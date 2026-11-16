---
name: gates
description:
  Gates, architecture tests and the git flow in the repositories of the house. Run and
  extend tools/gates/check.py and odoo_tests.py, maintain ratchet baselines and
  allowlists, keep the gate inventory current, feature branch, pull request and merge,
  mandatory CI check. Use before every merge, after refactorings, for "gate", "verify",
  "ArchTest", "baseline", "allowlist", "CI red", "merge", "pull request".
---

# Gates and git flow

## Contract of the gate

- Two scripts, both Python. `tools/gates/check.py` runs the fast steps before every
  commit, all of them or the ones named, and continues after a red one.
  `tools/gates/odoo_tests.py` runs the Odoo tests once, on the final state of the branch
  before the pull request, and tests the addons that the diff against `oros/20.0`
  reaches. Exit **0** green (merge allowed), **1** red, **2** environment error.
- Every step prints its own output. The Odoo tests write the full log to
  `tools/gates/odoo-tests.log` and print a summary of what made them red.
- Report to `tools/gates/last-run.json` (gitignored) with steps, result, duration and
  commit.
- This repository uses no GitHub Actions. CI is the local gate, so there is no step
  outside these two scripts.
- Target stages: `build`, `format`, `test`, `arch`, `vuln`, `ui-class-origin`,
  `ui-acceptance`, `ui-demo-text`, `shared-consumption`, `agent-rules-current`. Missing
  stages are work packages, not silent omissions.
- Without a gate in the repository, `~/.claude/hooks/verify-default.ps1` (or the Codex
  copy) is the minimum gate.

## Ratchets

- Baselines under `tools/gates/baselines/` (architecture baseline, known
  vulnerabilities, allowlists) **may only shrink**, in the same commit as the fix.
- A new exception is an error, not configuration. The commit that empties an allowlist
  is the proof of the work.
- Every allowlist has a reduction task in the gate inventory
  (`tools/gates/INVENTORY.md`).

## New invariant

1. Write the test or gate stage, show it **red once** (deliberate violation), then
   green.
2. Record it in the inventory: file, invariant, allowlist.
3. If it is a principle of the house, propose it in the shared package instead of fixing
   it in one repository.

## Git flow

1. Branch `feature/*`, `fix/*` or `chore/*` in the main checkout. When others have open
   changes, stage only your own files one by one. In a Paperclip run the branch is
   `feature/<Ticket>` in the worktree Paperclip created (skill `paperclip`). Worktrees
   created by agents do not exist.
2. Small commits with a reason. Commit messages in English, the why instead of the what.
3. `python tools/gates/check.py` green, then after the merge of the newest default
   branch `python tools/gates/odoo_tests.py` green. Code review in a separate lane
   (oh-my-claudecode `review`, agent `code-reviewer`, `/code-review`, or the Codex
   review for Codex).
4. Push the branch and open a pull request on GitHub in the company GitHub organisation.
   The local gate is the CI and must be green.
5. Merge the pull request as a merge commit (`gh pr merge --merge --delete-branch`) only
   while both scripts are green on its newest commit, run by an agent. No squash merge,
   no rebase merge, no local merge into the default branch.
6. The environment variable that allows commits on `main` is set only with a stated
   reason (for example the empty root commit of a new repository).

## Report

Every message names which stages ran, which were red, the ratchet numbers before and
after, and what was not checked and why. A gate that did not run is "not checked", never
"green".
