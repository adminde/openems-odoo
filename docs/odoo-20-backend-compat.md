# OpenEMS Backend ↔ Odoo 20: Verträglichkeit

Stand 12.10.2026, Branch `feature/odoo-20-port`. Statisch erhoben, **nicht im Betrieb getestet**:
Backend-Quelle `oros-ems` (`io.openems.backend.metadata.odoo`, Stand `main`), Odoo-Quellen
`odoo/odoo` 18.0/19.0/20.0, portiertes Modul `openems` 20.0.1.0.0. Andere Backend-Bundles greifen
nicht auf Odoo zu (`authentication.oauth2` erwähnt Odoo nur in einem Kommentar).
`HttpBridgeOdooService`/`HttpBridgeOdooAuthenticationService` werden im Produktivpfad nicht
verwendet (nur Tests), sie sind trotzdem aufgeführt.

Pfadkürzel: `MO/` = `io.openems.backend.metadata.odoo/src/io/openems/backend/metadata/odoo/`,
`H` = `MO/odoo/OdooHandler.java`, `U` = `MO/odoo/OdooUtils.java`, `F` = `MO/Field.java`,
`PG` = `MO/postgres/PgEdgeHandler.java`, `IW` = `MO/postgres/InitializeEdgesWorker.java`.

Legende „in 20“: ja / nein / geändert. „Ausgleich“: **Modul** = im Odoo-Modul ausgeglichen
(Commit auf diesem Branch), **Backend** = Änderung im Backend nötig, **Laufzeit** = nur im
Betrieb prüfbar.

## 1. Kritische Befunde

| # | Befund | Stelle | Lösung |
|---|---|---|---|
| K1 | `res.users.groups_id` gibt es seit 19 nicht mehr (`group_ids`). Die Registrierung schreibt `groups_id` beim `create` → `ValueError: Invalid field 'groups_id'`, kein Benutzer wird angelegt. | `F:287`, `H:1021` | **Backend**: `Field.User.GROUPS` auf `group_ids` ändern. Ein Kompatibilitätsfeld `groups_id` im Modul wäre möglich, verdeckt aber den Bruch – nicht empfohlen. |
| K2 | `SessionExpiredException` liegt in 20 in `odoo.http.session`; der serialisierte Name lautet `odoo.http.session.SessionExpiredException`. Das Backend vergleicht exakt mit `odoo.http.SessionExpiredException` → nach Ablauf der Admin-Sitzung kein Neuanmelden, `/openems_backend/info`, `get_edges`, `get_edge_with_role`, `set_edge_settings` scheitern dauerhaft bis zum Neustart. | `U:161`, `MO/odoo/HttpBridgeOdooService.java:112`, `MO/odoo/HttpBridgeOdooAuthenticationService.java:48`, Retry in `H:1748` | **Backend**: Vergleich auf `endsWith(".SessionExpiredException")` (deckt 18–20 ab). Im Modul nicht sauber ausgleichbar (Ausnahme wird vor dem Controller ausgelöst). |
| K3 | `res.partner.is_company` ist in 20 berechnet (`commercial_partner_id == self and has_vat`), nicht schreibbar. Firmen ohne USt-ID werden nie `is_company`. `commercial_company_name` ist jetzt `related='commercial_partner_id.name'` → bei Personen ohne Eltern der eigene Name. Folge: Firmensuche findet nichts, bei jeder Registrierung/IBN entsteht eine neue „Firma“; `get_latest_setup_protocol` meldet für jede Person eine Firma. | `H:418-430` (search+create), `H:405-415`, `H:544-546`, `F:342,344`; Modul `controllers/setup_protocol.py:102-105,128-131`, Bericht `report/setup_protocol.xml` | **Backend**: Firma über `parent_id`/Name ohne `is_company` suchen und anlegen, ggf. `vat` mitgeben. **Modul** erledigt (b8fa116): Firma nur, wenn `commercial_partner_id` ≠ Kontakt – gleiche Regel wie im Backend-Branch `feature/odoo-20-metadata`. |
| K4 | `partner_firstname` und `web_m2x_options` (OCA) gibt es für 20.0 nicht (lokaler Spiegel: `OCA/partner-contact` 20.0 nur „Initial commit“ vom 23.09.2026, `OCA/web` 20.0 nur `web_environment_ribbon`, Stand 06.10.2026). Ohne sie ist `openems` nicht installierbar; das Backend liest/schreibt `firstname`/`lastname` auf `res.partner` und `res.users`. | Manifest `depends`; `F:338-339`, `H:279-280,317-320,549-552,675-678,1025-1028`; Mail-Vorlagen, Bericht | `web_m2x_options` gestrichen (3575003, von keiner View genutzt). `partner_firstname` bleibt Abhängigkeit und wird in `oros-energy/oros-oca-addons` nach 20.0 portiert; bis dahin ist `openems` nicht installierbar. |
| K5 | `ir.attachment.datas` ist in 20 entfernt und wird beim `create` **still verworfen** → leeres IBN-PDF in der Mail. | Modul `controllers/setup_protocol.py:52` | **Modul**: auf `raw` umgestellt (Commit 68a1d5e). |
| K6 | `ir.model.access`/`ir.rule` gibt es in 20 nicht mehr (`ir.access`). Altes CSV wäre nicht ladbar; die Sichtbarkeit von Edges für `get_edges`/`get_edge_with_role` (`with_user(...).search_read`) hängt daran. | Modul `security/` | **Modul**: nach `ir.access.csv` umgesetzt, Semantik von 18 nachgebildet (Commit 3233041). **Laufzeit**: Tests `tests/test_access.py`. |
| K7 | API-Schlüssel: 20 prüft `scope = 'rpc'` exakt, 18 akzeptierte `scope IS NULL`. Ist `odooPassword` ein in 18 angelegter globaler Schlüssel, scheitert jedes XML-RPC (`execute_kw`). | `U:282-290`, Odoo `res_users.py` `_check_apikey_credentials` | **Laufzeit**: nach Umzug prüfen, ob die Upgrade-Migration `scope` gesetzt hat; sonst neuen Schlüssel mit Scope `rpc` erzeugen. |

