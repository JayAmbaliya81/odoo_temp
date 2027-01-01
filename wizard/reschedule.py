from datetime import timedelta
from odoo import fields, models, _
from odoo.exceptions import ValidationError, UserError


class Reschedule(models.TransientModel):
    _name = 'agri.reschedule.wizard'
    _description = 'Reschedule a waiting booking'
    schedule_id = fields.Many2one('agri.schedule', required=True, readonly=True)
    new_start = fields.Datetime(required=True)
    duration_hours = fields.Float(required=True, default=1)

    def action_apply(self):
        self.ensure_one()
        if self.duration_hours <= 0:
            raise ValidationError(_('Duration must be positive.'))
        job = self.schedule_id
        if job.state not in ('queued', 'planned', 'rain', 'blocked'):
            raise UserError(_('Only waiting jobs can be rescheduled.'))
        job.write({'start_at': self.new_start, 'end_at': self.new_start + timedelta(hours=self.duration_hours),
                   'state': 'planned', 'block_reason': False, 'farmer_notice_pending': True})
        return {'type': 'ir.actions.act_window_close'}
