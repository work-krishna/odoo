# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': "Order Confirmation by Phone",
    'version': '1.1',
    'category': 'Website/eCommerce',
    'summary': "Hold website orders until staff call the customer, confirm or cancel them with a reason, "
               "alert the team on duty, and show customers each step of their order.",
    'description': " ",  # Non-empty string to avoid loading the README file.
    'depends': [
        'website_sale',
        'sale_stock',
        'stock_delivery',
        'customer_notification',
        # Their customer texts move to Customer Notifications: this module takes their settings over.
        'sms_nestsms_sale',
        'sms_nestsms_payment',
        'sms_nestsms_stock',
    ],
    'data': [
        'security/ir.model.access.csv',
        'security/sale_order_confirmation_security.xml',

        'data/mail_activity_type_data.xml',
        'data/sale_order_reason_data.xml',
        'data/mail_template_data.xml',
        'data/sms_template_data.xml',
        'data/customer_notification_stage_data.xml',
        'data/ir_cron_data.xml',

        'wizard/sale_order_confirm_wizard_views.xml',
        'wizard/sale_order_cancel_wizard_views.xml',
        'wizard/sale_order_call_wizard_views.xml',
        'wizard/sale_mass_cancel_orders_views.xml',

        'views/sale_order_reason_views.xml',
        'views/sale_confirmation_alert_views.xml',
        'views/sale_order_views.xml',
        'views/res_config_settings_views.xml',
        'views/portal_templates.xml',
        'views/sale_order_confirmation_menus.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'sale_order_confirmation/static/src/scss/order_tracking.scss',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'author': "Krishna Kumar Sah",
    'license': 'LGPL-3',
}
