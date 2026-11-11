# openems-odoo

The Odoo addon `openems`, which makes Odoo the metadata provider of the OpenEMS backend:
devices (edges) with their API keys, users and roles, the registration of users and the
setup protocol. The OpenEMS backend reads and writes its data through XML-RPC and reads
the table `openems_device` directly.

Two series live side by side, each on its own branch: `18.0` for Odoo 18.0 with its OCA
dependencies `partner_firstname` and `web_m2x_options`, and `20.0` for Odoo 20.0, which
`oros-energy/oros-odoo` pins and deploys. The default branch on GitHub is `18.0`. The
remote `oros` is `oros-energy/openems-odoo`, where all work goes. `origin` is the
upstream `OpenEMS/odoo-openems` and `adminde` a personal fork, never push to either.

| Read                                       | When                                    |
| ------------------------------------------ | --------------------------------------- |
| [README.md](README.md)                     | What the addon offers, local setup      |
| [.agents/rules.md](.agents/rules.md)       | Development standard for agents, always |
| [docs/development.md](docs/development.md) | Setup, gate, tests, translations        |

Skills in `.agents/skills/`: `odoo-addon` and `odoo-tests` for this repository, the
others for the development standard in [.agents/rules.md](.agents/rules.md).

### Commands

```bash
pwsh tools/gates/verify.ps1          # the gate: pre-commit, unreleased deps, manifests, odoo-tests
python tools/gates/odoo_test_env.py  # the Odoo test environment of the series of the branch
```

The gate takes the Odoo series from the version in `openems/__manifest__.py`, so the
same code checks both branches. The stage `odoo-tests` needs the local test environment
of that series (`docs/development.md`, section Gates). It takes several minutes, run the
gate in the background.

### Branches

`18.0` and `20.0` contain `origin/18.0` in full. Every fix and feature of the addon
stays open to a pull request on `OpenEMS/odoo-openems`, so it starts from upstream
whenever the code it changes exists there.

- A change that applies to the code of `origin/18.0` starts on `fix/<name>` or
  `feature/<name>`, cut from `origin/18.0`. This upstream branch holds only that change
  and its tests, in the code style of upstream and with its terms in `openems/i18n`. It
  never merges `oros/<series>` or any other code of the fork. Once an integration branch
  has merged it, its commits are never rebased or squashed, so that upstream and the
  fork receive the same commits.
- One integration branch per series brings the change into the fork: `fix/<name>-18.0`
  cut from `oros/18.0` and `fix/<name>-20.0` cut from `oros/20.0`, each merging the
  upstream branch. The integration branch resolves the conflicts with the code of the
  fork, ports the change to its series, raises the manifest version with the migration
  script and runs the gate, since upstream has neither the versions of the fork nor the
  gate.
- A change that builds only on code of the fork, such as the brands, the port to Odoo
  20.0, the gate, the agent rules or the documentation, starts on `feature/<name>`,
  `fix/<name>` or `chore/<name>` cut from `oros/<series>`.
- The upstream branch is pushed to `oros` and stays there until upstream has merged or
  declined it. Upstream takes pull requests only from a fork on GitHub, and
  `oros-energy/openems-odoo` is not one, so offering the branch upstream is up to the
  operator.

### Always

- Write everything in English: code, labels, comments, tests, logs, scripts, docs,
  commits, branches. German exists only in `openems/i18n/de.po` and in the German mail
  texts and setup protocol values that come from upstream.
- Translate every new or changed term in `openems/i18n/openems.pot` and
  `openems/i18n/de.po` in the same change.
- Raise the manifest version with every change that users notice in any way, and always
  with a migration script, on the branch that goes into `18.0` or `20.0`.
- Check every framework call that is new to the code against the source of the series of
  the branch on `raw.githubusercontent.com/odoo/odoo/<series>`.
- Run `tools/gates/verify.ps1` before every push. A change is done only when
  `tools/gates/verify.ps1` is green. GitHub Actions are never used. A change that
  touches only documentation, agent rules, comments or message texts runs pre-commit
  instead, plus the stages `unreleased-deps` and `manifests` on their own when it
  touches `tools/gates/`.
