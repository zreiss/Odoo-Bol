from odoo import api, fields, models, _
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    epa_status = fields.Char(compute='_compute_epa_status', string='EPA eligibility')

    @api.depends('partner_id', 'order_line.product_id', 'order_line.product_uom_qty', 'company_id')
    @api.depends_context('uid')
    def _compute_epa_status(self):
        for order in self:
            if not order.company_id.epa_enabled:
                order.epa_status = _('EPA controls are not enabled for this company.')
                continue
            try:
                required = order._epa_check(lock=False)
                order.epa_status = _('EPA account verified for refrigerant.') if required else _('No regulated refrigerant on this order.')
            except UserError as error:
                order.epa_status = str(error)

    def _epa_check(self, vals=None, lock=True):
        vals = vals or {}
        required = False
        for order in self:
            company = self.env['res.company'].browse(vals.get('company_id', order.company_id.id))
            partner = self.env['res.partner'].browse(vals.get('partner_id', order.partner_id.id))
            lines = {line.id: {
                'product_id': line.product_id.id, 'product_uom_qty': line.product_uom_qty,
                'product_uom_id': line.product_uom_id.id, 'display_type': line.display_type,
            } for line in order.order_line}
            for index, command in enumerate(vals.get('order_line', [])):
                op, record_id = command[0], command[1]
                if op == 0:
                    lines[-index - 1] = command[2]
                elif op == 1 and record_id in lines:
                    lines[record_id] = {**lines[record_id], **command[2]}
                elif op in (2, 3):
                    lines.pop(record_id, None)
                elif op == 5:
                    lines = {}
                elif op in (4, 6):
                    if op == 6:
                        lines = {}
                    ids = [record_id] if op == 4 else command[2]
                    for line in self.env['sale.order.line'].browse(ids):
                        lines[line.id] = {
                            'product_id': line.product_id.id, 'product_uom_qty': line.product_uom_qty,
                            'product_uom_id': line.product_uom_id.id, 'display_type': line.display_type,
                        }
            for line in lines.values():
                product = self.env['product.product'].browse(line.get('product_id'))
                quantity = line.get('product_uom_qty', 1)
                if product and not line.get('display_type') and quantity > 0:
                    uom = self.env['uom.uom'].browse(line.get('product_uom_id')) or product.uom_id
                    credential = self.env['ehs.epa.credential']._for_sale(partner, company, product, quantity, uom, lock=lock)
                    required = bool(credential) or required
        return required

    def action_confirm(self):
        self._epa_check()
        return super().action_confirm()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            state = vals.get('state', self.env.context.get('default_state', 'draft'))
            if state == 'sale':
                candidate = self.new({
                    'partner_id': vals.get('partner_id') or self.env.context.get('default_partner_id'),
                    'company_id': vals.get('company_id') or self.env.company.id,
                })
                candidate._epa_check(vals)
        return super().create(vals_list)

    def write(self, vals):
        if {'state', 'partner_id', 'company_id', 'order_line'} & set(vals):
            for order in self:
                if vals.get('state', order.state) == 'sale':
                    order._epa_check(vals)
        return super().write(vals)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            order = self.env['sale.order'].browse(vals.get('order_id') or self.env.context.get('default_order_id'))
            if order.state == 'sale':
                order._epa_check({'order_line': [(0, 0, vals)]})
        return super().create(vals_list)

    def write(self, vals):
        if {'product_id', 'product_uom_qty', 'product_uom_id', 'order_id', 'display_type'} & set(vals):
            for line in self:
                order = self.env['sale.order'].browse(vals.get('order_id', line.order_id.id))
                if order.state == 'sale':
                    if order == line.order_id:
                        order._epa_check({'order_line': [(1, line.id, vals)]})
                    else:
                        order._epa_check({'order_line': [(0, 0, {
                            'product_id': line.product_id.id, 'product_uom_qty': line.product_uom_qty,
                            'product_uom_id': line.product_uom_id.id, **vals,
                        })]})
        return super().write(vals)
