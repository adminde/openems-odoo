---
name: odoo-addon
description:
  Change the addon openems on Odoo 20.0 Community. Covers layout, manifest and version,
  models and field names that the OpenEMS backend relies on, access rights, views, the
  German translation in i18n/de.po, tests and the port of upstream changes from 18.0
  with how to check them against the Odoo source. Use for every change under openems/,
  for "new field", "new model", "view", "access rights", "translation", "de.po",
  "manifest", "version".
---

# The addon openems

Read first: `AGENTS.md` for the branches and the contracts with the OpenEMS backend.

## Before writing

1. Settle where the change starts. The fork runs Odoo 20.0 on the branch `20.0`.
   Upstream `OpenEMS/odoo-openems` runs Odoo 18.0, so a change that applies to the code
   of `<upstream>/18.0` is written there in 18.0 and ported to 20.0 on the integration
   branch (`AGENTS.md`, section Branches).
2. Model names, field names, XML ids and the columns of `openems.device` are contracts
   with the OpenEMS backend, which reads the table `openems_device` directly, and with
   the Odoo repositories that use the addon. Renaming one is "ask first".
3. Check every framework call that is new to this code in the source of its series:
   `https://raw.githubusercontent.com/odoo/odoo/<series>/odoo/addons/base/models/<file>.py`
   or `https://raw.githubusercontent.com/odoo/odoo/<series>/addons/<module>/...`.
   pre-commit does not catch removed methods.

## Layout

```
openems/
  __init__.py  __manifest__.py
  models/  views/  data/  security/  controllers/  mail/  report/  static/
  i18n/openems.pot  i18n/de.po
  tests/__init__.py  tests/test_<subject>.py
```

Manifest: `"version": "20.0.x.y.z"`, author and maintainer the OpenEMS Association e.V.,
`"license": "AGPL-3"`. Python dependencies go into `external_dependencies` by their PyPI
name.

Raise the version with every change that users notice in any way, and always with a
migration script (`migrations/<version>/pre-migrate.py` or `post-migrate.py`).

## Port from upstream 18.0 to 20.0

| 18.0                                              | 20.0                                                                                                    |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| `get_param`, `set_param` on `ir.config_parameter` | `get_str`, `get_bool`, `get_int`, `get_float`, `set_str` and so on                                      |
| `security/ir.model.access.csv`                    | `security/ir.access.csv`: `id,name,model_id,group_id/id,operation,domain`, operation like `crud` or `r` |
| `groups_id` on users                              | `group_ids`, `all_group_ids` for the implied ones                                                       |
| `category_id` on `res.groups`                     | `privilege_id` to a `res.groups.privilege`, which has the `ir.module.category`                          |
| `useExternalListener` in Owl                      | `useListener`. Templates read component state through `this.`                                           |
| `_sql_constraints`                                | `models.Constraint` and `models.Index` attributes                                                       |
| `datas` on `ir.attachment`                        | `raw`. `create` drops an unknown `datas` without error                                                  |
| `is_company` on `res.partner` is a stored field   | `is_company` is computed (`commercial_partner_id == self` with a VAT) and cannot be written             |

18.0 and 20.0 both use `invisible`, `readonly` and `required` expressions and `<list>`
in views.

## Translations

Every term in the source is English. After the change, export the terms of the addon
from an instance with German installed (Settings, Translations, Export Translation, PO)
and merge them into `i18n/openems.pot` and `i18n/de.po`. Every new or changed term gets
its German translation in the same change. Never create `en.po`.

## Tests

- `TransactionCase` for models, `HttpCase` for controllers and tours. Create users with
  `new_test_user` and explicit groups. Set `_test_user_groups = ()` where the base class
  would add its own.
- A tour needs `web_tour` among the dependencies of the addon (see skill `odoo-tests`).
- Test what the change promises, not the framework.

## Done

- `python tools/gates/check.py` green.
- `python tools/gates/odoo_tests.py` green on the final state of the branch, with the
  tests checked (skill `odoo-tests`).
- `de.po` complete, version raised.
