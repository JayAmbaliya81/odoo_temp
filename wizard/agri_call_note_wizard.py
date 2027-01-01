from markupsafe import Markup

from odoo import _, fields, models


CALL_OUTCOME_SELECTION = [
    ('connected', 'Connected - Details Confirmed'),
    ('missed', 'Missed Call / No Answer'),
    ('callback', 'Callback Requested'),
    ('whatsapp_voice', 'WhatsApp Voice Note Reviewed'),
    ('reschedule', 'Date / Time Reschedule Requested'),
]


class AgriCallNoteWizard(models.TransientModel):
    _name = 'agri.call.note.wizard'
    _description = 'Log Follow-up Call Note'

    booking_id = fields.Many2one(
        'dharti.booking',
        string='Booking',
        required=True,
        ondelete='cascade',
    )
    call_outcome = fields.Selection(
        CALL_OUTCOME_SELECTION,
        string='Call Outcome',
        required=True,
        default='connected',
    )
    note = fields.Text(string='Follow-up Call Notes', required=True)

    def action_log_note(self):
        self.ensure_one()
        outcome_label = dict(CALL_OUTCOME_SELECTION).get(self.call_outcome, self.call_outcome)
        body_html = Markup(
            '<p><strong>Follow-up Call Note ({outcome})</strong></p>'
            '<p style="white-space: pre-line;">{note}</p>'
        ).format(outcome=outcome_label, note=self.note)

        self.booking_id.message_post(
            body=body_html,
            subject=_('Follow-up Call Note - %s', self.booking_id.name),
            message_type='comment',
            subtype_xmlid='mail.mt_note',
        )
        return {'type': 'ir.actions.act_window_close'}
