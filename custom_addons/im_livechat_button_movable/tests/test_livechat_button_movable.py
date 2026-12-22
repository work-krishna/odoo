import unittest

from odoo.fields import Command
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestLivechatButtonMovable(HttpCase):
    browser_size = '412x860'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if cls.env['ir.module.module']._get('website_livechat').state != 'installed':
            raise unittest.SkipTest("The website's chat button needs website_livechat")
        operator = cls.env['res.users'].create({
            'name': 'Movable Operator',
            'login': 'movable_operator',
            'group_ids': [Command.set(cls.env.ref('base.group_user').ids)],
        })
        channel = cls.env['im_livechat.channel'].create({
            'name': 'Movable button',
            'button_text': 'Need help? Chat with us.',
            'user_ids': [Command.set(operator.ids)],
        })
        cls.env['im_livechat.channel.rule'].create({
            'channel_id': channel.id,
            'action': 'display_button_and_text',
        })
        cls.env.ref('website.default_website').channel_id = channel
        cls.env['mail.presence']._update_presence(operator)

    def test_button_movable(self):
        self.start_tour('/contactus', 'im_livechat_button_movable')
