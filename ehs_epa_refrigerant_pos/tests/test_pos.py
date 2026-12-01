from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestEpaPos(TransactionCase):
    def test_refrigerant_excluded_from_pos_and_cached_sync(self):
        category = self.env['product.category'].create({'name': 'EPA POS TEST Refrigerant'})
        # No open sessions are created by this test.
        company = self.env['res.company'].create({'name': 'EPA POS TEST Company'})
        company.write({'epa_category_id': category.id, 'epa_start_date': fields.Date.today(), 'epa_enabled': True})
        gas = self.env['product.product'].create({
            'name': 'EPA POS TEST Gas', 'categ_id': category.id,
            'epa_refrigerant': 'R-410A', 'epa_net_lb': 25,
        })
        self.assertTrue(gas.with_company(company).epa_pos_restricted)
        ordinary = self.env['product.product'].create({'name': 'EPA POS TEST Ordinary'})
        self.assertFalse(ordinary.with_company(company).epa_pos_restricted)
        # The loader applies the exact same classification as the server guard.
        config = self.env['pos.config'].new({'company_id': company.id})
        domain = gas.product_tmpl_id._load_pos_data_domain({}, config)
        self.assertIn(('epa_required', '=', False), domain)
        self.assertIn(('categ_id', 'not child_of', category.id), domain)
