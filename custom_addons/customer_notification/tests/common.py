# Part of Odoo. See LICENSE file for full copyright and licensing details.

import json
from unittest.mock import patch

import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from odoo.tests import TransactionCase

from odoo.addons.customer_notification.tools import fcm
from odoo.addons.sms_nestsms.tests.common import patch_nestsms

SEND_URL = fcm.SEND_URL.format(project='flagship-app')


def json_response(status, data):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(data).encode()
    response.headers['Content-Type'] = 'application/json'
    return response


def service_account_key():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ).decode()
    return json.dumps({
        'type': 'service_account',
        'project_id': 'flagship-app',
        'private_key_id': 'key-1',
        'private_key': pem,
        'client_email': 'push@flagship-app.iam.gserviceaccount.com',
        'token_uri': 'https://oauth2.googleapis.com/token',
    })


class FakeGoogle:
    """Stands in for `requests.post` in the Firebase client: Google's token service, then
    Firebase's send endpoint answering from `send_replies` (then 200)."""

    def __init__(self):
        self.sent = []
        self.token_requests = 0
        self.send_replies = []
        self.dead_tokens = set()

    def __call__(self, url, **kwargs):
        if url.startswith('https://oauth2.googleapis.com/'):
            self.token_requests += 1
            return json_response(200, {'access_token': f'access-{self.token_requests}', 'expires_in': 3600})
        if url == SEND_URL:
            message = kwargs['json']['message']
            self.sent.append(message)
            if message['token'] in self.dead_tokens:
                return json_response(404, {'error': {
                    'status': 'NOT_FOUND', 'message': "Requested entity was not found.",
                    'details': [{'errorCode': 'UNREGISTERED'}],
                }})
            if self.send_replies:
                reply = self.send_replies.pop(0)
                if isinstance(reply, Exception):
                    raise reply
                return reply
            return json_response(200, {'name': f'projects/flagship-app/messages/{len(self.sent)}'})
        raise AssertionError(f"Unexpected request to {url}")


class CustomerNotificationCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            'sms_nestsms_api_key': 'nsms_live_test',
            'sms_brand_name': 'Flagship-Store',
            'country_id': cls.env.ref('base.np').id,
        })
        cls.customer = cls.env['res.partner'].create({
            'name': "Sita Gurung",
            'email': 'sita@example.com',
            'phone': '+977 984-1234567',
            'country_id': cls.env.ref('base.np').id,
        })
        cls.mail_template = cls.env['mail.template'].create({
            'name': "Test: welcome",
            'model_id': cls.env.ref('base.model_res_partner').id,
            'subject': "Welcome {{ object.name }}",
            'body_html': "<p>Hello <t t-out=\"object.name\"/></p>",
            'use_default_to': True,
        })
        cls.sms_template = cls.env['sms.template'].create({
            'name': "Test: welcome",
            'model_id': cls.env.ref('base.model_res_partner').id,
            'body': "Flagship-Store: Hello {{ object.name }}",
        })
        cls.stage = cls.env['customer.notification.stage'].create({
            'name': "Welcome",
            'code': 'test_welcome',
            'category': "Test",
            'model': 'res.partner',
            'max_per_record': 2,
            'default_email': True,
            'default_mail_template_id': cls.mail_template.id,
            'default_sms': True,
            'default_sms_template_id': cls.sms_template.id,
            'default_app': True,
            'default_app_title': "Hi {{ object.name }}",
            'default_app_body': "Welcome to the shop.",
        })
        cls.user = cls.env['res.users'].create({
            'login': 'sita',
            'password': 'sita-secret-1234',
            'partner_id': cls.customer.id,
            'group_ids': [(6, 0, [cls.env.ref('base.group_portal').id])],
        })

    def setUp(self):
        super().setUp()
        self.nestsms = patch_nestsms(self)
        self.google = FakeGoogle()
        self.startPatcher(patch.object(fcm.requests, 'post', side_effect=self.google))
        fcm._token_cache.clear()

    def _notify(self, **kwargs):
        return self.customer._customer_notify('test_welcome', partner=self.customer, **kwargs)

    def _send(self):
        self.env['customer.notification.log']._cron_send_queued()

    def _enable_push(self):
        self.company.write({
            'customer_app_fcm_project_id': 'flagship-app',
            'customer_app_fcm_credentials': service_account_key(),
        })
