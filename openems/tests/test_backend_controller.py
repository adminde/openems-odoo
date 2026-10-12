from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestBackendController(HttpCase):
    """Endpoints the OpenEMS Backend calls over JSON-RPC."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager = new_test_user(
            cls.env,
            "openems_backend_manager",
            groups="base.group_user,openems.group_openems_manager",
            oauth_uid="external-manager",
        )
        cls.owner = new_test_user(
            cls.env,
            "openems_backend_owner",
            groups="base.group_portal",
            oauth_uid="external-owner",
        )
        cls.device = cls.env["openems.device"].create(
            {"comment": "edge", "producttype": "openems-edge"}
        )
        cls.env["openems.device_user_role"].create(
            {"device_id": cls.device.id, "user_id": cls.owner.id, "role": "owner"}
        )

    def setUp(self):
        super().setUp()
        self.authenticate(self.manager.login, self.manager.login)

    def test_info_reads_group_ids(self):
        result = self.make_jsonrpc_request(
            "/openems_backend/info", {"external_uid": "external-manager"}
        )
        self.assertEqual(result["user"]["global_role"], "admin")
        self.assertTrue(result["user"]["has_multiple_edges"])

        result = self.make_jsonrpc_request(
            "/openems_backend/info", {"external_uid": "external-owner"}
        )
        self.assertEqual(result["user"]["global_role"], "guest")
        self.assertFalse(result["user"]["has_multiple_edges"])

    def test_get_edge_with_role(self):
        result = self.make_jsonrpc_request(
            "/openems_backend/get_edge_with_role",
            {"external_uid": "external-owner", "edge_id": self.device.name},
        )
        self.assertEqual(result["name"], self.device.name)
        self.assertEqual(result["role"], "owner")
