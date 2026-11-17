from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestBackendController(HttpCase):
    """Endpoints the OpenEMS Backend calls over JSON-RPC."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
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
            {"comment": "edge", "producttype": "openems-edge", "oem": "openems"}
        )
        cls.env["openems.device_user_role"].create(
            {"device_id": cls.device.id, "user_id": cls.owner.id, "role": "owner"}
        )

    def setUp(self):
        super().setUp()
        self.authenticate(self.manager.login, self.manager.login)

    def _get_edges(self, **params):
        params.setdefault("external_uid", "external-manager")
        params.setdefault("limit", 20)
        params.setdefault("page", 0)
        return self.make_jsonrpc_request("/openems_backend/get_edges", params)[
            "devices"
        ]

    def test_info_reads_groups(self):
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

    def test_info_reads_implied_groups(self):
        implying = self.env["res.groups"].create(
            {
                "name": "Implies OpenEMS Manager",
                "implied_ids": [
                    Command.link(self.env.ref("openems.group_openems_manager").id)
                ],
            }
        )
        new_test_user(
            self.env,
            "openems_backend_implied",
            groups="base.group_user",
            oauth_uid="external-implied",
            group_ids=[self.env.ref("base.group_user").id, implying.id],
        )
        result = self.make_jsonrpc_request(
            "/openems_backend/info", {"external_uid": "external-implied"}
        )
        self.assertEqual(result["user"]["global_role"], "admin")
        self.assertTrue(result["user"]["has_multiple_edges"])

    def test_get_edge_with_role(self):
        result = self.make_jsonrpc_request(
            "/openems_backend/get_edge_with_role",
            {"external_uid": "external-owner", "edge_id": self.device.name},
        )
        self.assertEqual(result["name"], self.device.name)
        self.assertEqual(result["role"], "owner")
        self.assertEqual(result["producttype"], "OpenEMS Edge")

    def _role(self, external_uid):
        result = self.make_jsonrpc_request(
            "/openems_backend/get_edge_with_role",
            {"external_uid": external_uid, "edge_id": self.device.name},
        )
        edges = self._get_edges(external_uid=external_uid, query=self.device.name)
        roles = [edge["role"] for edge in edges if edge["name"] == self.device.name]
        self.assertEqual(roles, [result["role"]])
        return result["role"]

    def test_role_without_device_role_falls_back_to_global_role(self):
        new_test_user(
            self.env,
            "openems_backend_reader",
            groups="base.group_user,openems.group_openems_reader",
            oauth_uid="external-reader",
            global_role="installer",
        )
        self.assertEqual(self._role("external-reader"), "installer")
        self.assertEqual(self._role("external-manager"), "admin")

    def test_device_role_comes_before_groups_and_global_role(self):
        self.manager.global_role = "owner"
        self.env["openems.device_user_role"].create(
            {"device_id": self.device.id, "user_id": self.manager.id, "role": "guest"}
        )
        self.owner.global_role = "installer"
        self.assertEqual(self._role("external-manager"), "guest")
        self.assertEqual(self._role("external-owner"), "owner")

    def test_alerting_entry_without_role_returns_no_edge(self):
        alerted = new_test_user(
            self.env,
            "openems_backend_alerted",
            groups="base.group_portal",
            oauth_uid="external-alerted",
        )
        # The constraint refuses this entry, so it is written past the ORM.
        self.env.cr.execute(
            "INSERT INTO openems_alerting (device_id, user_id) VALUES (%s, %s)",
            (self.device.id, alerted.id),
        )
        self.assertEqual(self._get_edges(external_uid="external-alerted"), [])
        result = self.make_jsonrpc_request(
            "/openems_backend/get_edge_with_role",
            {"external_uid": "external-alerted", "edge_id": self.device.name},
        )
        self.assertEqual(result, {})

    def test_get_edges_query_order_and_pages(self):
        devices = self.env["openems.device"].create(
            [
                {
                    "comment": f"port-test {letter}",
                    "producttype": "openems-edge",
                    "oem": "openems",
                }
                for letter in "ABC"
            ]
        )
        newest_first = devices.sorted("name_number", reverse=True).mapped("name")
        order = {"orderState": [{"field": "id", "sortOrder": "DESC"}]}

        first = self._get_edges(query="port-test", limit=2, searchParams=order)
        second = self._get_edges(query="port-test", limit=2, page=1, searchParams=order)
        self.assertEqual([d["name"] for d in first + second], newest_first)
        self.assertEqual(len(first), 2)
        for device in first + second:
            self.assertEqual(device["role"], "admin")

    def test_get_edges_filters_sum_state(self):
        devices = self.env["openems.device"].create(
            [
                {"comment": "state-test ok", "openems_sum_state_level": "ok"},
                {"comment": "state-test fault", "openems_sum_state_level": "fault"},
            ]
        )
        result = self._get_edges(
            query="state-test", searchParams={"sumState": ["FAULT"]}
        )
        self.assertEqual([d["name"] for d in result], devices[1:].mapped("name"))

    def test_get_edges_tolerates_unknown_product_type(self):
        unknown, empty = self.env["openems.device"].create(
            [{"comment": "type-test unknown"}, {"comment": "type-test empty"}]
        )
        # The OpenEMS Backend writes producttype directly into the database.
        self.env.cr.execute(
            "UPDATE openems_device SET producttype = %s WHERE id = %s",
            ("no-such-type", unknown.id),
        )
        self.env.invalidate_all()
        result = {d["name"]: d for d in self._get_edges(query="type-test")}
        self.assertEqual(result[unknown.name]["producttype"], "no-such-type")
        self.assertEqual(result[empty.name]["producttype"], "")

    def test_latest_setup_protocol_company(self):
        company = self.env["res.partner"].create({"name": "Oros Test GmbH"})
        employee = self.env["res.partner"].create(
            {"name": "Erika Muster", "parent_id": company.id}
        )
        person = self.env["res.partner"].create({"name": "Max Muster"})
        self.env["openems.setup_protocol"].create(
            {
                "device_id": self.device.id,
                "customer_id": person.id,
                "different_location_id": employee.id,
            }
        )
        result = self.make_jsonrpc_request(
            "/openems_backend/get_latest_setup_protocol",
            {"external_uid": "external-manager", "edge_name": self.device.name},
        )
        self.assertNotIn("company", result["customer"])
        self.assertEqual(result["location"]["company"]["name"], "Oros Test GmbH")

    def test_setup_protocol_mail_attaches_pdf(self):
        installer = self.env["res.partner"].create(
            {"name": "Ina Stallateur", "email": "installer@example.com"}
        )
        customer = self.env["res.partner"].create(
            {"name": "Kai Kunde", "email": "customer@example.com"}
        )
        protocol = self.env["openems.setup_protocol"].create(
            {
                "device_id": self.device.id,
                "customer_id": customer.id,
                "installer_id": installer.id,
            }
        )
        self.make_jsonrpc_request(
            "/openems_backend/send_setup_protocol_email",
            {"setupProtocolId": protocol.id, "edgeId": self.device.name},
        )
        attachment = self.env["ir.attachment"].search(
            [
                ("res_model", "=", "openems.device"),
                ("res_id", "=", self.device.id),
                ("name", "=like", "IBN-%.pdf"),
            ]
        )
        self.assertEqual(len(attachment), 1)
        # Odoo 20 drops 'datas' silently, the content has to arrive in 'raw'
        self.assertTrue(attachment.raw)
        # The PDF is attached to both mails, the shared templates stay as
        # they are
        mails = self.env["mail.mail"].search([("attachment_ids", "in", attachment.ids)])
        self.assertEqual(len(mails), 2)
        for name in ("setup_protocol_email_customer", "setup_protocol_email_installer"):
            self.assertNotIn(attachment, self.env.ref(f"openems.{name}").attachment_ids)