## 2. SQL-Zugriffe (direkter PostgreSQL-Zugriff)

| Abfrage | Stelle | Objekt | in 20? | Befund | Nötige Änderung |
|---|---|---|---|---|---|
| `SELECT id,apikey,setup_password,name,comment,openems_version,lastmessage,producttype FROM openems_device` | `IW:383-388`, gelesen `MO/EdgeCache.java:54-62` | Tabelle `openems_device` (Modul) | ja | Spalten unverändert (Feldnamen im Port nicht geändert). | keine |
| `UPDATE openems_device SET openems_is_connected = FALSE` | `IW:397-402` | `openems_device.openems_is_connected` | ja | – | keine |
| `SELECT openems_config FROM openems_device WHERE name = ? LIMIT 1` | `PG:41-62` | `openems_device.openems_config` (Text) | ja | – | keine |
| `UPDATE openems_device SET openems_config=?, openems_config_components=? WHERE id=?` | `PG:72-86` | 2 Textspalten | ja | – | keine |
| `INSERT INTO openems_openemsconfigupdate (create_date, device_id, teaser, details)` | `PG:96-112`, `PG:122-139` | `openems_openemsconfigupdate` | ja | `create_uid/write_uid/write_date` bleiben in 20 nullable; `details` ist `fields.Html` (Text). | keine |
| `UPDATE openems_device SET producttype = ? WHERE id = ?` | `PG:179-191` | Selection-Spalte (varchar) | ja | Werte außerhalb der OEM-Selection führen im Modul zu `KeyError` in `get_edges` (vorbestehend, s. V3). | keine (V3) |
| `UPDATE openems_device SET openems_is_connected = TRUE/FALSE WHERE id IN (…)` | `PG:200-218` | – | ja | – | keine |
| `UPDATE openems_device SET lastmessage = (now() at time zone 'UTC') WHERE id IN (…)` | `PG:227-244` | Datetime-Spalte (timestamp ohne TZ, UTC) | ja | Format beim Lesen `yyyy-MM-dd HH:mm:ss` (`U:763`) passt. | keine |
| `UPDATE openems_device SET openems_sum_state_level = '<level>' WHERE id IN (…)` | `PG:254-272` | Selection ok/info/warning/fault | ja | – | keine |
| Constraints (indirekt: Eindeutigkeit von name/apikey-Verwendung) | – | `openems_device_unique_name` u. a. | ja | `models.Constraint` behält die Namen `<tabelle>_<name>` (Test `test_device.py`). | **Modul** erledigt |

