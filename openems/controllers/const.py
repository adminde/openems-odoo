import base64

from odoo.tools.misc import file_path

OPENEMS_LOGO_BASE64 = base64.b64encode(
    open(file_path("openems/data/OpenEMS-Logo.jpg"), "rb").read()
)
