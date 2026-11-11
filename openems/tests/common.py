def create_device_with_children(env, name, user):
    """Create a device on which ``user`` holds a role, with one record of every
    model that belongs to a device."""
    product = env["product.product"].create(
        {
            "name": f"{name} product",
            "type": "consu",
            "is_storable": True,
            "tracking": "serial",
        }
    )
    lot = env["stock.lot"].create({"name": f"{name}-lot", "product_id": product.id})
    device = env["openems.device"].create(
        {
            "name": name,
            "comment": name,
            "producttype": "openems-edge",
            "stock_production_lot_id": lot.id,
        }
    )
    protocol = env["openems.setup_protocol"].create(
        {"device_id": device.id, "customer_id": user.partner_id.id}
    )
    return {
        "device": device,
        "role": env["openems.device_user_role"].create(
            {"device_id": device.id, "user_id": user.id, "role": "owner"}
        ),
        "alerting": env["openems.alerting"].create(
            {"device_id": device.id, "user_id": user.id}
        ),
        "systemmessage": env["openems.systemmessage"].create(
            {"device_id": device.id, "text": name}
        ),
        "configupdate": env["openems.openemsconfigupdate"].create(
            {"device_id": device.id, "teaser": name}
        ),
        "protocol": protocol,
        "protocol_lot": env["openems.setup_protocol_production_lot"].create(
            {"setup_protocol_id": protocol.id, "name": name}
        ),
        "protocol_item": env["openems.setup_protocol_item"].create(
            {"setup_protocol_id": protocol.id, "name": name, "value": name}
        ),
        "lot": lot,
    }