Hinweis: Direkte SQL-Schreibzugriffe umgehen ORM-Cache und `write_date` – unverändert gegenüber 18.

## 3. JSON-RPC-Routen (HTTP, Sitzungscookie `session_id`)

| Aufruf | Stelle | Ziel | in 20? | Befund | Nötige Änderung |
|---|---|---|---|---|---|
| `POST /web/session/authenticate {db, login, password}` | `U:255-275`, `MO/odoo/HttpBridgeOdooAuthenticationService.java:65-79` | Core `web` | ja | Signatur unverändert; Cookie `session_id` weiterhin. Interaktive Anmeldung: nur Passwort, kein API-Schlüssel. | **Laufzeit** |
| `POST /web/session/destroy` | `H:259-266` | Core `web` | ja | `type='jsonrpc'`, auth user. | keine |
| `GET /report/pdf/openems.report_openems_setup_protocol_template/<id>?session_id=…` + Cookie | `H:442-445`, `U:603-625` | `ir.actions.report` | geändert | Route besteht. Name passt **nicht** zum Modul (`report_name` = `openems.report_setup_protocol_template`, `report/setup_protocol.xml:7`) – vorbestehend auch in 18 (V1). PDF-Engine in 20 als Modul `base_report_wkhtmltox` (auto_install). | **Backend**: Reportname korrigieren |
| `/openems_backend/info {external_uid}` | `H:239-251` | Modul `openems_backend.py` | ja | Liest `all_group_ids` (auch implizite Gruppen, c0b4628). Antwortfelder unverändert. | **Modul** erledigt |
| `/openems_backend/get_edges {external_uid,page,limit,query,searchParams}` | `H:1624-1647`, `HttpBridgeOdooService.java:51` | Modul | ja | `all_group_ids`; Sichtbarkeit über `ir.access`; `&` ohne zweiten Operanden bei Query + reiner Sortierung behoben (c8361d0). | **Modul** erledigt; V3 |
| `/openems_backend/get_edge_with_role {external_uid, edge_id}` | `H:1657-1676`, `HttpBridgeOdooService.java:64` | Modul | ja | wie oben | **Modul** erledigt; V3 |
| `/openems_backend/set_edge_settings {edgeId, settings}` | `H:740-761`, `HttpBridgeOdooService.java:77` | – | **nein** | Route existiert im Modul nicht (auch in 18 nicht) → 404. | Modul-Route ergänzen oder Aufruf entfernen (V2) |
| `/openems_backend/set_user_settings {userId, settings}` | `H:1705-1712` | Modul `controllers/user.py` | ja | Backend schickt `user.getId()` (Odoo-ID), Modul sucht `login = userId` (vorbestehend, V4). | **Backend** oder Modul |
| `/openems_backend/sendSetupProtocolEmail {setupProtocolId, edgeId}` | `H:626-633` | Modul (veraltete Route) | ja | Route-Alias bleibt; Modul schreibt Warnung. Vorbestehender Fehler im Modul: `_render_qweb_pdf([id])` ohne Report-Referenz und vertauschte Argumente an `__get_report` (`controllers/setup_protocol.py:41-44,152`) → Ausnahme (V1, im Modul behoben b8fa116). | **Modul** erledigt; **Backend**: neue Route `send_setup_protocol_email` |
| `/openems_backend/sendRegistrationEmail {userId, password, oem}` | `H:1098-1111` | Modul (veraltete Route) | ja | Alias bleibt. | Backend auf `send_registration_email` umstellen |
| `/openems_backend/get_latest_setup_protocol {external_uid, edge_name}` | `H:1184-1196` | Modul | ja | Firmenausgabe s. K3; `firstname/lastname` s. K4. | K3/K4 |
| `/openems_backend/mail/alerting_offline`, `/mail/alerting_sum_state {sentAt, params}` | `H:1121-1130` | Modul `controllers/alerting.py` | ja | – | keine |
| `/openems_app_center/get_installed_apps`, `get_possible_apps` | `H:1405-1431` | Modul (Platzhalter) | ja | – | keine |
| `/openems_app_center/is_key_applicable`, `add_install_app_instance_history`, `add_deinstall_app_instance_history`, `add_register_key_history`, `add_deregister_key_history`, `get_registered_key` | `H:1263-1395` | – | **nein** | Routen fehlen im Modul (auch in 18) → 404 (V2). | Modul-Routen ergänzen oder App-Center im Backend abschalten |
| Fehlerauswertung `data.name == odoo.exceptions.AccessDenied` | `U:158`, `HttpBridgeOdooService.java:109` | Core | ja | Name unverändert (`odoo/exceptions.py`). | keine |
| Fehlerauswertung `odoo.http.SessionExpiredException` | s. K2 | Core | geändert | s. K2 | **Backend** |
| Routentyp `type="json"` im Modul | Modul-Controller | Core | geändert | seit 19 veralteter Alias, in 20 noch akzeptiert; Modul nutzt jetzt `jsonrpc`. Backend sendet `application/json` mit `params` – passt zum `JsonRPCDispatcher`. | **Modul** erledigt |

