import re
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDevice(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.Device = cls.env["openems.device"]

    def test_batch_create_generates_unique_credentials(self):
        # Brand modules (e.g. oros_system) change the default OEM via the
        # edge_oem parameter, so the brand is set explicitly.
        devices = self.Device.create(
            [{"comment": "A", "oem": "openems"}, {"comment": "B", "oem": "openems"}]
        )
        self.assertEqual(len(set(devices.mapped("name"))), 2)
        for device in devices:
            self.assertRegex(device.name, r"^edge\d+$")
            self.assertTrue(device.apikey.startswith("openems_prod_"))
            self.assertEqual(len(device.apikey), 128)
            self.assertTrue(
                re.match(r"^([A-Z0-9]{4}-){3}[A-Z0-9]{4}$", device.setup_password)
            )

    def test_api_key_carries_the_brand_of_the_oem(self):
        # Model names allow no hyphen, so the brand of the key can differ from
        # the code of the OEM.
        brand = type(self.env["openems.oem.openems"])
        with patch.object(brand, "api_key_brand", return_value="open-ems"):
            device = self.Device.create({"comment": "D", "oem": "openems"})
        self.assertTrue(device.apikey.startswith("open-ems_prod_"))
        self.assertEqual(len(device.apikey), 128)

    def test_constraint_names_are_kept(self):
        # Databases created with the former _sql_constraints carry these
        # names; models.Constraint must match them to not add duplicates.
        self.env.cr.execute(
            "SELECT conname FROM pg_constraint WHERE conname IN %s",
            (
                (
                    "openems_device_unique_name",
                    "openems_device_unique_stock_production_lot_id",
                    "openems_device_user_role_device_user_uniq",
                    "openems_alerting_device_user_uniq",
                ),
            ),
        )
        self.assertEqual(len(self.env.cr.fetchall()), 4)

    def test_monitoring_url_reads_config_parameter(self):
        self.env["ir.config_parameter"].sudo().set_str(
            "edge_monitoring_url", "https://monitoring.example/device"
        )
        device = self.Device.create({"comment": "C"})
        self.assertEqual(
            device.monitoring_url,
            f"https://monitoring.example/device/{device.name}/live",
        )
