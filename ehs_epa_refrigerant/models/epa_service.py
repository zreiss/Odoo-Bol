from odoo import api, models, _
from odoo.exceptions import UserError


class EpaCredential(models.Model):
    _inherit = 'ehs.epa.credential'

    @api.model
    def _for_sale(self, partner, company, product, quantity, uom, lock=True):
        if not company.sudo().epa_enabled or not product._epa_is_required(company) or quantity <= 0:
            return self.browse()
        product._epa_quantity(quantity, uom)
        account = partner.commercial_partner_id
        if not account or not account.active:
            raise UserError(_('Choose an active customer account before selling refrigerant.'))
        credential = self.sudo().search([
            ('partner_id', '=', account.id), ('company_id', '=', company.id),
            ('current', '=', True),
        ], limit=1)
        if credential and lock:
            credential._lock()
        if not credential or credential.state != 'verified' or credential._missing_items():
            raise UserError(_(
                '%s: a complete, verified EPA 608 account file is required for refrigerant. '
                'Open the customer’s EPA 608 section to review the license and supporting proof.'
            ) % account.display_name)
        return credential