## 4. XML-RPC `/xmlrpc/2/object` `execute_kw` (uid = `odooUid`, Passwort/API-Schlüssel)

Grundsatz: `/xmlrpc/*` liegt in 20 im Modul `rpc` (auto_install), ist seit 19 veraltet, Entfernung
für Odoo 22 angekündigt, jeder Aufruf schreibt eine Warnung ins Odoo-Log. Mittelfristig auf
`/json/2/` umstellen (**Backend**). Methoden müssen öffentlich sein (`get_public_method`).

| Modell.Methode | Felder / Domain | Stelle | in 20? | Befund | Nötige Änderung |
|---|---|---|---|---|---|
| `openems.device.write` | `openems_version` | `H:102-112` (aus `MO/MetadataOdoo.java:452`) | ja | – | keine |
| `openems.device.write` | `comment` | `H:609-610` | ja | – | keine |
| `openems.device.search` + `read` | `[setup_password = x]`; `name` | `H:139-162` | ja | – | keine |
| `openems.device.search` | `[name = x]` | `H:523-524`, `H:1206-1207`, `H:1582-1583` | ja | – | keine |
| `openems.device.read` | `stock_production_lot_id` | `H:1212-1219` | ja | Many2one → `[id, name]`. | keine |
| `openems.device.search_read` | `ems_type`, `[name = x]` | `H:1233-1252`, `F:127` | **nein** | Feld heißt im Modul `emshardware` (auch in 18) → Fehler „Invalid field“, wird geloggt, Ergebnis leer (V2). | **Backend**: `emshardware` lesen, oder **Modul**: Alias-Feld `ems_type` (related) |
| `openems.device.search_read` | `openems_sum_state_level`, `[name = x]` | `H:1684-1697` | ja | – | keine |
| `openems.device_user_role.search` / `create` / `write` | `user_id`, `device_id`, `role` | `H:120-131`, `H:190-207` | ja | Constraint `unique(device_id,user_id)` bleibt. | keine |
| `openems.alerting.create` | `user_id`, `device_id`, `offline_delay` | `H:212-217` | ja | – | keine |
| `openems.alerting.search_read` | `device_id, user_id, offline_delay, warning_delay, fault_delay, offline_last_notification, sum_state_last_notification, user_login, device_name`; `[device_name = / =ilike x, user_login = / != y]` | `H:1458-1566` | ja | `device_name`/`user_login` sind gespeicherte Computes. | keine |
| `openems.alerting.search` / `write` / `create` | `[device_id = x, user_login = y]`; Delays, Benachrichtigungszeitpunkte | `H:1576-1614` | ja | – | keine |
| `openems.setup_protocol.search_read` | `create_date, type`; `[device_id = x]`; `order`, `limit` | `H:454-507` | ja | – | keine |
| `openems.setup_protocol.create` | `customer_id, different_location_id, installer_id, device_id, type` | `H:664-705`, `H:715-731` | ja | `different_location_id = null` → XML-RPC `nil` (FLAGS_NIL). | keine |
| `openems.setup_protocol_production_lot.create` | `setup_protocol_id, sequence, category, name, lot_id` | `H:767-837` | ja | – | keine |
| `openems.setup_protocol_item.create` | `setup_protocol_id, sequence, category, name, value, view, field` | `H:847-949` | ja | – | keine |
| `stock.lot.search` | `[name = serial]` | `H:784-785`, `H:823-824` | ja | Mehrfirmen-Einschränkung von `stock` gilt für uid. | keine |
| `res.users.read` | `partner_id` | `H:962-971` | ja | – | keine |
| `res.users.search_read` | `partner_id`; `[oauth_uid = x]` | `H:980-994` | ja | `oauth_uid` aus `auth_oauth` (+ Index im Modul). | keine |
| `res.users.search` | `[oauth_uid = x]`, `[login = x]` | `H:1150-1173`, `H:1011-1012` | ja | – | keine |
| `res.users.create` | `login, email, global_role, groups_id, type, street, zip, city, country_id, parent_id, firstname, lastname, phone, password, oauth_provider_id, oauth_uid` | `H:1004-1054` | geändert | `groups_id` → K1; `firstname/lastname` → K4; `parent_id` über `_inherits` ok; Gruppen-ID `PORTAL(10)` fest verdrahtet (`MO/odoo/OdooUserGroup.java:6`) – in einer frischen 20er-Datenbank vermutlich andere ID. | **Backend**: `group_ids`, Portal-ID per `check_object_reference('base','group_portal')` ermitteln |
| `res.users.write` | `openems_language` | `H:1139-1148` | ja | – | keine |
| `res.partner.read` | `firstname, lastname, email, phone, street, zip, city, country_id, commercial_company_name` | `H:275-304`, `H:405-407` | geändert | K3, K4 | K3/K4 |
| `res.partner.write` | Adresse, `type='contact'`, `parent_id`, `firstname, lastname, email, phone` | `H:313-328`, `H:556-557` | geändert | K4; `type='contact'` weiterhin gültig. | K4 |
| `res.partner.search` | `[is_company = true, commercial_company_name = x]` | `H:418-420` | geändert | K3 | **Backend** |
| `res.partner.create` | `is_company = true, name` | `H:426-428` | geändert | K3: `is_company` wird neu berechnet → False ohne USt-ID. | **Backend** |
| `res.partner.create` | Ort/Adresse (`firstname, lastname, email, phone`, Adresse) | `H:684` | geändert | K4 | K4 |
| `res.partner.read` | `is_company` | `H:544-546` | geändert | K3 | K3 |
| `res.partner.write` | `category_id` (Liste von IDs) | `H:642-652` | ja | IDs kommen aus `fems.res_partner_category_*` → existiert nicht, Modul heißt `openems` (V2); Fehler wird geloggt. | **Backend**: Modul `openems` statt `fems` |
| `res.country.search` / `read` | `[code = XX]`; `code` | `H:291-292`, `H:357-358` | ja | – | keine |
| `auth.oauth.provider.search` | `[name = authOAuthProviderName]` | `H:1039-1040`, `F:690-692` | ja | – | keine |
| `ir.model.data.check_object_reference(module, name)` | – | `U:452-466` | ja | in 20 unverändert öffentlich. | keine |
| Credentials (uid, Passwort) | `U:282-290` | `res.users._check_uid_passwd` | geändert | K7 | **Laufzeit** |

