from odoo import models
from odoo.exceptions import AccessDenied
from odoo.http import request

# The OpenEMS backend signs in as a user of this group, admin by default, and the
# group already reads and writes every device with its roles, alerting entries and
# setup protocols. The routes therefore expose nothing to its members that they could
# not read anyway.
BACKEND_GROUP = "openems.group_openems_manager"


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _auth_method_openems_backend(cls, routing):
        """Admit only the OpenEMS backend to a route with auth="openems_backend".

        These routes act for the user or device named in their parameters and read
        with sudo, so any other signed in user could read the devices and roles of
        another person or send mails in their name.
        """
        # Through auth="user", so that the session checks Odoo ties to it run too.
        cls._authenticate_explicit(dict(routing, auth="user"))
        if not request.env.user.has_group(BACKEND_GROUP):
            raise AccessDenied()
