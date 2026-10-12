import logging

from odoo import Command, http
from odoo.http import request

_logger = logging.getLogger(__name__)

ROUTE = "/openems_backend/send_setup_protocol_email"
ROUTE_DEPRECATED = "/openems_backend/sendSetupProtocolEmail"


class SetupProtocol(http.Controller):
    @http.route([ROUTE, ROUTE_DEPRECATED], type="jsonrpc", auth="user")
    def index(self, setupProtocolId, edgeId):
        if request.httprequest.path == ROUTE_DEPRECATED:
            _logger.warning(
                "Deprecated route %s called, use %s instead", ROUTE_DEPRECATED, ROUTE
            )
        setup_protocol_model = request.env["openems.setup_protocol"]
        setup_protocol_record = setup_protocol_model.search_read(
            [("id", "=", setupProtocolId)]
        )
        if len(setup_protocol_record) != 1:
            raise ValueError("Setup protocol not found for id [" + edgeId + "]")

        device_model = request.env["openems.device"]
        device_rec = device_model.search_read([("name", "=", edgeId)])
        if len(device_rec) != 1:
            raise ValueError("Device not found for id [" + edgeId + "]")

        name = (
            "IBN-"
            + edgeId
            + "-"
            + setup_protocol_record[0]["create_date"].strftime("%d.%m.%Y")
            + ".pdf"
        )
        oem = device_rec[0]["oem"]
        if not oem:
            oem = self.__get_config("edge_oem", default="openems")
        report = self.__get_report(
            oem, device_rec[0]["producttype"], "action_setup_protocol_report"
        )
        data = report._render_qweb_pdf(report, [setupProtocolId])
        ibn_pdf = request.env["ir.attachment"].create(
            {
                "res_model": "openems.device",
                "res_id": device_rec[0]["id"],
                "name": name,
                "store_fname": name,
                # 'datas' was removed in Odoo 20 and is dropped silently
                "raw": data[0],
            }
        )

        templates = self.__get_templates(oem, device_rec[0]["producttype"])
        # The PDF goes onto the mail, not the template: writing the shared
        # template needs mail admin rights in Odoo 20 and changes it for all.
        # The footer logo is a static module path, not an attachment - adding
        # it here would make it a visible MIME part next to the PDF.
        email_values = {"attachment_ids": [Command.link(ibn_pdf.id)]}
        templates["installer"].send_mail(setupProtocolId, email_values=email_values)
        templates["customer"].send_mail(setupProtocolId, email_values=email_values)

        return {}

    @http.route(
        "/openems_backend/get_latest_setup_protocol", type="jsonrpc", auth="user"
    )
    def get_latest_setup_protocol(self, external_uid, edge_name):
        res_users = http.request.env["res.users"].sudo()
        user_rec = res_users.search_read(
            [("oauth_uid", "=", external_uid)],
            ["login"],
        )[0]

        # search for device
        device_model = request.env["openems.device"]
        device = device_model.with_user(user_rec["id"]).search(
            [("name", "=", edge_name)]
        )

        response = dict()
        if not len(device.setup_protocol_ids) > 0:
            return response

        latest_protocol = device.setup_protocol_ids[0]

        # build customer object
        customer = latest_protocol.customer_id
        customer_values = dict(
            {
                "firstname": customer["firstname"],
                "lastname": customer["lastname"],
                "email": customer["email"],
                "phone": customer["phone"],
                "address": {
                    "street": customer["street"],
                    "city": customer["city"],
                    "zip": customer["zip"],
                    "country": customer["country_id"]["name"],
                },
            }
        )

        # check company for customer
        customer_company = self.__get_company_name(customer)
        if customer_company:
            customer_values.update({"company": {"name": customer_company}})
        response.update({"customer": customer_values})

        # check different location is available
        location = latest_protocol["different_location_id"]
        if location:
            location_values = dict(
                {
                    "firstname": location["firstname"],
                    "lastname": location["lastname"],
                    "email": location["email"],
                    "phone": location["phone"],
                    "address": {
                        "street": location["street"],
                        "city": location["city"],
                        "zip": location["zip"],
                        "country": location["country_id"]["name"],
                    },
                }
            )

            # check company for different location
            different_location_company = self.__get_company_name(location)
            if different_location_company:
                location_values.update(
                    {"company": {"name": different_location_company}}
                )
            response.update({"location": location_values})

        # build items object
        items = list()
        for item in latest_protocol.item_ids:
            items.append(
                {
                    "view": item["view"],
                    "field": item["field"],
                    "category": item["category"],
                    "name": item["name"],
                    "value": item["value"],
                }
            )
        response.update({"items": items})

        return response

    @staticmethod
    def __get_company_name(partner):
        # Since Odoo 20 commercial_company_name is the name of the commercial
        # partner, i.e. the own name of a contact without company. The company
        # of a contact is its commercial partner, as in the OpenEMS Backend.
        if partner.commercial_partner_id == partner:
            return None
        return partner.commercial_company_name

    @classmethod
    def __get_report(cls, brand, product_type: str, name: str):
        if not brand:
            brand = cls.__get_config("edge_oem", default="openems")
        oem = cls.__get_oem(brand)
        return oem.report(name, product_type)

    @classmethod
    def __get_templates(cls, brand: str, product_type: str):
        if not brand:
            brand = cls.__get_config("edge_oem", default="openems")
        oem = cls.__get_oem(brand)
        templates = {
            "customer": oem.mail_template(
                "setup_protocol_email_customer", product_type
            ),
            "installer": oem.mail_template(
                "setup_protocol_email_installer", product_type
            ),
        }
        return templates

    @classmethod
    def __get_config(cls, key, default=None):
        return request.env["ir.config_parameter"].sudo().get_str(key) or default

    @classmethod
    def __get_oem(cls, code):
        return request.env[f"openems.oem.{code}"]