## 5. Weitere 19→20-Brüche aus `git diff 19.0 20.0` (Kern)

Für das Modul relevant und erledigt (Commits auf diesem Branch):

- `ir.config_parameter.get_param/set_param` entfernt → `get_str/get_int/get_float/get_bool`
  bzw. `set_*` (Python und `eval` in XML). Backend nutzt `ir.config_parameter` nicht.
- `ir.model.access`, `ir.rule` → `ir.access` (Daten `ir.access.csv`; `res.groups.model_access`,
  `rule_groups` → `access_ids`); `check_access_rights/check_access_rule/check_field_access_rights`
  entfernt (Modul nutzt sie nicht).
- `BaseModel.toggle_active` entfernt (Archiv-Button der Geräteansicht).
- QWeb `t-esc`/`t-raw` werden nicht mehr kompiliert (nur Warnung „Unknown directives“) → `t-out`.
- `ir.attachment.datas` entfernt → `raw` (K5).
- `odoo.http.SessionExpiredException` → `odoo.http.session` (K2).
- `res.partner`: `is_company` berechnet, `company_type`, `company_name`, `create_company`,
  `onchange_company_type` entfernt, `commercial_company_name` related (K3).
- `res.users.apikeys.scope` Pflicht, Prüfung `scope = 'rpc'` (K7); `res.users.role` neu
  (`light_user`/`regular_user`/`group_system`).
