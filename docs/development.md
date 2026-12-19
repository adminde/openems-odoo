# Development

## Prerequisites

- Git.
- Python 3.10 or newer from python.org with `pre-commit` and `manifestoo`
  (`python -m pip install --user pre-commit manifestoo`). Not the Python of the
  Microsoft Store: Windows redirects its writes under `%LOCALAPPDATA%`, so the gate
  refuses it. Node is fetched by pre-commit itself for prettier and eslint.
- uv and Docker for the local Odoo test environment of the gate (see Gates).

Check out with LF line endings. With a global `core.autocrlf=true`, set it to `false` in
every checkout and check the tree out again (`git config --local core.autocrlf false`,
then `git checkout -- .` on a clean tree). Otherwise `mixed-line-ending` rewrites every
file and the OCA checks double the XML declaration.

## Gates

| Gate                               | What it checks                                            | When                                 |
| ---------------------------------- | --------------------------------------------------------- | ------------------------------------ |
| `pre-commit`                       | The staged files, run by the git hook                     | Every commit                         |
| `python tools/gates/check.py`      | The steps below on all files, a few minutes               | Before every commit                  |
| `python tools/gates/odoo_tests.py` | Install and tests of the addon when the change reaches it | Once, on the final state before a PR |

Both exit 0 green, 1 red, 2 environment error such as a missing tool. Both write their
result to `tools/gates/last-run.json` with the commit they ran on. They need Python 3.10
or newer from python.org. Windows redirects the writes of the Python of the Microsoft
Store under `%LOCALAPPDATA%`, so both refuse it. When it comes first on PATH, run them
with the launcher, for example `py tools/gates/check.py`.

`check.py` runs every step, also after a red one, and prints the output of each step
directly. `python tools/gates/check.py manifests` runs a single step.

| Step         | Checks                                                                                                            |
| ------------ | ----------------------------------------------------------------------------------------------------------------- |
| `pre-commit` | `pre-commit run --all-files`, and no file may be left untracked                                                   |
| `manifests`  | No URL or path in the requirements, and manifestoo: license compatibility and development status, Beta by default |

The step `manifests` checks the addons of this repository against their dependencies
(`python -m pip install --user manifestoo`). It fetches the manifests of the Odoo core
from the branch `20.0` and every source of `tools/gates/oca-addons.json` at its pin into
`%LOCALAPPDATA%\odoo-20.0\gate\openems-odoo` (`~/.cache/odoo-20.0/gate/openems-odoo`
elsewhere). A dependency that is in none of them turns it red. Without network it checks
the addons of this repository alone and stands on not checked. Known findings would
stand in `tools/gates/baselines/manifests.txt`, which does not exist while there are
none. A line leaves the file in the commit that fixes it, and the step turns red on a
new finding as well as on a fixed one that is still listed.

`odoo_tests.py` needs the local Odoo 20.0 test environment, which
`python tools/gates/odoo_test_env.py` sets up and checks on a second run. It needs uv
and Docker, clones Odoo 20.0 into `%LOCALAPPDATA%\odoo-20.0\odoo-20.0-test` with a
Python 3.12 venv beside it and pulls the PostgreSQL image. This is the environment that
the other Odoo 20.0 repositories set up as well. The gate finds the environment there
and sets no variable in the user environment. `ODOO20_TEST_PYTHON` and
`ODOO20_TEST_ADDONS_PATH` point it to another one when they are set. Without an
environment the tests are not checked, which is never green. For every run it starts a
PostgreSQL container on a free port of `127.0.0.1` with its data in memory and removes
it at the end, so no container, volume or database is left behind. Docker that does not
run is an environment error. The worktrees and the gates of the other Odoo 20.0
repositories share the venv, so the tests wait for the lock
`%LOCALAPPDATA%\odoo-20.0\gate\odoo-tests.lock` and run in one worktree at a time. Odoo
serves the HTTP tests on a free port, never on 8069. A run that was killed leaves its
container, filestore and lock behind, and the next run removes them.

A step that is not checked is never green. The last line names it, for example
`GREEN (not checked: manifests)`.

The git hook runs pre-commit only on the staged files, `check.py` runs it on all files.
It fails on every untracked file, so add new files to git or to `.gitignore` before.

`check.py` green before every commit and `odoo_tests.py` green once on the final state
of the branch, after the newest `<fork>/20.0` is merged, are the binding gate. A red
`20.0` is fixed first. GitHub Actions are not used. Between the two a code review in a
separate lane reads the diff, so that its fixes come before the one run of the Odoo
tests (`AGENTS.md`, section Always). A change reaches `20.0` only through a pull
request, merged as a merge commit while both are green on its newest commit and after
that review. An upstream branch cut from `<upstream>/18.0` has no gate. Its change is
checked on the integration branch (`AGENTS.md`, section Branches).

## Tests

Tests use `odoo.tests` (`TransactionCase`, `HttpCase`, `new_test_user`). Users of a test
get their groups explicitly, and classes that create users set `_test_user_groups = ()`
where the base class would add its own.

### In the gate

`odoo_tests.py` installs the dependencies of the addon from the Odoo core and the pins
of `tools/gates/oca-addons.json` into a fresh database, then the addon with
`--test-enable`, and drops the database and its filestore afterwards. Whether it tests
follows from `git diff <fork>/20.0...HEAD`:

| Changed                                                                | Tested    |
| ---------------------------------------------------------------------- | --------- |
| Only files outside the addon, such as documentation                    | Nothing   |
| The addon `openems`                                                    | `openems` |
| Requirements, `checklog-odoo.cfg`, `tools/gates/` with the pins of OCA | `openems` |

The first lines of a run name the addons and the reason. Without options it runs only on
the final state: a clean working tree that contains the newest `<fork>/20.0`. The gate
takes it from the upstream of the local branch `20.0`, or from the remote that
`ODOO_GATE_REMOTE` names. `--addons openems` tests on any state while developing.

The full output of Odoo goes to `tools/gates/odoo-tests.log`, and the summary at the end
lists what made the run red:

- a failed install or a failed test outside `tools/gates/baselines/odoo-tests.txt`, with
  its traceback,
- every `ERROR` or `CRITICAL` line,
- every `WARNING` of this repository: logged by the addon, raised from its files or
  logged by Odoo while it installs the addon.

Warnings of the dependencies, logged by their addons or by Odoo while it installs them,
are listed with their count and stay green. `checklog-odoo.cfg` ignores lines
altogether. A test that expects a warning captures it with `assertLogs`.

`tools/gates/baselines/odoo-tests.txt` would hold tests that fail on `20.0` as well, one
per line as `<addon> <Class.method>`. It does not exist while there are none. A known
failure stays green. A listed test that passes turns the run red until its line is
removed, in the commit that fixes it.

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
