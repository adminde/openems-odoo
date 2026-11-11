import json
import logging

from odoo import http
from odoo.http import request

ROUTE = "/openems_backend/send_registration_email"
ROUTE_DEPRECATED = "/openems_backend/sendRegistrationEmail"


class User(http.Controller):
    __logger = logging.getLogger(__name__)

    @http.route([ROUTE, ROUTE_DEPRECATED], type="jsonrpc", auth="openems_backend")
    def index(self, userId, password=None, oem: str = ""):
        if request.httprequest.path == ROUTE_DEPRECATED:
            self.__logger.warning(
                "Deprecated route %s called, use %s instead", ROUTE_DEPRECATED, ROUTE
            )
        user_model = request.env["res.users"]
        user_record = user_model.search_read([("id", "=", userId)], ["partner_id"])
        if len(user_record) != 1:
            raise ValueError("User not found for id [" + userId + "]")

        partner = user_record[0]
        partner_id = partner.get("partner_id")
        if partner_id is None:
            raise ValueError("User has no partner")

        if password is None:
            password = "*****"
        # load template
        template = self.__get_template(oem)
        # Passed as kwargs, not as a dict: a positional dict replaces the whole
        # context instead of extending it, dropping lang/tz for the rendering.
        template.with_context(password=password).send_mail(res_id=partner_id[0])
        return {}

    @http.route(
        "/openems_backend/set_user_settings", type="jsonrpc", auth="openems_backend"
    )
    def set_user_settings(self, userId, settings):
        user = request.env["res.users"].search([("login", "=", userId)], limit=1)
        if not user:
            self.__logger.warning("Unable to set settings for userId=%s", userId)
            return {
                "status": "error",
                "message": f"Unable to set settings for userId={userId}",
            }

        _settings = {}
        if user.settings:
            try:
                _settings = json.loads(user.settings)
            except (json.JSONDecodeError, TypeError):
                self.__logger.warning(
                    "Invalid existing settings JSON for userId=%s, overwriting", userId
                )

        _settings.update(settings)
        user.write({"settings": json.dumps(_settings)})
        return {"status": "success", "settings": _settings}

    @classmethod
    def __get_template(cls, brand: str):
        if not brand:
            brand = cls.__get_config("edge_oem", default="openems")
        return cls.__get_oem(brand).mail_template("registration_email")

    @classmethod
    def __get_config(cls, key, default=None):
        return request.env["ir.config_parameter"].sudo().get_str(key) or default

    @classmethod
    def __get_oem(cls, code):
        return request.env[f"openems.oem.{code}"]
