# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': "NestSMS: Nepal Can Move Delivery Updates",
    'version': '1.2',
    'category': 'Inventory/Delivery',
    'summary': "Text customers through NestSMS when Nepal Can Move sends their parcel out for delivery, when a delivery attempt fails, and when it is delivered.",
    'depends': ['delivery_ncm', 'sms_nestsms'],
    'data': [
        'data/sms_template_data.xml',
        'views/delivery_carrier_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'auto_install': True,
    'author': "Krishna Kumar Sah",
    'license': 'LGPL-3',
}
