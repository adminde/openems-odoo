---
name: odoo-tests
description:
  Run and judge the gate and the tests of openems-odoo. Covers tools/gates/check.py and
  odoo_tests.py, the local Odoo 20.0 test environment and what no run checks (Hoot
  tests), and the order of gate and review before a pull request. Use before every push
  and merge, for "test", "tests", "gate", "verify", "review", "pull request", "merge",
  "tour", "Hoot", "checklog", "pre-commit failed".
---

# Gate and tests

Read first: `docs/development.md`, sections Gates and Tests. GitHub Actions are never
used.

## The gate

Two scripts, both Python 3.10 or newer from python.org, both with exit 0 green, 1 red, 2
environment error. They need `pre-commit` and `manifestoo`
(`python -m pip install --user pre-commit manifestoo`).

`python tools/gates/check.py` runs before every commit, a few minutes. It runs every
step, also after a red one, or only the steps named
(`python tools/gates/check.py manifests`).

| Step         | Fails on                                                                                                                                                                                      |
| ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `pre-commit` | any hook on all files, and any file that git does not know                                                                                                                                    |
| `manifests`  | a URL or path in the requirements, a license or development status conflict not in `tools/gates/baselines/manifests.txt`, a fixed one still listed there, or a dependency in no pinned source |

`manifests` fetches the manifests of the Odoo 20.0 core and every source of
`tools/gates/oca-addons.json` at its pin. Without network it stands on not checked.

`python tools/gates/odoo_tests.py` runs once, on the final state of the branch:
everything committed and the newest `<fork>/20.0` merged. It refuses any other state.
From the diff against `<fork>/20.0` it tests nothing (only files outside the addon) or
`openems` (the addon, the requirements, `checklog-odoo.cfg` or `tools/gates/` changed).
Its first lines name the addons and the reason. It takes several minutes, so start it in
the background. While developing, `--addons openems` tests on any state.

It needs the local test environment that `python tools/gates/odoo_test_env.py` sets up
(`docs/development.md`, section Gates) and a running Docker. Without them the tests are
not checked, which is never green. It starts a PostgreSQL container labelled
`openems-odoo.gate` for the run and removes it at the end, so afterwards
`docker ps -a --filter label=openems-odoo.gate` is empty.

Both report to `tools/gates/last-run.json` with the commit. Report every step that is
not checked.

## Before the pull request

The order stands in `AGENTS.md`, section Always. It keeps the long gate to one run.

1. Commit everything and merge the newest `<fork>/20.0`.
2. `python tools/gates/check.py` green on that commit. A change that touches only
   documentation, agent rules, comments or message texts runs pre-commit instead, plus
   `python tools/gates/check.py manifests` when it touches `tools/gates/`.
3. A code review in a separate lane reads the diff against `<fork>/20.0` and reports
   each finding on its own (`AGENTS.md`). Fix its findings and run `check.py` green
   again. Green gates are not enough for the merge without this review.
4. Start `python tools/gates/odoo_tests.py` in the background. Never run it on an
   intermediate state, and never again for the same state.
5. When it is red, read its summary and, when that is not enough,
   `tools/gates/odoo-tests.log`. Red are failed tests outside
   `tools/gates/baselines/odoo-tests.txt`, every `ERROR` or `CRITICAL` line and every
   warning of this repository. Warnings of the dependencies are listed and stay green. A
   test that expects a warning captures it with `assertLogs`.
6. A test that fails on unchanged `20.0` as well goes into the baseline, with the
   operator's OK, as `<addon> <Class.method>`. A listed test that passes again turns the
   run red until its line is removed.

## What no run checks

- **Hoot tests.** The addon has none yet. A new JavaScript test stays unchecked until it
  runs in an Odoo instance. A tour needs `web_tour` in the dependencies of the addon.
- **Newer forks.** The gate installs the sources at their pins. Before pushing a change
  that relies on a newer fork, raise the pin in `tools/gates/oca-addons.json`.
- **The OpenEMS backend.** No run starts it. A change of what it reads or writes needs a
  test against a running backend.
- **The upstream branch.** A branch cut from `<upstream>/18.0` has no gate. Its change
  is checked on the integration branch `<branch>-20.0`.

## New invariant

Write the test or the gate step, show it red once with a deliberate violation, then
green. Say both results in the report.

## When the gate is red

1. Run the step that failed on its own: `python tools/gates/check.py <step>`, or for the
   tests `python tools/gates/odoo_tests.py --addons openems` while fixing.
2. Fix it, commit, and run `odoo_tests.py` without options once more on the new final
   state.

A red `20.0` is fixed before anything else is merged. A branch whose gate is red is not
merged.

## Reporting

Say which steps ran and which were not checked, which addons the tests covered and why,
and the commit. "Hoot tests unchecked" is a required line when the change touches
JavaScript. The pull request adds the result of the review, and screenshots when the
change touches the user interface.
