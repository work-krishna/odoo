# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': "Customer Notifications",
    'version': '1.0',
    'category': 'Sales/Sales',
    'summary': "Choose, for every order and delivery stage, whether customers get an email, an SMS and/or a mobile app notification.",
    'description': " ",  # Non-empty string to avoid loading the README file.
    'depends': ['mail', 'sms_nestsms'],
    'data': [
        'security/customer_notification_security.xml',
        'security/ir.model.access.csv',

        'data/ir_cron_data.xml',

        'views/customer_notification_views.xml',
        'views/customer_app_views.xml',
        'views/res_config_settings_views.xml',
        'views/customer_notification_menus.xml',
    ],
    'author': "Krishna Kumar Sah",
    'license': 'LGPL-3',
}
