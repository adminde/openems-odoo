from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestAccess(TransactionCase):
    """ir.access replaces ir.model.access and ir.rule since Odoo 20."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.Device = cls.env["openems.device"]
        cls.own, cls.alerted, cls.other = cls.Device.create(
            [{"comment": "own"}, {"comment": "alerted"}, {"comment": "other"}]
        )
        cls.user = new_test_user(cls.env, "openems_user", groups="base.group_user")
        cls.portal = new_test_user(
            cls.env, "openems_portal", groups="base.group_portal"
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
        cls.env["openems.device_user_role"].create(
            {"device_id": cls.own.id, "user_id": cls.user.id, "role": "owner"}
        )
        cls.env["openems.alerting"].create(
            {"device_id": cls.alerted.id, "user_id": cls.portal.id}
        )

    def _visible(self, user):
        return self.Device.with_user(user).search(
            [("id", "in", (self.own | self.alerted | self.other).ids)]
        )

    def test_user_sees_devices_with_role(self):
        self.assertEqual(self._visible(self.user), self.own)

    def test_portal_sees_devices_with_alerting(self):
        self.assertEqual(self._visible(self.portal), self.alerted)

    def test_reader_sees_all_devices(self):
        everything = self.own | self.alerted | self.other
        self.assertEqual(self._visible(self.reader), everything)

    def test_manager_may_write_but_user_not(self):
        self.other.with_user(self.manager).write({"comment": "changed"})
        self.assertEqual(self.other.comment, "changed")
        self.assertFalse(
            self.Device.with_user(self.user).has_access("write"),
        )
