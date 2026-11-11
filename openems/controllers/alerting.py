import logging
from datetime import datetime
from enum import Enum

from odoo import fields, http
from odoo.http import request


class SumState(Enum):
    FAULT = 0
    WARNING = 1


class Message:
    sent_at: datetime
    edge_id: str
    user_logins: list[str]

    def __init__(self, sent_at: datetime, edge_id: str, user_logins: list[str]) -> None:
        self.sent_at = sent_at
        self.edge_id = edge_id
        self.user_logins = user_logins


class SumStateMessage(Message):
    state: SumState

    def __init__(
        self, sent_at: datetime, edge_id: str, user_logins: list[str], state: SumState
    ) -> None:
        super().__init__(sent_at, edge_id, user_logins)
        self.state = state


class Alerting(http.Controller):
    __logger = logging.getLogger("Alerting")

    @http.route(
        "/openems_backend/mail/alerting_sum_state",
        type="jsonrpc",
        auth="openems_backend",
    )
    def sum_state_alerting(self, sentAt: str, params: list[dict]) -> dict:
        msgs = self.__get_sum_state_params(sentAt, params)

        if len(msgs) == 0:
            self.__logger.error(
                "Scheduled SumState-Alerting-Mail without any recipients!!!"
            )
            return {
                "status": "error",
                "message": "No recipients for sum state alerting",
            }

        mails_sent = 0
        for msg in msgs:
            template = self.__get_template(msg.edge_id, "alerting_sum_state")
            mails_sent += self.__send_mails(
                template, msg, self.__mark_sum_state_notified
            )

        return {"status": "success", "mails_sent": mails_sent}

    @http.route(
        "/openems_backend/mail/alerting_offline", type="jsonrpc", auth="openems_backend"
    )
    def offline_alerting(self, sentAt: str, params: list[dict]) -> dict:
        msgs = self.__get_offline_params(sentAt, params)

        if len(msgs) == 0:
            self.__logger.error(
                "Scheduled Offline-Alerting-Mail without any recipients!!!"
            )
            return {"status": "error", "message": "No recipients for offline alerting"}

        mails_sent = 0

        for msg in msgs:
            template = self.__get_template(msg.edge_id, "alerting_offline")
            mails_sent += self.__send_mails(template, msg, self.__mark_offline_notified)

        return {"status": "success", "mails_sent": mails_sent}

    @staticmethod
    def __mark_sum_state_notified(role, at) -> None:
        role.write({"sum_state_last_notification": at})

    @staticmethod
    def __mark_offline_notified(role, at) -> None:
        role.write({"offline_last_notification": at})

    def __get_offline_params(self, sentAt, params) -> list[Message]:
        msgs = []
        sent = fields.Datetime.to_datetime(sentAt)
        for param in params:
            edge_id = param["edgeId"]
            recipients = param["recipients"]
            msgs.append(Message(sent, edge_id, recipients))
        return msgs

    def __get_sum_state_params(self, sentAt, params) -> list[SumStateMessage]:
        msgs = []
        sent = fields.Datetime.to_datetime(sentAt)
        for param in params:
            edge_id = param["edgeId"]
            recipients = param["recipients"]
            state = param["state"]
            msgs.append(SumStateMessage(sent, edge_id, recipients, state))
        return msgs

    def __get_template(self, device_id, name: str):
        brand, product_type = self.__get_device_data(device_id)
        if not brand:
            brand = self.__get_config("edge_oem", default="openems")
        oem = self.__get_oem(brand)
        return oem.mail_template(name, product_type)

    @staticmethod
    def __get_config(key, default=None):
        return request.env["ir.config_parameter"].sudo().get_str(key) or default

    @staticmethod
    def __get_oem(code):
        return request.env[f"openems.oem.{code}"]

    def __get_device_data(self, device_id) -> tuple[str | None, str | None]:
        if device_id:
            device = http.request.env["openems.device"].search_read(
                [("name", "=", device_id)], ["oem", "producttype"]
            )
            if len(device) > 0:
                return device[0]["oem"], device[0].get("producttype") or None
            self.__logger.warning(
                "No device with id '%s' found, using fallback oem", device_id
            )
        return None, None

    def __send_mails(self, template, msg: Message, update_func) -> int:
        roles = http.request.env["openems.alerting"].search(
            [("user_login", "in", msg.user_logins), ("device_id", "=", msg.edge_id)]
        )

        if not roles or len(roles) == 0:
            self.__logger.error(
                "No AlertingSettings found for edgeId[%s] and userLogins[%s]!!!",
                msg.edge_id,
                msg.user_logins,
            )
            return 0

        mails_sent = 0
        for role in roles:
            try:
                template.send_mail(res_id=role.id)
                update_func(role, msg.sent_at)
                mails_sent += 1
            except Exception as err:  # noqa: BLE001
                template_name = getattr(template, "name", template)
                self.__logger.error(
                    "[%s] Unable to send template[%s] to edgeUser[user=%s, edge=%s]",
                    err,
                    template_name,
                    role.id,
                    msg.edge_id,
                )
        return mails_sent
