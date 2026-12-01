from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestEpaWebsite(TransactionCase):
    def test_cart_preflight_precedes_native_payment(self):
        category = self.env['product.category'].create({'name': 'EPA WEB TEST Refrigerant'})
        self.env.company.write({'epa_category_id': category.id, 'epa_enabled': True, 'epa_start_date': fields.Date.today()})
        gas = self.env['product.product'].create({
            'name': 'EPA WEB TEST Gas', 'categ_id': category.id, 'type': 'service',
            'epa_refrigerant': 'R-410A', 'epa_net_lb': 25,
        })
        buyer = self.env['res.partner'].create({'name': 'EPA WEB TEST Buyer'})
        order = self.env['sale.order'].create({
            'partner_id': buyer.id, 'order_line': [Command.create({
                'product_id': gas.id, 'product_uom_qty': 1, 'name': gas.name,
                'product_uom_id': gas.uom_id.id, 'price_unit': 100,
            })],
        })
        with self.assertRaisesRegex(UserError, 'verified EPA 608'):
            order._check_cart_is_ready_to_be_paid()
