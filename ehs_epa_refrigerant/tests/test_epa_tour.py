from odoo.tests import HttpCase, tagged

from .test_epa_account import PROOF


@tagged('post_install', '-at_install')
class TestEpaAccountTour(HttpCase):
    def test_restricted_order_tour(self):
        from odoo import Command, fields
        root = self.env['product.category'].create({'name': 'EPA Tour Refrigerants'})
        self.env.company.write({'epa_category_id': root.id, 'epa_start_date': fields.Date.today(), 'epa_enabled': True})
        product = self.env['product.product'].create({
            'name': 'EPA TOUR R410A', 'categ_id': root.id, 'type': 'service',
            'epa_refrigerant': 'R-410A', 'epa_net_lb': 25,
        })
        customer = self.env['res.partner'].create({'name': 'EPA TOUR Missing Certificate'})
        order = self.env['sale.order'].create({
            'partner_id': customer.id, 'order_line': [Command.create({
                'name': product.name, 'product_id': product.id, 'product_uom_qty': 2,
                'product_uom_id': product.uom_id.id, 'price_unit': 100,
            })],
        })
        self.start_tour('/odoo/action-sale.action_quotations/%s' % order.id,
                        'ehs_epa_controls', login='admin', timeout=150)

    def test_account_file_tour(self):
        account = self.env['res.partner'].create({'name': 'EPA Tour Company', 'is_company': True})
        self.env['ehs.epa.credential'].create({
            'partner_id': account.id, 'declaration': 'yes', 'credential_type': 'ii',
            'number': 'TOUR-OLD', 'technician_name': 'Tour Technician',
            'certificate_front': PROOF, 'certificate_front_name': 'license.pdf',
        })
        self.start_tour(
            '/odoo/action-base.action_partner_form/%s' % account.id,
            'ehs_epa_account', login='admin', timeout=150,
        )
