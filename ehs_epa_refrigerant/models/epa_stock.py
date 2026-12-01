from odoo import api, fields, models, _
from odoo.exceptions import UserError


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _epa_partner(self):
        self.ensure_one()
        return self.sale_line_id.order_id.partner_id or self.picking_id.partner_id or self.partner_id

    def _epa_check_moves(self):
        for move in self:
            if move.state in ('done', 'cancel') or move.location_dest_id.usage != 'customer' or move.location_id.usage == 'customer':
                continue
            quantity = move.quantity or move.product_uom_qty
            self.env['ehs.epa.credential']._for_sale(
                move._epa_partner(), move.company_id, move.product_id, quantity, move.product_uom,
            )

    def _action_done(self, cancel_backorder=False):
        self._epa_check_moves()
        return super()._action_done(cancel_backorder=cancel_backorder)

    def write(self, vals):
        changing = {'product_id', 'quantity', 'product_uom', 'location_id', 'location_dest_id', 'sale_line_id', 'partner_id', 'picking_id'} & set(vals)
        if changing:
            for move in self:
                if move.state == 'done' and move.company_id.epa_enabled and move.product_id._epa_is_required(move.company_id):
                    raise UserError(_('Completed refrigerant handovers retain their original sale facts. Use a return or a correcting transfer.'))
        if vals.get('state') == 'done':
            self._epa_check_moves()
            for move in self:
                if not move.company_id.epa_enabled or not move.product_id._epa_is_required(move.company_id):
                    continue
                if move.location_dest_id.usage != 'customer' and move.location_id.usage != 'customer':
                    continue
                if move.quantity <= 0:
                    continue
                Log = self.env['ehs.epa.sale.log']
                if Log.sudo().search_count([('stock_move_id', '=', move.id), ('live', '=', True)]):
                    continue
                returned = move.location_id.usage == 'customer'
                credential = self.env['ehs.epa.credential']
                if returned:
                    original = Log.sudo().search([('stock_move_id', '=', move.origin_returned_move_id.id)], limit=1)
                    credential = original.credential_id
                else:
                    credential = credential._for_sale(move._epa_partner(), move.company_id, move.product_id, move.quantity, move.product_uom)
                Log._append(
                    move.company_id, move._epa_partner(), move.product_id,
                    -move.quantity if returned else move.quantity, move.product_uom, credential,
                    document=move.picking_id.name or move.reference or move.product_id.display_name,
                    event_type='return' if returned else 'delivery', stock_move_id=move.id,
                    sale_line_id=move.sale_line_id.id or False,
                    occurred_at=fields.Datetime.now(),
                    resolution='linked' if move.sale_line_id else 'standalone',
                )
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('state') == 'done':
                company = self.env['res.company'].browse(vals.get('company_id')) or self.env.company
                product = self.env['product.product'].browse(vals.get('product_id'))
                if company.epa_enabled and product and product._epa_is_required(company):
                    raise UserError(_('Create a draft transfer and validate it to record a refrigerant handover.'))
        return super().create(vals_list)


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def button_validate(self):
        self.move_ids._epa_check_moves()
        return super().button_validate()


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    def write(self, vals):
        if {'quantity', 'product_id', 'product_uom_id', 'location_id', 'location_dest_id', 'move_id', 'picking_id'} & set(vals):
            for line in self:
                if line.move_id.state == 'done' and line.company_id.epa_enabled and line.product_id._epa_is_required(line.company_id):
                    raise UserError(_('Use a correcting transfer for completed refrigerant handovers.'))
        return super().write(vals)
