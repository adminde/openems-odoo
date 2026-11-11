# Development

## Prerequisites

- Git.
- Python 3.10 or newer from python.org with `pre-commit` and `manifestoo`
  (`python -m pip install --user pre-commit manifestoo`). Not the Python of the
  Microsoft Store: Windows redirects its writes under `%LOCALAPPDATA%`, so the gate
  skips it. Node is fetched by pre-commit itself for prettier and eslint.
- uv and Docker for the local Odoo test environment of the gate (see Gates).

Check out with LF line endings. With a global `core.autocrlf=true`, set it to `false` in
every checkout and check the tree out again (`git config --local core.autocrlf false`,
then `git checkout -- .` on a clean tree). Otherwise `mixed-line-ending` rewrites every
file and the OCA checks double the XML declaration.

## Series

The branch `18.0` holds the addon for Odoo 18.0, the branch `20.0` the one for Odoo
20.0. The gate and its test environment take the series from the version in
`openems/__manifest__.py`, so their code is the same on both branches. Only
`tools/gates/oca-addons.json` and the OCA template files differ.

## Gates

| Gate                          | What it checks                                                                                                 | When                              |
| ----------------------------- | -------------------------------------------------------------------------------------------------------------- | --------------------------------- |
| `pwsh tools/gates/verify.ps1` | Every stage below in one run, report in `tools/gates/last-run.json`                                            | Before every push and every merge |
| `pre-commit run --all-files`  | OCA module and `.po` checks, generated `requirements.txt`, ruff, pylint-odoo, prettier, eslint, whitespace, LF | Before every commit               |

After a merge of the newest `oros/<series>` the diff decides whether the gate runs
again, and a change to documentation, agent rules, comments or message texts alone runs
pre-commit instead (`AGENTS.md`, section Always).

`tools/gates/verify.ps1` hands over to `tools/gates/verify.py`
(`python tools/gates/verify.py` works the same). Exit 0 is green, 1 red, 2 an
environment error such as a missing tool. Its stages:

| Stage             | Checks                                                                                                                 |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `pre-commit`      | `pre-commit run --all-files`, and no file may be left untracked                                                        |
| `unreleased-deps` | `requirements.txt` and `test-requirements.txt` name no URL or path                                                     |
| `manifests`       | manifestoo (`python -m pip install --user manifestoo`): license compatibility and development status, Beta by default  |
| `odoo-tests`      | Install of the addons of this repository with `--test-enable` in a fresh database, log clean under `checklog-odoo.cfg` |

The stage `manifests` checks the addons of this repository against their dependencies.
It fetches the manifests of the Odoo core from the branch of the series and every source
of `tools/gates/oca-addons.json` at its pin into
`%LOCALAPPDATA%\oros-odoo\gate\openems-odoo` (`~/.cache/oros-odoo/gate/openems-odoo`
elsewhere). A dependency that is in none of them turns it red. Without network it checks
the addons of this repository alone and stands on not checked. Known findings would
stand in `tools/gates/baselines/manifests.txt`, which does not exist while there are
none. A line leaves the file in the commit that fixes it, and the stage turns red on a
new finding as well as on a fixed one that is still listed.

The stage `odoo-tests` needs the local Odoo test environment of the series, which
`python tools/gates/odoo_test_env.py` sets up and checks on a second run. It needs uv
and Docker, clones Odoo of the series into `%LOCALAPPDATA%\oros-odoo\odoo-<series>-test`
with a Python 3.12 venv beside it and pulls the PostgreSQL image. For 20.0 this is the
environment that oros-odoo sets up as well. The gate finds the environment there and
sets no variable in the user environment. `ODOO18_TEST_PYTHON` or `ODOO20_TEST_PYTHON`
and `ODOO18_TEST_ADDONS_PATH` or `ODOO20_TEST_ADDONS_PATH` point it to another one when
they are set. Without an environment the stage is not checked. For every run the stage
starts a PostgreSQL container on a free port of `127.0.0.1` with its data in memory and
removes it at the end, so no container, volume or database is left behind. Docker that
does not run is an environment error. The worktrees share the venv, and for 20.0 the
gate of oros-odoo shares it too, so the stage waits for the lock
`%LOCALAPPDATA%\oros-odoo\gate\odoo-tests.lock` and runs in one worktree at a time. Odoo
serves the HTTP tests on a free port, never on 8069. A run that was killed leaves its
container, filestore and lock behind, and the next run removes them.

A stage that is not checked is never green. The last line of the gate names it, for
example `GREEN (1 stage not checked: odoo-tests)`, and
`pwsh tools/gates/verify.ps1 -Strict` (or `--strict` for `verify.py`) turns it into red.

The git hook runs pre-commit only on the staged files, the gate runs it on all files. It
fails on every untracked file, so add new files to git or to `.gitignore` before.

`tools/gates/verify.ps1` green is the binding gate before a push and before a merge. A
red `18.0` or `20.0` is fixed first. GitHub Actions are not used. A change reaches a
series branch only through a pull request, merged as a merge commit while the gate of
its newest commit is green.

## Tests

Tests use `odoo.tests` (`TransactionCase`, `HttpCase`, `new_test_user`). Users of a test
get their groups explicitly, and classes that create users set `_test_user_groups = ()`
where the base class would add its own.

The stage `odoo-tests` installs the dependencies of the addon from the Odoo core and the
pins of `tools/gates/oca-addons.json` into a fresh database, then the addon with
`--test-enable`, so every gate run runs all its tests. It drops the database and its
filestore afterwards. The stage fails on a failed install or test and on every
`WARNING`, `ERROR` or `CRITICAL` line of the log that `checklog-odoo.cfg` does not
ignore, so a test that expects a warning captures it with `assertLogs`. A full run takes
several minutes, run the gate in the background while you wait.

The addon has no Hoot tests. A new one would have no run that checks it. A tour needs
`web_tour` among the dependencies of the addon. No run starts the OpenEMS backend.

## Translations

The addon has `i18n/openems.pot` and `i18n/de.po`. After a change of labels, help texts,
selection values or messages, export the terms of the addon from a running instance with
German installed (Settings, Translations, Export Translation, format PO, the addon) and
merge them into both files. The OCA check `oca-checks-po` validates the files. There is
no `en.po`.

## Agent guidance

`AGENTS.md` holds the rules for coding agents in this repository and imports the
development standard of `.agents/rules.md`, `CLAUDE.md` points to it. The skills live in
`.agents/skills/` and are mirrored as an identical copy in `.claude/skills/`. Change
both in the same commit, the pre-commit hook `agent-skills-mirror` fails when they
differ.
