from odoo import api, fields, models
from odoo.addons.base.models.res_users import is_reified_group


class ResUsers(models.Model):
    _inherit = "res.users"

    branding_partner_id = fields.Many2one("res.partner", string="Branding Partner")
    global_role = fields.Selection(
        [
            ("admin", "Admin"),
            ("installer", "Installer"),
            ("owner", "Owner"),
            ("guest", "Guest"),
        ],
        default="guest",
        required=True,
    )
    device_role_ids = fields.One2many(
        "openems.device_user_role", "user_id", string="Roles"
    )
    alerting_settings = fields.One2many(
        "openems.alerting", "user_id", string="Alerting"
    )
    openems_language = fields.Selection(
        [
            ("EN", "English"),
            ("DE", "German"),
            ("CZ", "Czech"),
            ("NL", "Dutch"),
            ("ES", "Spanish"),
            ("FR", "French"),
            ("HU", "Hungarian"),
            ("JA", "Japanese"),
        ],
        default="DE",
        required=True,
    )
    oauth_uid = fields.Char(index=True)
    settings = fields.Text("Custom Settings", readonly=True)

    def write(self, vals):
        if not any(key == "groups_id" or is_reified_group(key) for key in vals):
            return super().write(vals)
        readers = self.env["res.groups"]._get_openems_readers()
        result = super().write(vals)
        self.env["res.groups"]._unlink_alertings_of_former_readers(readers & self)
        return result

    def get_mapped_language(self):
        lang = self.env["res.lang"]
        if self.openems_language == "EN":
            return lang.search(["code", "=", "en_US"], limit=1)
        else:
            return lang.search(["code", "=", "de_DE"], limit=1)


class ResGroups(models.Model):
    _inherit = "res.groups"

    def write(self, vals):
        if "users" not in vals and "implied_ids" not in vals:
            return super().write(vals)
        readers = self._get_openems_readers()
        result = super().write(vals)
        self._unlink_alertings_of_former_readers(readers)
        return result

    @api.model
    def _get_openems_readers(self):
        # The group Manager implies Read access, so its members are users of
        # the reader group as well.
        return self.env.ref("openems.group_openems_reader").sudo().users

    @api.model
    def _unlink_alertings_of_former_readers(self, readers):
        """Remove the alerting entries that the given users, readers before a
        change of groups, no longer have the rights for."""
        former_readers = readers - self._get_openems_readers()
        if not former_readers:
            return
        # The allowed users of a device depend on the reader group, which the
        # computed field cannot declare, so its cached value is outdated here.
        self.env["openems.device"].invalidate_model(["alerting_user_ids"])
        former_readers.alerting_settings._unlink_without_rights()
