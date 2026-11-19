from odoo.exceptions import ValidationError
from odoo.addons.base.models.res_users import name_selection_groups
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestAlerting(TransactionCase):
    """Only users with rights on a device receive its alarms, and an alerting
    entry never grants rights of its own."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.Alerting = cls.env["openems.alerting"]
        cls.device = cls.env["openems.device"].create(
            {"name": "alerting_edge", "producttype": "openems-edge"}
        )
        cls.portal = new_test_user(
            cls.env, "alerting_portal", groups="base.group_portal"
        )
        cls.employee = new_test_user(
            cls.env, "alerting_employee", groups="base.group_user"
        )
        cls.reader = new_test_user(
            cls.env,
            "alerting_reader",
            groups="base.group_user,openems.group_openems_reader",
        )
        cls.manager = new_test_user(
            cls.env,
            "alerting_manager",
            groups="base.group_user,openems.group_openems_manager",
        )
        cls.reader_group = cls.env.ref("openems.group_openems_reader")
        cls.manager_group = cls.env.ref("openems.group_openems_manager")
        cls.role = cls.env["openems.device_user_role"].create(
            {"device_id": cls.device.id, "user_id": cls.portal.id, "role": "owner"}
        )

    def _alerting(self, user):
        return self.Alerting.create({"device_id": self.device.id, "user_id": user.id})

    def test_entry_without_role_grants_no_access(self):
        # The constraint refuses such an entry, so it is written past the ORM
        # to show that the record rules alone grant nothing for it.
        self.env.cr.execute(
            "INSERT INTO openems_alerting (device_id, user_id) VALUES (%s, %s)",
            (self.device.id, self.employee.id),
        )
        self.env.invalidate_all()
        self.assertTrue(self.device.alerting_settings.filtered("user_id"))
        self.assertFalse(
            self.env["openems.device"]
            .with_user(self.employee)
            .search([("id", "=", self.device.id)])
        )

    def test_users_with_rights_are_offered(self):
        allowed = self.device.alerting_user_ids
        self.assertIn(self.portal, allowed)
        self.assertIn(self.reader, allowed)
        self.assertIn(self.manager, allowed)
        self.assertNotIn(self.employee, allowed)

    def test_users_with_role_or_group_get_an_entry(self):
        for user in (self.portal, self.reader, self.manager):
            with self.subTest(user=user.login):
                self.assertTrue(self._alerting(user))

    def test_user_without_role_or_group_is_refused(self):
        with self.assertRaises(ValidationError):
            self._alerting(self.employee)
        entry = self._alerting(self.reader)
        with self.assertRaises(ValidationError):
            entry.user_id = self.employee

    def test_removing_the_role_removes_the_entry(self):
        entry = self._alerting(self.portal)
        self.role.unlink()
        self.assertFalse(entry.exists())

    def test_moving_the_role_removes_the_entry(self):
        entry = self._alerting(self.portal)
        self.role.user_id = self.employee
        self.assertFalse(entry.exists())

    def test_removing_the_role_keeps_the_entry_of_a_reader(self):
        role = self.env["openems.device_user_role"].create(
            {"device_id": self.device.id, "user_id": self.reader.id}
        )
        entry = self._alerting(self.reader)
        role.unlink()
        self.assertTrue(entry.exists())

    def test_removing_the_group_from_the_user_removes_the_entry(self):
        entry = self._alerting(self.reader)
        self.reader.groups_id = [Command.unlink(self.reader_group.id)]
        self.assertFalse(entry.exists())

    def test_clearing_the_group_in_the_user_form_removes_the_entry(self):
        entry = self._alerting(self.reader)
        field = name_selection_groups((self.reader_group | self.manager_group).ids)
        self.reader.write({field: False})
        self.assertFalse(entry.exists())

    def test_removing_the_user_from_the_group_removes_the_entry(self):
        entry = self._alerting(self.reader)
        self.reader_group.users = [Command.unlink(self.reader.id)]
        self.assertFalse(entry.exists())

    def test_removing_the_group_keeps_the_entry_of_a_user_with_role(self):
        self.env["openems.device_user_role"].create(
            {"device_id": self.device.id, "user_id": self.reader.id}
        )
        entry = self._alerting(self.reader)
        self.reader.groups_id = [Command.unlink(self.reader_group.id)]
        self.assertTrue(entry.exists())

    def test_removing_the_group_manager_keeps_the_entry_of_a_reader(self):
        user = new_test_user(
            self.env,
            "alerting_former_manager",
            groups="base.group_user,openems.group_openems_reader,"
            "openems.group_openems_manager",
        )
        entry = self._alerting(user)
        user.groups_id = [Command.unlink(self.manager_group.id)]
        self.assertTrue(entry.exists())
