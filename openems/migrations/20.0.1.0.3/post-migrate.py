from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Remove the alerting entries of users who have neither a role on the
    device nor the group Manager or Read access, since such entries no longer
    grant access and may no longer receive alarms."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["openems.alerting"].search([])._unlink_without_rights()
