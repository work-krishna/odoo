# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': "Order Tracking: Nepal Can Move",
    'version': '1.0',
    'category': 'Inventory/Delivery',
    'summary': "Nepal Can Move's progress as steps of the customer's order tracker, with a customer "
               "notification for each (picked up, on the way, at the branch, out for delivery, "
               "delivery attempt failed, delivered, returning).",
    'description': " ",  # Non-empty string to avoid loading the README file.
    'depends': [
        'sale_order_confirmation',
        'delivery_ncm',
        # Its texts move to Customer Notifications: this module takes their switches over.
        'sms_nestsms_ncm',
    ],
    'data': [
        'data/mail_template_data.xml',
        'data/sms_template_data.xml',
        'data/customer_notification_stage_data.xml',
        'views/delivery_carrier_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'auto_install': True,
    'author': "Krishna Kumar Sah",
    'license': 'LGPL-3',
}
