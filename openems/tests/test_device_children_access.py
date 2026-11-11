from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

from .common import create_device_with_children

CHILD_MODELS = {
    "role": "openems.device_user_role",
    "alerting": "openems.alerting",
    "systemmessage": "openems.systemmessage",
    "configupdate": "openems.openemsconfigupdate",
    "protocol": "openems.setup_protocol",
    "protocol_lot": "openems.setup_protocol_production_lot",
    "protocol_item": "openems.setup_protocol_item",
    "lot": "stock.lot",
}


@tagged("post_install", "-at_install")
class TestDeviceChildrenAccess(TransactionCase):
    """Users without an OpenEMS group read the records of their own devices only."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.portal = new_test_user(
            cls.env, "openems_portal", groups="base.group_portal"
        )
        cls.other_portal = new_test_user(
            cls.env, "openems_other_portal", groups="base.group_portal"
        )
        cls.employee = new_test_user(
            cls.env, "openems_employee", groups="base.group_user"
        )
        cls.reader = new_test_user(
            cls.env,
            "openems_reader",
            groups="base.group_user,openems.group_openems_reader",
        )
        cls.manager = new_test_user(
            cls.env,
            "openems_manager",
            groups="base.group_user,openems.group_openems_manager",
        )
        cls.stock_user = new_test_user(
            cls.env, "openems_stock_user", groups="stock.group_stock_user"
        )
        cls.device_a = create_device_with_children(cls.env, "edge1", cls.portal)
        cls.device_b = create_device_with_children(
            cls.env, "edge2", cls.other_portal
        )
        # The employee holds a role on device A next to the portal user, so the
        # roles and alerting entries of the portal user stay foreign to them.
        cls.employee_role = cls.env["openems.device_user_role"].create(
            {
                "device_id": cls.device_a["device"].id,
                "user_id": cls.employee.id,
                "role": "guest",
            }
        )

    def _visible(self, user, key):
        records = self.device_a[key] | self.device_b[key]
        if key == "role":
            records |= self.employee_role
        return (
            self.env[CHILD_MODELS[key]]
            .with_user(user)
            .search([("id", "in", records.ids)])
        )

    def test_portal_user_reads_only_own_device(self):
        devices = self.device_a["device"] | self.device_b["device"]
        self.assertEqual(
            self.env["openems.device"]
            .with_user(self.portal)
            .search([("id", "in", devices.ids)]),
            self.device_a["device"],
        )
        for key in CHILD_MODELS:
            with self.subTest(model=CHILD_MODELS[key]):
                self.assertEqual(self._visible(self.portal, key), self.device_a[key])

    def test_portal_user_cannot_read_foreign_records(self):
        for key in CHILD_MODELS:
            with self.subTest(model=CHILD_MODELS[key]):
                record = self.device_b[key].with_user(self.portal)
                with self.assertRaises(AccessError):
                    record.read(["display_name"])

    def test_portal_user_reads_protocol_through_device(self):
        # The records were created as superuser, whose cache holds every child. A
        # request starts with an empty cache and fetches them as the user.
        self.env.invalidate_all()
        device = self.device_a["device"].with_user(self.portal)
        self.assertEqual(device.setup_protocol_ids, self.device_a["protocol"])
        self.assertEqual(
            device.setup_protocol_ids.item_ids, self.device_a["protocol_item"]
        )
        # The roles of a readable device list the ids of the roles of other users
        # too, but their contents stay closed to the portal user.
        self.assertIn(self.device_a["role"], device.user_role_ids)
        foreign = device.user_role_ids - self.device_a["role"]
        self.assertEqual(foreign, self.employee_role.with_user(self.portal))
        with self.assertRaises(AccessError):
            foreign.read(["role"])

    def test_internal_user_without_group_behaves_like_portal_user(self):
        for key in CHILD_MODELS:
            with self.subTest(model=CHILD_MODELS[key]):
                expected = self.device_a[key]
                if key == "role":
                    expected = self.employee_role
                elif key == "alerting":
                    expected = self.env["openems.alerting"]
                self.assertEqual(self._visible(self.employee, key), expected)

    def test_readers_and_managers_read_everything(self):
        for user in (self.reader, self.manager):
            for key in CHILD_MODELS:
                with self.subTest(user=user.login, model=CHILD_MODELS[key]):
                    expected = self.device_a[key] | self.device_b[key]
                    if key == "role":
                        expected |= self.employee_role
                    self.assertEqual(self._visible(user, key), expected)

    def test_inventory_users_read_every_serial_number(self):
        self.assertEqual(
            self._visible(self.stock_user, "lot"),
            self.device_a["lot"] | self.device_b["lot"],
        )
