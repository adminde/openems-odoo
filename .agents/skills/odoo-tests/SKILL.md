---
name: odoo-tests
description:
  Run and judge the gate and the tests of openems-odoo. Covers tools/gates/verify.ps1
  with its stages, the local Odoo test environment of the series of the branch and what
  no run checks (Hoot tests). Use before every push, for "test", "tests", "gate",
  "verify", "tour", "Hoot", "checklog", "pre-commit failed".
---

# Gate and tests

Read first: `docs/development.md`, sections Gates and Tests. GitHub Actions are never
used.

## The gate

`pwsh tools/gates/verify.ps1` with a Python 3.10 or newer from python.org. Exit 0 green,
1 red, 2 environment error. It needs `pre-commit` and `manifestoo`
(`python -m pip install --user pre-commit manifestoo`). The Odoo series comes from the
version in `openems/__manifest__.py`, so the same gate checks `18.0` and `20.0`.

| Stage             | Fails on                                                                                                                                                   |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `pre-commit`      | any hook on all files, and any file that git does not know                                                                                                 |
| `unreleased-deps` | a URL or path in `requirements.txt` or `test-requirements.txt`                                                                                             |
| `manifests`       | a license or development status conflict not in `tools/gates/baselines/manifests.txt`, a fixed one still listed there, or a dependency in no pinned source |
| `odoo-tests`      | a failed install or test, or a warning in the log outside `checklog-odoo.cfg`                                                                              |

The report lands in `tools/gates/last-run.json`. `manifests` fetches the manifests of
the Odoo core and every source of `tools/gates/oca-addons.json` at its pin, without
network it stands on not checked. `odoo-tests` needs the local test environment of the
series, which `python tools/gates/odoo_test_env.py` sets up (`docs/development.md`,
section Gates), and a running Docker. Without them it is not checked. It starts a
PostgreSQL container labelled `openems-odoo.gate` for the run and removes it at the end,
so after a gate run `docker ps -a --filter label=openems-odoo.gate` is empty. A stage
that is not checked is never green: the last line names it, for example
`GREEN (1 stage not checked: odoo-tests)`, and `-Strict` makes the gate red. Report
every stage that is not checked.

## Before every push

1. `pwsh tools/gates/verify.ps1` exits 0. Name every stage that is not checked. A run
   with `odoo-tests` takes several minutes, start it in the background. A change that
   touches only documentation, agent rules, comments or message texts runs pre-commit
   instead, plus the stages `unreleased-deps` and `manifests` on their own when it
   touches `tools/gates/` (commands under When the gate is red).
2. When `odoo-tests` is red, read its findings: every failed test and every `WARNING` or
   `ERROR` line outside `checklog-odoo.cfg`. A test that expects a warning captures it
   with `assertLogs`.

## What no run checks

- **Hoot tests.** The addon has none yet. A new JavaScript test stays unchecked until it
  runs in an Odoo instance. A tour needs `web_tour` in the dependencies of the addon.
- **Newer forks.** The gate installs the sources at their pins. Before pushing a change
  that relies on a newer fork, raise the pin in `tools/gates/oca-addons.json`.
- **The OpenEMS backend.** No run starts it. A change of what it reads or writes needs a
  test against a running backend.

## When the gate is red

1. Run the stage that failed on its own: `pre-commit run --all-files`, or
   `python -c "import sys; sys.path.insert(0, 'tools/gates'); import verify; verify.stage_manifests()"`
   (`stage_odoo_tests` likewise).
2. Fix it on a branch and run the full gate again.

A red `18.0` or `20.0` is fixed before anything else is merged into it. A branch whose
gate is red is not merged.

## Reporting

Say which stages ran and which were not checked. "Hoot tests unchecked" is a required
line when the change touches JavaScript.
