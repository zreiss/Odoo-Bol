from odoo import api, models


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    @api.model
    def _epa_check_payment_values(self, vals):
        orders = self.env['sale.order']
        if vals.get('sale_order_ids'):
            orders = self._fields['sale_order_ids'].convert_to_cache(vals['sale_order_ids'], self)
            orders = self.env['sale.order'].browse(orders)
        orders.filtered(lambda order: order.state in ('draft', 'sent'))._epa_check()
        if vals.get('invoice_ids'):
            invoice_ids = self._fields['invoice_ids'].convert_to_cache(vals['invoice_ids'], self)
            for invoice in self.env['account.move'].browse(invoice_ids).filtered(lambda move: move.state == 'draft'):
                for line in invoice._epa_lines():
                    invoice._epa_line_credential(line)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._epa_check_payment_values(vals)
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('state') not in ('cancel', 'error') and {'sale_order_ids', 'invoice_ids', 'state'} & set(vals):
            for transaction in self:
                if transaction.state not in ('done', 'cancel', 'error'):
                    self._epa_check_payment_values({
                        'sale_order_ids': vals.get('sale_order_ids', [(6, 0, transaction.sale_order_ids.ids)]),
                        'invoice_ids': vals.get('invoice_ids', [(6, 0, transaction.invoice_ids.ids)]),
                    })
        return super().write(vals)