- Say which checks ran and which were not checked, Hoot tests above all.
- Start each piece of work on the branch the section Branches names, and bring it into
  `18.0` or `20.0` only through a pull request on `oros-energy/openems-odoo`, never by a
  local merge into the series branch or a push to it. Before the pull request, merge the
  newest `oros/<series>` into the branch the pull request comes from, since other
  sessions merge in between. After that merge, judge from the diff whether the gate has
  to run again before running it. It runs again when the commits from `oros/<series>` or
  the resolution of a conflict touch an addon of the branch or one of its dependencies,
  the pins in `tools/gates/oca-addons.json`, the requirements or the gate itself. When
  they touch only other addons or only documentation, the last green gate of the branch
  counts. The description of the pull request states the result per stage, the commit
  the gate ran on and, when it was not run again, why. A pull request is merged as a
  merge commit (`gh pr merge --merge --delete-branch`) and only while that gate is
  green, run by an agent, since there is no CI. Use a worktree of your own when other
  sessions share the checkout, and never touch their uncommitted changes.
- Clean up as soon as the work is done, at the latest right after the pull request is
  merged: remove your worktree, delete your merged branches locally and on `oros` except
  an upstream branch that upstream has not yet merged or declined, and remove every
  container, volume, filestore and build output that the work created. After a gate run
  `docker ps -a --filter label=openems-odoo.gate` is empty. Keep only what the next run
  reuses: the caches under `%LOCALAPPDATA%\oros-odoo` and the PostgreSQL image of the
  gate. Nothing of the work may be left for the operator to clean up.
- Write commit messages as one English sentence in the imperative, for example
  `Keep the API key of a device when its user is archived`. Published history is never
  rewritten, its older German messages stay.
- Present a short plan first and wait for the OK. Ask when a source contradicts the task
  instead of deviating silently.
- Build only what the current task needs. Delete dead code.

### Ask first

- Committing, pushing, opening a pull request and merging it.
- Offering a branch to `OpenEMS/odoo-openems`.
- Changing a pin or a source in `tools/gates/oca-addons.json`.
- Renaming or removing a model, a field, an XML id or a column of `openems.device`. They
  are contracts with the OpenEMS backend and with `oros-energy/oros-odoo`.
- Adding or removing a dependency of the addon.

### Never

- Commit working documents to the repository: drafts, plans, step lists, status notes,
  session notes. Only architecture and development documentation belongs here.
- Write hostnames, IP addresses, ports of real servers or secrets into repository files.
- Push to `origin` or `adminde`.
- Change OCA addon code here. Change it in its fork and raise the pin.
- Edit mail templates in the Odoo web editor. Every upgrade rewrites them from XML.
- Write `groups_id` on `20.0`. Users carry their groups in `group_ids` since Odoo 19.
- Build ahead of a future need: no speculative abstractions, unused parameters, settings
  nobody sets or empty models kept "for later".

### Comments

A comment explains why the code looks the way it does: the decision, the constraint or
the non obvious context. It must make sense without the session, chat, ticket or review
that produced it. No work in progress notes, no addressing the user or a reviewer, no
change or port history ("Odoo 20: ...", "new in this refactor"), no TODO or FIXME.
Comments and docs are full sentences without dashes as punctuation and without
semicolons. If a comment has no real value, delete it.

```python
# Bad: narrates the change and restates the code.
# Fixed: now stores the PDF in raw.
values["raw"] = pdf

# Good: explains why the code looks unusual.
# ir.attachment drops an unknown datas without error, so the mail would carry an empty PDF.
values["raw"] = pdf
```

Never name an ADR by its number outside `docs/` and the agent rules: not in comments,
docstrings, messages, logs, manifests, addon READMEs, data files, translations or
anything written into a database, such as the description of a record. A number means
nothing to the reader there and points to another decision in another repository. Nor
point to a decision in words, such as "as decided" or "as agreed". Everything was
decided at some point, so such a phrase tells nothing. State the reason itself instead.

### Development standard

Read and follow the development standard for agents in `.agents/rules.md`. The rules of
this file take precedence over it.

@.agents/rules.md
