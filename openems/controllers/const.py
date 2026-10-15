import base64

from odoo.tools.misc import file_path

with open(file_path("openems/data/OpenEMS-Logo.jpg"), "rb") as logo:
    OPENEMS_LOGO_BASE64 = base64.b64encode(logo.read())
