import json

import requests

from odoo.tests import HttpCase, new_test_user, tagged

from .common import create_device_with_children


@tagged("post_install", "-at_install")
class TestBackendCaller(HttpCase):
    """Only the OpenEMS backend may call the routes that act for another user."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        # Like admin, as whom the backend signs in by default. set_user_settings
        # writes another user and needs the rights of the settings.
        cls.backend = new_test_user(
            cls.env,
            "openems_backend",
            groups="base.group_system,openems.group_openems_manager",
            oauth_uid="external-backend",
        )
        cls.owner = new_test_user(
            cls.env,
            "openems_owner",
            groups="base.group_portal",
            oauth_uid="external-owner",
        )
        cls.intruder = new_test_user(
            cls.env,
            "openems_intruder",
            groups="base.group_portal",
            oauth_uid="external-intruder",
        )
        cls.employee = new_test_user(
            cls.env,
            "openems_caller_employee",
            groups="base.group_user",
            oauth_uid="external-employee",
        )
        cls.records = create_device_with_children(cls.env, "edge1", cls.owner)
        cls.device = cls.records["device"]
        cls.routes = {
            "/openems_backend/info": {"external_uid": "external-owner"},
            "/openems_backend/get_edge_with_role": {
                "external_uid": "external-owner",
                "edge_id": cls.device.name,
            },
            "/openems_backend/get_edges": {
                "external_uid": "external-owner",
                "limit": 20,
                "page": 0,
            },
            "/openems_backend/get_latest_setup_protocol": {
                "external_uid": "external-owner",
                "edge_name": cls.device.name,
            },
            "/openems_backend/sendSetupProtocolEmail": {
                "setupProtocolId": cls.records["protocol"].id,
                "edgeId": cls.device.name,
            },
            "/openems_backend/send_setup_protocol_email": {
                "setupProtocolId": cls.records["protocol"].id,
                "edgeId": cls.device.name,
            },
            "/openems_backend/sendRegistrationEmail": {"userId": cls.owner.id},
            "/openems_backend/send_registration_email": {"userId": cls.owner.id},
            "/openems_backend/set_user_settings": {
                "userId": cls.owner.login,
                "settings": {"theme": "dark"},
            },
            "/openems_app_center/get_installed_apps": {},
            "/openems_app_center/get_possible_apps": {},
            "/openems_backend/mail/alerting_sum_state": {
                "sentAt": "2026-01-01 00:00:00",
                "params": [],
            },
            "/openems_backend/mail/alerting_offline": {
                "sentAt": "2026-01-01 00:00:00",
                "params": [],
            },
        }

    def _post(self, route, params):
        payload = {"jsonrpc": "2.0", "method": "call", "id": 0, "params": params}
        # Odoo refuses a caller during authentication, before it reads the body,
        # and closes the connection with the body unread. Windows then resets the
        # connection and at times drops the answer before the client has read it.
        for attempt in range(3):
            try:
                return self.url_open(
                    route,
                    data=json.dumps(payload),
                    headers={"Content-Type": "application/json"},
                )
            except (
                requests.exceptions.ConnectionError,
                requests.exceptions.ChunkedEncodingError,
            ):
                if attempt == 2:
                    raise

    def _assert_refused(self, user):
        self.authenticate(user.login, user.login)
        for route, params in self.routes.items():
            with (
                self.subTest(user=user.login, route=route),
                self.assertLogs("odoo.http", "WARNING"),
            ):
                response = self._post(route, params)
                error = response.json()["error"]
                self.assertEqual(error["data"]["name"], "odoo.exceptions.AccessDenied")
                self.assertNotIn(self.device.name, response.text)

    def test_portal_user_is_refused(self):
        self._assert_refused(self.intruder)

    def test_internal_user_without_group_is_refused(self):
        self._assert_refused(self.employee)

    def test_backend_reads_for_the_user(self):
        self.authenticate(self.backend.login, self.backend.login)
        info = self.make_jsonrpc_request(
            "/openems_backend/info", self.routes["/openems_backend/info"]
        )
        self.assertEqual(info["user"]["id"], self.owner.id)

        edge = self.make_jsonrpc_request(
            "/openems_backend/get_edge_with_role",
            self.routes["/openems_backend/get_edge_with_role"],
        )
        self.assertEqual(edge["name"], self.device.name)
        self.assertEqual(edge["role"], "owner")

        edges = self.make_jsonrpc_request(
            "/openems_backend/get_edges", self.routes["/openems_backend/get_edges"]
        )["devices"]
        self.assertEqual([edge["name"] for edge in edges], [self.device.name])

        protocol = self.make_jsonrpc_request(
            "/openems_backend/get_latest_setup_protocol",
            self.routes["/openems_backend/get_latest_setup_protocol"],
        )
        self.assertEqual(
            protocol["items"][0]["value"], self.records["protocol_item"].value
        )

    def test_backend_writes_settings_and_reads_apps(self):
        self.authenticate(self.backend.login, self.backend.login)
        result = self.make_jsonrpc_request(
            "/openems_backend/set_user_settings",
            self.routes["/openems_backend/set_user_settings"],
        )
        self.assertEqual(result["status"], "success")
        self.assertEqual(
            self.make_jsonrpc_request("/openems_app_center/get_installed_apps", {}),
            {"installedApps": []},
        )
        self.assertEqual(
            self.make_jsonrpc_request("/openems_app_center/get_possible_apps", {}),
            {"bundles": []},
        )

    def test_backend_reaches_the_mail_routes(self):
        self.authenticate(self.backend.login, self.backend.login)
        for route in (
            "/openems_backend/mail/alerting_sum_state",
            "/openems_backend/mail/alerting_offline",
        ):
            with self.subTest(route=route), self.assertLogs("Alerting", "ERROR"):
                result = self.make_jsonrpc_request(route, self.routes[route])
                self.assertEqual(result["status"], "error")
        self.assertEqual(
            self.make_jsonrpc_request(
                "/openems_backend/send_registration_email",
                self.routes["/openems_backend/send_registration_email"],
            ),
            {},
        )
