from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestChatbotKnownCustomer(HttpCase):
    """A script shaped like a lead bot: free question, then email, then phone, then thanks."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.script = cls.env['chatbot.script'].create({'title': 'Shop Bot'})
        cls.step_question, cls.step_email, cls.step_phone, cls.step_thanks = (
            cls.env['chatbot.script.step'].create([
                {'chatbot_script_id': cls.script.id, 'step_type': 'free_input_multi',
                 'message': 'How may we help you today?'},
                {'chatbot_script_id': cls.script.id, 'step_type': 'question_email',
                 'message': 'Your email address, please?'},
                {'chatbot_script_id': cls.script.id, 'step_type': 'question_phone',
                 'message': 'Your mobile number, please?'},
                {'chatbot_script_id': cls.script.id, 'step_type': 'text',
                 'message': 'Thank you, we will contact you soon.'},
            ])
        )
        cls.livechat_channel = cls.env['im_livechat.channel'].create({
            'name': 'Shop Chat',
            'rule_ids': [Command.create({'chatbot_script_id': cls.script.id})],
        })

    def _customer(self, login, **values):
        return new_test_user(self.env, login=login, password=f'{login}-Pass-1',
                             groups='base.group_portal', **values)

    def _sign_in(self, user):
        self.authenticate(user.login, f'{user.login}-Pass-1')

    def _start_chat(self, script=None, livechat_channel=None):
        data = self.make_jsonrpc_request('/im_livechat/get_session', {
            'channel_id': (livechat_channel or self.livechat_channel).id,
            'chatbot_script_id': (script or self.script).id,
        })
        return self.env['discuss.channel'].sudo().browse(data['channel_id'])

    def _answer(self, channel, body, email=False):
        self.make_jsonrpc_request('/mail/message/post', {
            'thread_model': 'discuss.channel',
            'thread_id': channel.id,
            'post_data': {'body': body, 'message_type': 'comment', 'subtype_xmlid': 'mail.mt_comment'},
        })
        if email:
            self.make_jsonrpc_request('/chatbot/step/validate_email', {'channel_id': channel.id})
        self.make_jsonrpc_request('/chatbot/step/trigger', {'channel_id': channel.id})

    def test_signed_in_customer_with_email_and_phone_skips_both(self):
        self._sign_in(self._customer('known_full', email='full@example.com', phone='9800000001'))
        channel = self._start_chat()
        self._answer(channel, 'Is the phone in stock?')
        self.assertEqual(channel.chatbot_current_step_id, self.step_thanks)

    def test_signed_in_customer_without_phone_is_asked_only_the_phone(self):
        self._sign_in(self._customer('known_email', email='email@example.com', phone=False))
        channel = self._start_chat()
        self._answer(channel, 'Is the phone in stock?')
        self.assertEqual(channel.chatbot_current_step_id, self.step_phone)

    def test_signed_in_customer_without_valid_email_is_asked_and_it_is_saved(self):
        customer = self._customer('known_noemail', email='not an email', phone='9800000002')
        self._sign_in(customer)
        channel = self._start_chat()
        self._answer(channel, 'Is the phone in stock?')
        self.assertEqual(channel.chatbot_current_step_id, self.step_email)
        self._answer(channel, 'given@example.com', email=True)
        # Their phone is on the account, so the phone question is skipped too.
        self.assertEqual(channel.chatbot_current_step_id, self.step_thanks)

    def test_visitor_not_signed_in_is_asked_everything(self):
        channel = self._start_chat()
        self._answer(channel, 'Is the phone in stock?')
        self.assertEqual(channel.chatbot_current_step_id, self.step_email)
        self._answer(channel, 'visitor@example.com', email=True)
        self.assertEqual(channel.chatbot_current_step_id, self.step_phone)
        self._answer(channel, '9800000003')
        self.assertEqual(channel.chatbot_current_step_id, self.step_thanks)

    def test_lead_gets_the_account_email(self):
        step_types = dict(self.env['chatbot.script.step']._fields['step_type']._description_selection(self.env))
        if 'create_lead' not in step_types:
            self.skipTest('crm_livechat is not installed')
        script = self.env['chatbot.script'].create({'title': 'Lead Bot'})
        _question, _email, step_lead = self.env['chatbot.script.step'].create([
            {'chatbot_script_id': script.id, 'step_type': 'free_input_multi',
             'message': 'How may we help you today?'},
            {'chatbot_script_id': script.id, 'step_type': 'question_email',
             'message': 'Your email address, please?'},
            {'chatbot_script_id': script.id, 'step_type': 'create_lead',
             'message': 'Thank you, we will contact you soon.'},
        ])
        livechat_channel = self.env['im_livechat.channel'].create({
            'name': 'Lead Chat',
            'rule_ids': [Command.create({'chatbot_script_id': script.id})],
        })
        customer = self._customer('known_lead', email='lead@example.com', phone='9800000004')
        self._sign_in(customer)
        channel = self._start_chat(script, livechat_channel)
        self._answer(channel, 'I want to buy two phones')
        self.assertEqual(channel.chatbot_current_step_id, step_lead)
        lead = self.env['crm.lead'].sudo().search([('origin_channel_id', '=', channel.id)])
        self.assertEqual(lead.partner_id, customer.partner_id)
        self.assertEqual(lead.email_from, 'lead@example.com')
        self.assertEqual(lead.phone, '9800000004')
