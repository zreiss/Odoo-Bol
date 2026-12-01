from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _epa_line_credential(self, line):
        self.ensure_one()
        service = self.env['ehs.epa.credential']
        if self.move_type == 'out_invoice' and self.company_id.epa_start_date and (self.invoice_date or self.date or fields.Date.today()) < self.company_id.epa_start_date:
            raise UserError(_('The invoice date predates EPA recordkeeping launch. Review this as a historical transaction instead of creating backdated verified evidence.'))
        if self.move_type != 'out_invoice':
            original = self.reversed_entry_id
            previous = self.env['ehs.epa.sale.log'].sudo().search([
                ('invoice_line_id.move_id', '=', original.id),
                ('product_id', '=', line.product_id.id), ('event_type', '=', 'invoice'),
            ], limit=1) if original else self.env['ehs.epa.sale.log']
            return previous.credential_id or service.browse()
        try:
            return service._for_sale(self.partner_id, self.company_id, line.product_id, line.quantity, line.product_uom_id)
        except UserError:
            # Invoicing a documented lawful prior handover is not a new sale.
            if len(line.sale_line_ids) != 1:
                raise
            sol = line.sale_line_ids
            events = self.env['ehs.epa.sale.log'].sudo().search([
                ('sale_line_id', '=', sol.id), ('company_id', '=', self.company_id.id),
                ('product_id', '=', line.product_id.id), ('live', '=', True),
                ('event_type', 'in', ['delivery', 'invoice']),
            ])
            delivered = events.filtered(lambda event: event.event_type == 'delivery' and event.credential_id)
            billed = events.filtered(lambda event: event.event_type == 'invoice')
            quantity, unused = line.product_id._epa_quantity(line.quantity, line.product_uom_id)
            needed = sum(
                other.product_uom_id._compute_quantity(other.quantity, other.product_id.uom_id, round=False)
                for other in self.invoice_line_ids
                if other.product_id == line.product_id and other.sale_line_ids == sol and other.quantity > 0
            )
            if delivered and sum(delivered.mapped('quantity')) - sum(billed.mapped('quantity')) + 0.00001 >= max(quantity, needed):
                return delivered[-1].credential_id
            raise

    def _epa_lines(self):
        self.ensure_one()
        if self.move_type not in ('out_invoice', 'out_refund') or not self.company_id.epa_enabled:
            return self.env['account.move.line']
        return self.invoice_line_ids.filtered(lambda line:
            line.product_id and line.display_type == 'product' and not line.is_downpayment
            and line.quantity > 0 and line.product_id._epa_is_required(self.company_id))

    def _post(self, soft=True):
        credentials = {}
        for move in self:
            for line in move._epa_lines():
                if line.sale_line_ids:
                    line.sale_line_ids.flush_recordset()
                    self.env.cr.execute('SELECT id FROM sale_order_line WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(line.sale_line_ids.ids)])
                credentials[line.id] = move._epa_line_credential(line)
        posted = super()._post(soft=soft)
        Log = self.env['ehs.epa.sale.log']
        for move in posted:
            for line in move._epa_lines():
                if Log.sudo().search_count([('invoice_line_id', '=', line.id), ('live', '=', True)]):
                    continue
                sol = line.sale_line_ids if len(line.sale_line_ids) == 1 else self.env['sale.order.line']
                is_credit = move.move_type == 'out_refund'
                Log._append(
                    move.company_id, move.partner_id, line.product_id,
                    -line.quantity if is_credit else line.quantity, line.product_uom_id,
                    credentials.get(line.id, self.env['ehs.epa.credential']),
                    document=move.name, event_type='credit' if is_credit else 'invoice',
                    invoice_line_id=line.id, sale_line_id=sol.id or False,
                    sale_date=move.invoice_date or move.date,
                    resolution='review' if len(line.sale_line_ids) > 1 else ('linked' if sol else 'standalone'),
                    notes=('Original invoice: ' + move.reversed_entry_id.name) if move.reversed_entry_id else '',
                )
        return posted

    def write(self, vals):
        if {'partner_id', 'company_id', 'invoice_date', 'move_type', 'invoice_line_ids'} & set(vals):
            if any(move.state == 'posted' and move._epa_lines() for move in self):
                raise UserError(_('Reset the refrigerant invoice to draft before changing sale facts. The original EPA record will be retained.'))
        if vals.get('state') == 'posted':
            for move in self:
                for line in move._epa_lines():
                    move._epa_line_credential(line)
        result = super().write(vals)
        if vals.get('state') == 'posted':
            Log = self.env['ehs.epa.sale.log']
            for move in self:
                for line in move._epa_lines():
                    if Log.sudo().search_count([('invoice_line_id', '=', line.id), ('live', '=', True)]):
                        continue
                    credential = move._epa_line_credential(line)
                    sol = line.sale_line_ids if len(line.sale_line_ids) == 1 else self.env['sale.order.line']
                    credit = move.move_type == 'out_refund'
                    Log._append(
                        move.company_id, move.partner_id, line.product_id,
                        -line.quantity if credit else line.quantity, line.product_uom_id, credential,
                        document=move.name, event_type='credit' if credit else 'invoice',
                        invoice_line_id=line.id, sale_line_id=sol.id or False,
                        sale_date=move.invoice_date or move.date,
                        resolution='review' if len(line.sale_line_ids) > 1 else ('linked' if sol else 'standalone'),
                    )
        if vals.get('state') in ('draft', 'cancel'):
            self.env['ehs.epa.sale.log'].sudo().search([
                ('invoice_line_id.move_id', 'in', self.ids), ('live', '=', True),
            ])._void(_('Invoice reset to draft or cancelled'))
        return result


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _epa_protect_posted(self, vals):
        if {'product_id', 'quantity', 'product_uom_id', 'partner_id', 'move_id', 'sale_line_ids', 'display_type'} & set(vals):
            for line in self:
                if line.move_id.state == 'posted' and line.move_id.company_id.epa_enabled:
                    new_product = self.env['product.product'].browse(vals.get('product_id'))
                    if (line.product_id and line.product_id._epa_is_required(line.company_id)) or (new_product and new_product._epa_is_required(line.company_id)):
                        raise UserError(_('Reset the refrigerant invoice to draft before changing its sale lines.'))

    def write(self, vals):
        self._epa_protect_posted(vals)
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            move = self.env['account.move'].browse(vals.get('move_id'))
            product = self.env['product.product'].browse(vals.get('product_id'))
            if move.state == 'posted' and move.company_id.epa_enabled and product and product._epa_is_required(move.company_id):
                raise UserError(_('Reset the invoice to draft before adding refrigerant.'))
        return super().create(vals_list)
