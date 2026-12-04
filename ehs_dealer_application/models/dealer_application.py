from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..form_schema import CREDIT_TERMS, FORM_FIELDS, GUARANTEE_TERMS


REVIEW_STATES = [('pending', 'Pending Review'), ('approved', 'Approved'), ('rejected', 'Rejected')]


class DealerApplication(models.Model):
    _name = 'ehs.dealer.application'
    _description = 'Private Dealer Application'
    _order = 'create_date desc, id desc'
    _check_company_auto = True

    # Original submissions stay on this restricted model, never in contact chatter.
    for _spec in FORM_FIELDS:
        if _spec['kind'] == 'selection':
            locals()[_spec['name']] = fields.Selection(_spec['options'], string=_spec['label'])
        elif _spec['kind'] == 'integer':
            locals()[_spec['name']] = fields.Integer(string=_spec['label'])
        elif _spec['kind'] == 'money':
            locals()[_spec['name']] = fields.Float(string=_spec['label'])
        elif _spec['kind'] == 'date':
            locals()[_spec['name']] = fields.Date(string=_spec['label'])
        elif _spec['kind'] == 'text':
            locals()[_spec['name']] = fields.Text(string=_spec['label'])
        else:
            locals()[_spec['name']] = fields.Char(string=_spec['label'])
    del _spec

    name = fields.Char(string='Company name', required=True, index=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    website_id = fields.Many2one('website', required=True)
    partner_id = fields.Many2one('res.partner', required=True, check_company=True, ondelete='restrict')
    state = fields.Selection(REVIEW_STATES, default='pending', required=True, index=True, copy=False)
    reviewed_by = fields.Many2one('res.users', readonly=True, copy=False)
    reviewed_at = fields.Datetime(readonly=True, copy=False)
    review_note = fields.Text(string='Internal review / rejection reason')
    submission_key = fields.Char(required=True, copy=False, index=True, groups='base.group_system')
    ip_digest = fields.Char(index=True, groups='base.group_system')
    credit_terms = fields.Text(default=CREDIT_TERMS, readonly=True)
    guarantee_terms = fields.Text(default=GUARANTEE_TERMS, readonly=True)
    credit_consent = fields.Boolean(required=True)
    guarantee_consent = fields.Boolean(required=True)
    application_signature = fields.Binary(attachment=True, readonly=True)
    guarantee_signature = fields.Binary(attachment=True, readonly=True)
    incorporation_file = fields.Binary(attachment=True, readonly=True)
    incorporation_filename = fields.Char(readonly=True)
    resale_file = fields.Binary(attachment=True, readonly=True)
    resale_filename = fields.Char(readonly=True)
    financial_file = fields.Binary(attachment=True, readonly=True)
    financial_filename = fields.Char(readonly=True)

    _submission_key_unique = models.Constraint(
        'UNIQUE(submission_key)', 'This application has already been received.')
    _nonnegative_counts = models.Constraint(
        'CHECK(trucks >= 0 AND technicians >= 0 AND employees >= 0 AND years_operation >= 0)',
        'Employee, truck, technician and operating-year counts cannot be negative.')

    @api.constrains('annual_sales_other')
    def _check_sales_amount(self):
        for application in self:
            if application.annual_sales_other < 0:
                raise ValidationError('Annual sales amount cannot be negative.')

    def write(self, values):
        if set(values) - {'review_note'}:
            raise AccessError('Submitted applications are read-only. Use Approve or Reject to record a decision.')
        return super().write(values)

    def action_review(self, decision, note=''):
        self.ensure_one()
        if not self.env.user.has_group('ehs_dealer_application.group_dealer_reviewer'):
            raise AccessError('Only dealer application reviewers can record a decision.')
        self.check_access('write')
        if decision not in ('approved', 'rejected'):
            raise UserError('Choose Approve or Reject.')
        # Serialize competing reviewers without changing the immutable submitted data.
        self.env.cr.execute('SELECT id FROM ehs_dealer_application WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset(['state'])
        if self.state != 'pending':
            raise UserError('This application has already been reviewed. Refresh the page to see its status.')
        note = str(note or '').strip()
        if len(note) > 4000:
            raise UserError('Keep the review note below 4,000 characters.')
        if decision == 'rejected' and not note:
            raise UserError('Enter a reason before rejecting the application.')
        super().write({
            'state': decision, 'review_note': note, 'reviewed_by': self.env.uid,
            'reviewed_at': fields.Datetime.now(),
        })
        self.partner_id.invalidate_recordset(['dealer_review_state'])
        return True


class ResPartner(models.Model):
    _inherit = 'res.partner'

    dealer_review_state = fields.Selection(
        REVIEW_STATES, string='Dealer application review', compute='_compute_dealer_review_state',
        groups='base.group_user', compute_sudo=True,
    )

    def _compute_dealer_review_state(self):
        applications = self.env['ehs.dealer.application'].sudo().search(
            [('partner_id', 'in', self.ids)], order='id desc')
        statuses = {}
        for application in applications:
            statuses.setdefault(application.partner_id.id, application.state)
        for partner in self:
            partner.dealer_review_state = statuses.get(partner.id, False)
