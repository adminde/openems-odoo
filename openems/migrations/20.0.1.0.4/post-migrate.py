from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Remove the alerting entries of users who lost the group Manager or Read
    access before group changes removed such entries, so that they no longer
    receive the alarms of devices they have no role on."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["openems.alerting"].search([])._unlink_without_rights()
