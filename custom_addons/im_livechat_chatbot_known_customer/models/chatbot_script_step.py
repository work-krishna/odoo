from odoo import models
from odoo.tools import email_normalize


class ChatbotScriptStep(models.Model):
    _inherit = 'chatbot.script.step'

    def _fetch_next_step(self, selected_answer_ids):
        next_step = super()._fetch_next_step(selected_answer_ids)
        if next_step and next_step._is_answered_by_customer_account():
            # Called on the skipped step, so several known questions in a row are all skipped.
            return next_step._fetch_next_step(selected_answer_ids)
        return next_step

    def _is_answered_by_customer_account(self):
        """Whether the signed-in visitor's account already holds what this question asks for."""
        self.ensure_one()
        user = self.env.user
        if user._is_public():
            return False
        if self.step_type == 'question_email':
            return bool(email_normalize(user.partner_id.email))
        if self.step_type == 'question_phone':
            return bool(user.partner_id.phone)
        return False