- `ir.actions.report.get_wkhtmltopdf_state` entfernt, PDF-Engine als Modul
  (`base_report_wkhtmltox`, `base_report_paper_muncher`).
- `odoo/service/db.py` und `security.py` entfernt (Backend nutzt den db-Dienst nicht).

Aus 18→19 (OCA-Leitfaden), im Port erledigt: `_sql_constraints` → `models.Constraint`,
`type="json"` → `jsonrpc`, `groups_id` → `group_ids`, `category_id` → `privilege_id`,
`res.groups.users` → `user_ids`, `odoo.models.NewId` nicht mehr exportiert → `odoo.api.NewId`.
Bereits in 18 entfernt und im Port nachgezogen: `get_module_resource` → `file_path` (`controllers/const.py`, ungenutzt).

## 6. Vorbestehende Befunde (auch in 18, nicht durch 20 verursacht)

- **V1** (Modulteil behoben in b8fa116) IBN-Mail: `controllers/setup_protocol.py:41-44` übergibt Argumente an `__get_report`
  vertauscht und ruft `_render_qweb_pdf([id])` ohne Report-Referenz; Backend-PDF-Abruf nutzt
  falschen Reportnamen (`H:444`). Beides scheitert zur Laufzeit.
- **V2** Fehlende Gegenstücke im Modul: `set_edge_settings`, sechs `openems_app_center`-Routen,
  Feld `ems_type`, Kategorien im Modul `fems`.
- **V3** (behoben in af5a0f4: unbekannter Code wird durchgereicht, leerer als `""`) `get_edges`/`get_edge_with_role` (`controllers/openems_backend.py:189,275`):
  `device_producttypes[producttype]` wirft `KeyError`, wenn `producttype` leer ist oder nicht zur
  OEM-Selection gehört (z. B. vom Backend per SQL gesetzt, `PG:179-191`).
- **V4** `set_user_settings`: Backend sendet Odoo-ID, Modul sucht nach Login.

## 7. Nur im Betrieb prüfbar (OROS Cloud, Demonstratoren)

1. Installation von `openems` 20.0.1.0.0 inkl. Abhängigkeiten (K4) und Lauf der Modultests.
2. Upgrade einer 18er-Datenbank (nicht geplant, s. Abschnitt 8): Umsetzung der alten ACL/Regeln nach `ir.access`, Erhalt der
   Constraint-Namen, `res.users.apikeys.scope`.
3. Backend-Start: Edge-Cache aus `openems_device`, Online-/Summenstatus-Schreibzugriffe.
4. Admin-Anmeldung (`/web/session/authenticate`), XML-RPC mit `odooUid=2`, Sitzungsablauf (K2).
5. OAuth/Keycloak-Anmeldung eines Benutzers, `get_edges`/`get_edge_with_role` mit den Rollen
   Owner/Installer/Reader/Manager.
6. IBN einreichen (Partner/Firma K3, Seriennummern, PDF, Mails), Registrierung (K1).
7. Alerting-Mails (offline, sumState) und Report-Abruf.

## 8. Upgrade einer 18er-Datenbank: alte xmlids von `ir.model.access`/`ir.rule`

Statisch geprüft, Ergebnis: **nicht sauber**. `odoo/upgrade_code/19.4-00-ir-access.py` ist ein
Quelltext-Umsetzer (erzeugt `ir.access.csv` aus den Datendateien), keine Datenbankmigration;
`odoo/upgrade/` ist in Community 20.0 leer. Beim Aktualisieren des Moduls findet
`BaseModel._load_records` (`odoo/orm/models.py`, 20.0) zu den xmlids aus `ir.access.csv`
(`openems.access_openems_*`, `openems.openems_website_devices_reader`) noch die
`ir_model_data`-Zeilen mit `model = 'ir.model.access'` bzw. `'ir.rule'` und bricht mit
`ValidationError: … found record of different model …` ab. Ohne eine Migration, die diese Zeilen
vorher entfernt oder umhängt (Odoo-Upgrade-Dienst oder eigenes `pre-migrate`), scheitert ein
In-Place-Upgrade.

Für my.oros.energy unkritisch: die Datenbank wird frisch mit 20.0 installiert und per
Datenübernahme befüllt, ein In-Place-Upgrade ist nicht geplant. Die Datenübernahme darf
`ir_model_data`, `ir_model_access` und `ir_rule` des Moduls nicht mit übernehmen.
