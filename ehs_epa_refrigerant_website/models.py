from odoo import models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _check_cart_is_ready_to_be_paid(self):
        self._epa_check()
        return super()._check_cart_is_ready_to_be_paid()
