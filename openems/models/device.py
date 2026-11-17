import random
import re
import string

from odoo import api, exceptions, fields, models
from odoo.exceptions import ValidationError


class Device(models.Model):
    _name = "openems.device"
    _description = "OpenEMS Edge Device"
    _inherit = "mail.thread"
    _order = "name_number asc"

    _unique_name = models.Constraint("unique(name)", "Name needs to be unique")
    _unique_stock_production_lot_id = models.Constraint(
        "unique(stock_production_lot_id)", "Serial number needs to be unique"
    )

    name = fields.Char(
        required=True, default=lambda self: self._generate_unique_name({})
    )
    active = fields.Boolean(default=True, tracking=True)
    comment = fields.Char(tracking=True)
    internalnote = fields.Text("Internal note", tracking=True)
    tag_ids = fields.Many2many("openems.device_tag", string="Tags", tracking=True)
    monitoring_url = fields.Char(
        "Online-Monitoring", compute="_compute_monitoring_url", store=False
    )

    first_setup_protocol_date = fields.Datetime(compute="_compute_first_setup_protocol")
    manual_setup_date = fields.Datetime()

    producttype = fields.Selection(
        selection="_compute_producttype_selection",
        string="Product type",
        tracking=True,
    )
    emshardware = fields.Selection(
        selection="_compute_emshardware_selection",
        string="EMS Hardware",
        tracking=True,
    )
    oem = fields.Selection(
        selection="_compute_oem_selection",
        string="OEM Branding",
        default=lambda self: self._compute_oem_default(),
    )

    stock_production_lot_id = fields.Many2one("stock.lot")
    settings = fields.Json()

    # Settings
    openems_config = fields.Text("OpenEMS Config Full")
    openems_config_components = fields.Text("OpenEMS Config")
    openems_version = fields.Char("OpenEMS Version", tracking=True)

    # Security
    setup_password = fields.Char(
        "Installation Key",
        help="Password for commissioning by the installer",
        tracking=True,
        default=lambda self: self._generate_unique_setup_password(),
    )
    apikey = fields.Char(
        "API-Key", tracking=True, default=lambda self: self._generate_api_key({})
    )

    # 'openems_sum_state_level' is updated by OpenEMS Backend
    openems_sum_state_level = fields.Selection(
        [("ok", "Ok"), ("info", "Info"), ("warning", "Warning"), ("fault", "Fault")],
        "OpenEMS State",
    )
    # 'openems_is_connected' is updated by OpenEMS Backend
    openems_is_connected = fields.Boolean("OpenEMS Is connected")

    # System Status
    lastmessage = fields.Datetime("Last message")
    lastupdate = fields.Datetime("Last data update")

    # Relations
    systemmessage_ids = fields.One2many(
        "openems.systemmessage", "device_id", string="System Messages"
    )
    user_role_ids = fields.One2many(
        "openems.device_user_role", "device_id", string="Roles", tracking=True
    )
    alerting_settings = fields.One2many(
        "openems.alerting", "device_id", string="Alerting", tracking=True
    )
    alerting_user_ids = fields.Many2many(
        "res.users",
        compute="_compute_alerting_user_ids",
        string="Users Allowed for Alerting",
    )
    openems_config_update_ids = fields.One2many(
        "openems.openemsconfigupdate", "device_id", string="OpenEMS Config Updates"
    )
    setup_protocol_ids = fields.One2many(
        "openems.setup_protocol", "device_id", "Setup Protocols"
    )

    # Helper fields
    name_number = fields.Integer(compute="_compute_name_number", store=True, index=True)

    @api.depends("setup_protocol_ids", "manual_setup_date")
    def _compute_first_setup_protocol(self):
        for rec in self:
            if rec.manual_setup_date:
                rec.first_setup_protocol_date = rec.manual_setup_date
            elif len(rec.setup_protocol_ids) > 0:
                rec.first_setup_protocol_date = rec.setup_protocol_ids[
                    (len(rec.setup_protocol_ids) - 1)
                ]["create_date"]
            else:
                rec.first_setup_protocol_date = None

    @api.depends("user_role_ids.user_id")
    def _compute_alerting_user_ids(self):
        # The group Manager implies Read access, so its members are users of
        # the reader group as well.
        readers = self.env.ref("openems.group_openems_reader").sudo().all_user_ids
        for rec in self:
            rec.alerting_user_ids = rec.user_role_ids.user_id | readers

    @api.depends("name")
    def _compute_monitoring_url(self):
        # Corrected the parameter key to 'edge_monitoring_url'
        base_url = self.__get_config("edge_monitoring_url", default="#")
        for rec in self:
            if isinstance(rec.name, str) and rec.name:
                # Ensure a single '/' between base_url and rec.name
                separator = "" if base_url.endswith("/") else "/"
                rec.monitoring_url = base_url + separator + rec.name + "/live"
            else:
                rec.monitoring_url = base_url

    @api.constrains("oem", "producttype")
    def _check_producttype_matches_oem(self):
        # A Selection offers the union of all brands and cannot be narrowed per
        # record, so the pair is only enforceable here. This has to be done,
        # because the brand resolves mail templates and reports on it.
        for rec in self:
            # Without an OEM there is no brand to validate the pair against.
            if not rec.oem or not rec.producttype:
                continue
            brand = self.__get_oem(rec.oem)
            if rec.producttype not in dict(brand.product_types()):
                # The offending type belongs to another brand, so its label comes
                # from the union rather than from this brand's own list.
                labels = dict(self._compute_producttype_selection())
                raise ValidationError(
                    self.env._(
                        "Product type '%(type)s' does not belong to OEM '%(oem)s'.",
                        type=labels.get(rec.producttype, rec.producttype),
                        oem=brand._label or rec.oem,
                    )
                )

    def _compute_producttype_selection(self):
        return self._merge_oem_selections(
            brand.product_types() for brand in self.__get_oems()
        )

    def _compute_emshardware_selection(self):
        return self._merge_oem_selections(
            brand.ems_hardware() for brand in self.__get_oems()
        )

    def _compute_emshardware_default(self):
        return self._merge_oem_selections(
            brand.ems_hardware() for brand in self.__get_oems()
        )

    def _compute_oem_selection(self):
        return [(brand._code, self.env._(brand._label)) for brand in self.__get_oems()]

    def _compute_oem_default(self):
        return self.__get_config("edge_oem", default="openems")

    def _merge_oem_selections(self, oem):
        # Codes are global, so two brands may offer the same one. The last label
        # wins rather than the value appearing twice in the dropdown.
        selection = {}
        for values in oem:
            selection.update(dict(values))
        return list(selection.items())

    def _compute_name_prefixes(self):
        prefixes = {}
        for brand in self.__get_oems():
            prefixes.update(brand.name_prefixes())
        return prefixes

    @api.depends("name")
    def _compute_name_number(self):
        # Longest prefix first, so a prefix that e.g. starts with another one
        # ("edge" and "edge-prod") is stripped by the more specific match.
        prefixes = sorted(self._compute_name_prefixes().values(), key=len, reverse=True)
        for rec in self:
            # -1 marks names that carry no counted number, which excludes them
            # from advancing the counter in '_generate_unique_name'.
            rec.name_number = -1
            for prefix in prefixes:
                if not rec.name or not rec.name.startswith(prefix):
                    continue
                number = rec.name[len(prefix) :]
                if number.isdigit():
                    rec.name_number = int(number)
                break

    def _get_openems_state_number(self, sum_state_level):
        state = 0
        if sum_state_level == "info":
            state = 1
        elif sum_state_level == "warning":
            state = 2
        elif sum_state_level == "fault":
            state = 3
        return state

    def write(self, vals):
        """Prohibit to change name field after creation."""
        if "name" in vals:
            for record in self:
                if record.id and record.name != vals["name"]:
                    self.env.cr.execute(
                        """
                        SELECT EXISTS (
                            SELECT 1 FROM openems_device
                            WHERE name = %s AND id != %s
                        )
                    """,
                        (vals["name"], record.id),
                    )
                    exists = self.env.cr.fetchone()[0]
                    if exists:
                        # Another device already carries the intended new name
                        raise exceptions.UserError(
                            self.env._(
                                "The name '%(name)s' is already in use or does not "
                                "follow the required pattern.",
                                name=vals["name"],
                            )
                        )

                    raise exceptions.UserError(
                        self.env._(
                            "The name of the device cannot be changed after creation."
                        )
                    )
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        # The name counter comes from the highest stored name_number, which only
        # advances once the batch is flushed. Numbers are therefore handed out
        # with an offset here, otherwise every record of a multi-create would
        # claim the same name and hit the unique_name constraint.
        offset = 0
        for vals in vals_list:
            # Generate name if not provided
            if not vals.get("name"):
                vals["name"] = self._generate_unique_name(vals, offset=offset)
                offset += 1

            # Generate setup password if not provided
            if "setup_password" not in vals or not vals["setup_password"]:
                vals["setup_password"] = self._generate_unique_setup_password()

            # Generate API key if not provided
            if "apikey" not in vals or not vals["apikey"]:
                vals["apikey"] = self._generate_api_key(vals)

        return super().create(vals_list)

    @api.onchange("producttype")
    def _onchange_producttype(self):
        # Only auto-fill while creating a new record; never touch an existing
        # device's name when the producttype is changed later.
        if not isinstance(self.id, api.NewId):
            return
        vals = {"oem": self.oem, "producttype": self.producttype}
        self.name = self._generate_unique_name(vals)
        self.apikey = self._generate_api_key(vals)

    @api.model
    def _generate_unique_name(self, vals, offset=0):
        """Next free device name. 'offset' skips ahead for batch creation."""
        prefix = self._compute_name_prefixes().get(
            vals.get("producttype") or "openems-edge", "edge"
        )
        # Archived devices keep their name and the unique constraint spans them,
        # so they have to raise the counter as well.
        last = self.with_context(active_test=False).search(
            [], order="name_number desc", limit=1
        )
        # name_number is -1 for names that do not follow the prefix pattern,
        # so only a non-negative highest number advances the counter.
        next_number = (last.name_number + 1) if last and last.name_number >= 0 else 0
        return f"{prefix}{next_number + offset}"

    @api.model
    def _generate_unique_setup_password(self):
        is_unique = False
        setup_password = ""
        while not is_unique:
            # Generate a random setup password
            raw_password = "".join(
                random.choices(string.ascii_uppercase + string.digits, k=16)
            )
            setup_password = "-".join(
                [raw_password[i : i + 4] for i in range(0, len(raw_password), 4)]
            )
            # Check if the generated setup password already exists, archived
            # devices included. Their installer key stays valid
            existing = self.with_context(active_test=False).search_count(
                [("setup_password", "=", setup_password)]
            )
            # If the password does not exist, it is unique, and we can exit the loop
            if existing == 0:
                is_unique = True
        return setup_password

    @api.model
    def _generate_api_key(self, vals):
        brand = self.__get_oem(vals.get("oem") or self._compute_oem_default())
        target = brand.api_key_prefixes().get(
            vals.get("producttype") or "openems-edge", "prod"
        )
        prefix = f"{brand.api_key_brand()}_{target}_"

        # Initialize a flag to indicate whether the generated key is unique
        is_unique = False
        api_key = ""
        while not is_unique:
            # Generate a random API key
            api_key = prefix + "".join(
                random.choices(
                    string.ascii_letters + string.digits, k=128 - len(prefix)
                )
            )
            # Check if the generated API key already exists, archived devices
            # included. Reissuing their key would authenticate two edges
            existing = self.with_context(active_test=False).search_count(
                [("apikey", "=", api_key)]
            )
            # If the key does not exist, it is unique, and we can exit the loop
            if existing == 0:
                is_unique = True
        return api_key

    @api.onchange("setup_password")
    def _check_setup_password_format(self):
        for record in self:
            if not record.setup_password:
                continue
            if not re.match(
                r"^[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}$",
                record.setup_password,
            ):
                raise ValidationError(
                    self.env._("The device ID must be formatted as XXXX-XXXX-XXXX-XXXX")
                )

    @api.onchange("apikey")
    def _check_api_key_uniqueness(self):
        for record in self:
            if record.apikey:
                # Prepare the domain for searching duplicates
                domain = [("apikey", "=", record.apikey)]
                # Saved records have an int id; exclude self from the search
                if record.id and isinstance(record.id, int):
                    domain.append(("id", "!=", record.id))
                # Check if any other records with the same API key exist
                existing = self.search_count(domain)
                # If there are duplicates, raise a ValidationError
                if existing:
                    raise ValidationError(
                        self.env._(
                            "The API key already exists and must be unique. "
                            "Please choose a different API key."
                        )
                    )

    def __get_config(self, key, default=None):
        return self.env["ir.config_parameter"].sudo().get_str(key) or default

    def __get_oems(self):
        """Every installed brand, ordered by code for stable selections."""
        brands = []
        for model_name in self.env.registry:
            if not model_name.startswith("openems.oem."):
                continue
            brand = self.env[model_name]
            if brand._code:
                brands.append(brand)
        return sorted(brands, key=lambda brand: brand._code)

    def __get_oem(self, code):
        return self.env[f"openems.oem.{code}"]


