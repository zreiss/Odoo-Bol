import base64
import io
import zipfile
from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.addons.account.tests.common import AccountTestInvoicingCommon

from .test_epa_account import PROOF


@tagged('post_install', '-at_install')
class TestEpaControls(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.write({'group_ids': [Command.link(cls.env.ref(group).id) for group in (
            'ehs_epa_refrigerant.group_epa_manager', 'sales_team.group_sale_manager', 'stock.group_stock_manager',
        )]})
        cls.epa_company = cls.env.company
        cls.root = cls.env['product.category'].create({'name': 'EPA Test Refrigerants'})
        cls.category = cls.env['product.category'].create({'name': 'Cylinder Child', 'parent_id': cls.root.id})
        cls.env.company.write({'epa_category_id': cls.root.id, 'epa_start_date': fields.Date.today() - timedelta(days=90), 'epa_enabled': True})
        cls.gas = cls.env['product.product'].create({
            'name': 'EPA TEST R410A 25lb', 'categ_id': cls.category.id,
            'type': 'consu', 'is_storable': False, 'epa_refrigerant': 'R-410A',
            'epa_net_lb': 25, 'invoice_policy': 'order', 'taxes_id': [Command.clear()],
            'uom_id': cls.uom_unit.id,
            'property_account_income_id': cls.company_data['default_account_revenue'].id,
            'property_account_expense_id': cls.company_data['default_account_expense'].id,
        })
        cls.ordinary = cls.env['product.product'].create({
            'name': 'EPA TEST Ordinary Item', 'type': 'service', 'uom_id': cls.uom_unit.id,
        })
        cls.account = cls.env['res.partner'].create({'name': 'EPA TEST Buyer', 'is_company': True})
        cls.child = cls.env['res.partner'].create({'name': 'EPA TEST Authorized Buyer', 'parent_id': cls.account.id})

    def setUp(self):
        super().setUp()
        self.env = self.env(context={**self.env.context, 'allowed_company_ids': [self.epa_company.id]})

    def _verify(self):
        credential = self.env['ehs.epa.credential'].create({
            'partner_id': self.account.id, 'declaration': 'yes', 'credential_type': 'ii',
            'number': 'EPA-TEST-608', 'technician_name': 'TEST Technician',
            'certificate_front': PROOF, 'employer_proof': PROOF, 'scope_reviewed': True,
        })
        credential.action_verify()
        return credential

    def _order(self, qty=2, product=None):
        product = product or self.gas
        return self.env['sale.order'].create({
            'partner_id': self.child.id, 'order_line': [Command.create({
                'name': product.name, 'product_id': product.id, 'product_uom_qty': qty,
                'product_uom_id': product.uom_id.id, 'price_unit': 100,
            })],
        })

    def _invoice(self, qty=2, order=None, kind='out_invoice'):
        return self.env['account.move'].create({
            'partner_id': self.child.id, 'move_type': kind, 'company_id': self.env.company.id,
            'journal_id': self.company_data['default_journal_sale'].id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [Command.create({
                'product_id': self.gas.id, 'quantity': qty, 'price_unit': 100,
                'account_id': self.company_data['default_account_revenue'].id,
                'sale_line_ids': [Command.set(order.order_line.ids)] if order else [],
                'tax_ids': [Command.clear()],
            })],
        })

    def test_missing_customer_blocks_before_confirmation(self):
        order = self._order()
        self.assertEqual(order.state, 'draft')
        with self.assertRaisesRegex(UserError, 'verified EPA 608'):
            order.action_confirm()
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.picking_ids)
        with self.assertRaises(UserError):
            order.write({'state': 'sale'})

    def test_complete_company_and_child_can_buy(self):
        self._verify()
        order = self._order()
        order.action_confirm()
        self.assertEqual(order.state, 'sale')
        self.assertIn('verified', order.epa_status)

    def test_ordinary_customer_can_buy_non_refrigerant(self):
        order = self._order(product=self.ordinary)
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_confirmed_order_cannot_gain_regulated_line(self):
        order = self._order(product=self.ordinary)
        order.action_confirm()
        with self.assertRaises(UserError):
            self.env['sale.order.line'].create({'order_id': order.id, 'product_id': self.gas.id, 'product_uom_qty': 1})
        with self.assertRaises(UserError):
            order.write({'order_line': [Command.create({'product_id': self.gas.id, 'product_uom_qty': 1})]})

    def test_partner_switch_and_withdrawal(self):
        credential = self._verify()
        order = self._order()
        order.action_confirm()
        other = self.env['res.partner'].create({'name': 'Unqualified buyer'})
        with self.assertRaises(UserError):
            order.write({'partner_id': other.id})
        credential.action_withdraw('Technician left')
        with self.assertRaises(UserError):
            order.order_line.write({'product_uom_qty': 3})

    def test_direct_confirmed_create_and_default_state(self):
        for context in ({}, {'default_state': 'sale'}):
            with self.assertRaises(UserError):
                self.env['sale.order'].with_context(context).create({
                    'partner_id': self.account.id, 'state': 'sale',
                    'order_line': [Command.create({'product_id': self.gas.id, 'product_uom_qty': 1})],
                })

    def test_manual_invoice_block_and_log(self):
        invoice = self._invoice()
        self.assertTrue(invoice.company_id.epa_enabled, 'invoice company controls disabled')
        self.assertTrue(self.gas._epa_is_required(invoice.company_id), 'product not recognized as refrigerant')
        self.assertTrue(invoice._epa_lines(), 'invoice has no recognized refrigerant product lines')
        with self.assertRaises(UserError):
            invoice.action_post()
        self._verify()
        invoice.action_post()
        evidence = self.env['ehs.epa.sale.log'].search([('invoice_line_id.move_id', '=', invoice.id)])
        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence.total_lb, 50)
        with self.assertRaises(AccessError):
            evidence.write({'quantity': 100})
        with self.assertRaises(UserError):
            evidence.unlink()
        with self.assertRaises(UserError):
            invoice.invoice_line_ids.write({'quantity': 4})

    def test_cancel_and_repost_keep_original_version(self):
        self._verify()
        invoice = self._invoice()
        invoice.action_post()
        original = self.env['ehs.epa.sale.log'].search([('invoice_line_id.move_id', '=', invoice.id)])
        invoice.button_draft()
        self.assertFalse(original.live)
        invoice.invoice_line_ids.write({'quantity': 3})
        invoice.action_post()
        active = self.env['ehs.epa.sale.log'].search([('invoice_line_id.move_id', '=', invoice.id), ('live', '=', True)])
        self.assertEqual(active.quantity, 3)
        self.assertEqual(original.quantity, 2)

    def _event(self, kind, qty, sol, credential, days=0, **extra):
        return self.env['ehs.epa.sale.log']._append(
            self.env.company, self.child, self.gas, qty, self.gas.uom_id,
            credential, document=kind + '-' + str(days), event_type=kind,
            sale_line_id=sol.id, occurred_at=fields.Datetime.now() + timedelta(days=days),
            **extra,
        )

    def test_partial_invoice_delivery_union_and_original_date(self):
        credential = self._verify()
        sol = self._order(10).order_line
        delivery = self._event('delivery', 10, sol, credential, -30)
        invoice = self._event('invoice', 4, sol, credential)
        rows = (delivery | invoice)._report_rows()
        self.assertEqual(sum(row['qty'] for row in rows), 10)
        self.assertEqual(sum(row['total'] for row in rows), 250)
        self.assertTrue(all(row['date'] == fields.Date.to_string(delivery.sale_date) for row in rows))
        invoice2 = self._event('invoice', 6, sol, credential, 1)
        rows = (delivery | invoice | invoice2)._report_rows()
        self.assertEqual(sum(row['qty'] for row in rows), 10)
        self.assertTrue(all('Awaiting invoice' not in row['notes'] for row in rows))

    def test_invoice_first_then_return_credit_not_double_counted(self):
        credential = self._verify()
        sol = self._order(10).order_line
        events = self._event('invoice', 10, sol, credential)
        events |= self._event('delivery', 4, sol, credential, 1)
        events |= self._event('return', -2, sol, credential, 2)
        events |= self._event('credit', -2, sol, credential, 3)
        rows = events._report_rows()
        self.assertEqual(sum(row['qty'] for row in rows if not row['adjustment']), 10)
        self.assertTrue(all('Awaiting invoice' not in row['notes'] for row in rows))

    def test_completed_handover_blocked_and_captured(self):
        source = self.env['stock.location'].create({'name': 'EPA Test Stock', 'usage': 'internal'})
        target = self.env['stock.location'].create({'name': 'EPA Test Customer', 'usage': 'customer'})
        order = self._order()
        move = self.env['stock.move'].create({
            'product_id': self.gas.id,
            'product_uom_qty': 2, 'product_uom': self.gas.uom_id.id,
            'location_id': source.id, 'location_dest_id': target.id,
            'sale_line_id': order.order_line.id,
        })
        move.write({'quantity': 2, 'picked': True})
        with self.assertRaises(UserError):
            move._action_done()
        self._verify()
        move._action_done()
        self.assertEqual(move.state, 'done')
        evidence = self.env['ehs.epa.sale.log'].search([('stock_move_id', '=', move.id)])
        self.assertEqual(evidence.total_lb, 50)

    def test_report_xlsx_and_html(self):
        credential = self._verify()
        sol = self._order().order_line
        self._event('invoice', 2, sol, credential)
        wizard = self.env['ehs.epa.log.export'].create({'export_format': 'xlsx'})
        wizard.action_export()
        data = base64.b64decode(wizard.output_file)
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(data)))
        html, unused = self.env['ir.actions.report']._render_qweb_html('ehs_epa_refrigerant.report_epa_log', wizard.ids)
        self.assertIn(b'R-410A', html)
        self.assertIn(b'50', html)
        html, unused = self.env['ir.actions.report']._render_qweb_html('ehs_epa_refrigerant.report_epa_account', self.child.ids)
        self.assertIn(b'TEST Technician', html)

    def test_report_dates_and_formula_safety(self):
        wizard = self.env['ehs.epa.log.export'].create({'date_from': fields.Date.today(), 'date_to': fields.Date.today() - timedelta(days=1)})
        with self.assertRaises(ValidationError):
            wizard.action_export()

    def test_product_metadata_required(self):
        self._verify()
        self.gas.epa_net_lb = 0
        with self.assertRaisesRegex(UserError, 'net pounds'):
            self._order().action_confirm()

    def test_confirmation_rejected_before_any_super_side_effect(self):
        order = self._order()
        # The customer automation commits after write. A late constraint cannot
        # undo it: prove our preflight rejects before the next write implementation.
        from odoo.addons.sale.models.sale_order import SaleOrder
        with patch.object(SaleOrder, 'write', side_effect=AssertionError('downstream automation reached')):
            with self.assertRaises(UserError):
                order.write({'state': 'sale'})