class DeviceTag(models.Model):
    _name = "openems.device_tag"
    _description = "OpenEMS Edge Tag"
    name = fields.Char(required=True)


class DeviceUserRole(models.Model):
    _name = "openems.device_user_role"
    _description = "OpenEMS Edge User Role"

    _device_user_uniq = models.Constraint(
        "unique(device_id, user_id)", "User already exists for this device."
    )

    device_id = fields.Many2one("openems.device", string="OpenEMS Edge")
    user_id = fields.Many2one("res.users")
    role = fields.Selection(
        [
            ("admin", "Admin"),
            ("installer", "Installer"),
            ("owner", "Owner"),
            ("guest", "Guest"),
        ],
        default="guest",
        required=True,
    )

    def write(self, vals):
        if "user_id" not in vals and "device_id" not in vals:
            return super().write(vals)
        alertings = self._get_alertings()
        result = super().write(vals)
        alertings._unlink_without_rights()
        return result

    def unlink(self):
        alertings = self._get_alertings()
        result = super().unlink()
        alertings._unlink_without_rights()
        return result

    def _get_alertings(self):
        """Alerting entries of the users of these roles on their devices."""
        return (
            self.env["openems.alerting"]
            .sudo()
            .search(
                [
                    ("device_id", "in", self.device_id.ids),
                    ("user_id", "in", self.user_id.ids),
                ]
            )
        )


class OpenemsConfigUpdate(models.Model):
    _name = "openems.openemsconfigupdate"
    _description = "OpenEMS Edge Configuration Update"
    _order = "create_date desc"

    device_id = fields.Many2one("openems.device", string="OpenEMS Edge", index=True)
    teaser = fields.Text("Update Details Teaser")
    details = fields.Html("Update Details")


class Systemmessage(models.Model):
    _name = "openems.systemmessage"
    _description = "OpenEMS Edge Systemmessage"
    _order = "create_date desc"

    timestamp = fields.Datetime("Creation date")
    device_id = fields.Many2one("openems.device", string="OpenEMS Edge", index=True)
    text = fields.Text("Message")
    text_teaser = fields.Char(compute="_compute_text_teaser")

    @api.depends("text")
    def _compute_text_teaser(self):
        for rec in self:
            # get up to 100 characters from first line
            rec.text_teaser = rec.text.splitlines()[0][0:100] if rec.text else False


class Alerting(models.Model):
    _name = "openems.alerting"
    _description = "OpenEMS Edge AlertingSettings"

    _device_user_uniq = models.Constraint(
        "unique(device_id, user_id)", "User already has Alerting Settings."
    )

    device_id = fields.Many2one("openems.device", string="OpenEMS Edge")
    user_id = fields.Many2one("res.users")

    offline_delay = fields.Integer(string="Offline Notification", default=1440)
    warning_delay = fields.Integer(string="Warning Notification", default=1440)
    fault_delay = fields.Integer(string="Fault Notification", default=1440)

    offline_last_notification = fields.Datetime(string="Last Offline notification sent")
    sum_state_last_notification = fields.Datetime(
        string="Last SumState notification sent"
    )

    device_name = fields.Text(compute="_compute_device_name", store=True)
    user_login = fields.Text(compute="_compute_user_login", store=True)

    user_role = fields.Selection(
        [
            ("admin", "Admin"),
            ("installer", "Installer"),
            ("owner", "Owner"),
            ("guest", "Guest"),
        ],
        compute="_compute_user_role",
        store=False,
    )

    @api.constrains("user_id", "device_id")
    def _check_user_has_rights_on_device(self):
        for rec in self.sudo():
            if rec._lacks_rights():
                raise ValidationError(
                    self.env._(
                        "%(user)s may not receive the alarms of %(device)s. Give"
                        " them a role on the device or the group Manager or Read"
                        " access first.",
                        user=rec.user_id.name,
                        device=rec.device_id.name,
                    )
                )

    def _lacks_rights(self):
        # An alarm tells about the state of an edge, so only users with rights
        # on the edge may receive it.
        self.ensure_one()
        return (
            self.user_id
            and self.device_id
            and self.user_id not in self.device_id.alerting_user_ids
        )

    def _unlink_without_rights(self):
        self.exists().filtered(lambda rec: rec._lacks_rights()).unlink()

    @api.depends("device_id")
    def _compute_device_name(self):
        for rec in self:
            rec.device_name = rec.device_id.name

    @api.depends("user_id", "user_id.login")
    def _compute_user_login(self):
        for rec in self:
            rec.user_login = rec.user_id.login

    @api.depends("user_id", "device_id", "user_id.device_role_ids.device_id")
    def _compute_user_role(self):
        for rec in self:
            # Filtered rather than searched: device_role_ids is already scoped to
            # the user, a search would span every user's roles. The device is
            # bound as a default so the closure does not capture the loop var.
            device_role = rec.user_id.device_role_ids.filtered(
                lambda role, device=rec.device_id: role.device_id == device
            )
            rec.user_role = device_role[:1].role or rec.user_id.global_role
