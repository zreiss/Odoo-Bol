import base64
import io
import secrets
from datetime import date

from lxml import html
from PIL import Image, ImageDraw

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tests.common import new_test_user

from ..controllers.application import _validate
from ..form_schema import FORM_FIELDS


def signature_png():
    image = Image.new('RGBA', (300, 100), 'white')
    ImageDraw.Draw(image).line([(20, 80), (90, 20), (130, 65), (260, 25)], fill='black', width=3)
    stream = io.BytesIO()
    image.save(stream, format='PNG')
    return base64.b64encode(stream.getvalue()).decode()


def submission_data():
    data = {}
    for spec in FORM_FIELDS:
        if not spec['required']:
            continue
        kind = spec['kind']
        data[spec['name']] = (spec['options'][0][0] if kind == 'selection' else
                              '3' if kind == 'integer' else
                              date.today().isoformat() if kind == 'date' else
                              'dealer-test@example.com' if kind == 'email' else 'Test answer')
    data.update(name='QA Dealer Company', epa_certified='no', bankrupt='no',
                owner_first_name='Jordan', owner_last_name='Test',
                owner_phone='7185550123', trucks='4', technicians='7',
                credit_consent='yes', guarantee_consent='yes',
                application_signature=signature_png(), guarantee_signature=signature_png())
    return data


@tagged('post_install', '-at_install')
class TestDealerApplication(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        cls.reviewer = new_test_user(cls.env, login='dealer_reviewer_test',
                                    groups='ehs_dealer_application.group_dealer_reviewer')
        cls.staff = new_test_user(cls.env, login='dealer_staff_test', groups='base.group_user')
        cls.portal = new_test_user(cls.env, login='dealer_portal_test', groups='base.group_portal')
        values, errors = _validate(submission_data())
        assert not errors, errors
        cls.partner = cls.env['res.partner'].create({'name': 'Application Customer', 'customer_rank': 1})
        values.update(website_id=cls.website.id, company_id=cls.env.company.id,
                      partner_id=cls.partner.id, submission_key=secrets.token_urlsafe(32))
        cls.application = cls.env['ehs.dealer.application'].sudo().create(values)

    def test_status_and_approval(self):
        self.assertEqual(self.partner.dealer_review_state, 'pending')
        self.application.with_user(self.reviewer).action_review('approved', 'References checked')
        self.assertEqual(self.application.state, 'approved')
        self.assertEqual(self.application.reviewed_by, self.reviewer)
        self.assertEqual(self.partner.dealer_review_state, 'approved')
        self.assertEqual(self.partner.customer_rank, 1)
        with self.assertRaises(UserError):
            self.application.with_user(self.reviewer).action_review('rejected', 'Already reviewed')

    def test_rejection_requires_reason(self):
        with self.assertRaises(UserError):
            self.application.with_user(self.reviewer).action_review('rejected')
        self.application.with_user(self.reviewer).action_review('rejected', 'Missing references')
        self.assertEqual(self.partner.dealer_review_state, 'rejected')

    def test_private_applications_and_attachments(self):
        attachment = self.env['ir.attachment'].sudo().create({
            'name': 'private-financial.png', 'datas': signature_png(),
            'res_model': self.application._name, 'res_id': self.application.id, 'public': False,
        })
        for user in (self.staff, self.portal, self.env.ref('base.public_user')):
            with self.assertRaises(AccessError):
                self.application.with_user(user).read(['bank_1_account_number'])
            with self.assertRaises(AccessError):
                attachment.with_user(user).read(['datas'])
            with self.assertRaises(AccessError):
                self.application.with_user(user).action_review('approved')
        self.assertTrue(attachment.with_user(self.reviewer).read(['datas']))
        with self.assertRaises(AccessError):
            self.application.with_user(self.reviewer).write({'state': 'approved'})
        with self.assertRaises(AccessError):
            self.application.with_user(self.reviewer).unlink()

    def test_company_rule(self):
        company = self.env['res.company'].create({'name': 'Other Dealer Company'})
        user = new_test_user(self.env, login='other_dealer_reviewer',
                             groups='ehs_dealer_application.group_dealer_reviewer',
                             company_id=company.id, company_ids=[Command.set([company.id])])
        with self.assertRaises(AccessError):
            self.application.with_user(user).read(['name'])
        with self.assertRaises(AccessError):
            self.application.with_user(user).action_review('approved')

    def test_validation_allowlist(self):
        data = submission_data()
        data.update(trucks='-1', technicians='1.5', epa_certified='yes', business_type='export', state='approved', ssn='not-stored')
        values, errors = _validate(data)
        self.assertTrue({'trucks', 'technicians', 'epa_type', 'epa_number', 'business_type'} <= errors.keys())
        self.assertNotIn('state', values)
        self.assertNotIn('ssn', values)
        data = submission_data()
        data['annual_sales_other'] = 'nan'
        self.assertIn('annual_sales_other', _validate(data)[1])

    def test_existing_contact_unchanged(self):
        existing = self.env['res.partner'].create({'name': 'Existing customer', 'customer_rank': 5})
        self.assertFalse(existing.dealer_review_state)
        self.assertEqual(existing.customer_rank, 5)


@tagged('post_install', '-at_install')
class TestDealerApplicationHttp(HttpCase):
    def form_data(self):
        response = self.url_open('/dealer-application')
        self.assertEqual(response.status_code, 200)
        document = html.fromstring(response.content)
        data = submission_data()
        for name in ('csrf_token', 'form_token'):
            data[name] = document.xpath(f'//input[@name="{name}"]/@value')[0]
        return data

    def test_public_submission_idempotency_and_privacy(self):
        data = self.form_data()
        data.update(state_name='NY', bank_1_name='QA Bank', bank_1_account_number='TEST-12345',
                    epa_certified='yes', epa_type='Universal', epa_number='QA-EPA-101')
        users_before = self.env['res.users'].sudo().search_count([])
        response = self.url_open('/dealer-application/submit', data=data,
                                 files={'financial_file': ('financial.png', base64.b64decode(signature_png()), 'image/png')})
        self.assertEqual(response.status_code, 200)
        self.assertIn('Application received', response.text)
        application = self.env['ehs.dealer.application'].sudo().search([('submission_key', '=', data['form_token'])])
        self.assertEqual(len(application), 1)
        self.assertEqual(application.state, 'pending')
        self.assertEqual(application.partner_id.customer_rank, 1)
        self.assertEqual(application.trucks, 4)
        self.assertEqual(application.technicians, 7)
        self.assertEqual(application.bank_1_account_number, 'TEST-12345')
        self.assertEqual(application.epa_type, 'Universal')
        self.assertEqual(application.partner_id.state_id.code, 'NY')
        self.assertTrue(application.financial_file)
        self.assertFalse(application.partner_id.message_follower_ids)
        self.assertEqual(self.env['res.users'].sudo().search_count([]), users_before)
        self.url_open('/dealer-application/submit', data=data)
        self.assertEqual(self.env['ehs.dealer.application'].sudo().search_count([('submission_key', '=', data['form_token'])]), 1)
        attachment = self.env['ir.attachment'].sudo().search([
            ('res_model', '=', application._name), ('res_id', '=', application.id),
            ('res_field', '=', 'application_signature')], limit=1)
        self.assertTrue(attachment)
        response = self.url_open(f'/web/content/{attachment.id}?download=true')
        self.assertNotEqual(response.status_code, 200)

    def test_invalid_upload_and_csrf(self):
        data = self.form_data()
        data['trucks'] = '-1'
        response = self.url_open('/dealer-application/submit', data=data,
                                 files={'financial_file': ('script.html', b'<script>bad</script>', 'text/html')})
        self.assertEqual(response.status_code, 400)
        self.assertIn('nonnegative', response.text)
        self.assertFalse(self.env['ehs.dealer.application'].sudo().search_count([('submission_key', '=', data['form_token'])]))
        data.pop('csrf_token')
        self.assertEqual(self.url_open('/dealer-application/submit', data=data).status_code, 400)

    def test_public_form_tour(self):
        self.start_tour('/dealer-application', 'ehs_dealer_application_public', login=None)

    def test_review_tour(self):
        values, errors = _validate(submission_data())
        self.assertFalse(errors)
        partner = self.env['res.partner'].create({'name': 'Tour Dealer Customer', 'customer_rank': 1})
        values.update(name='Tour Dealer Application', partner_id=partner.id,
                      website_id=self.env['website'].search([], limit=1).id,
                      company_id=self.env.company.id, submission_key=secrets.token_urlsafe(32))
        application = self.env['ehs.dealer.application'].sudo().create(values)
        self.start_tour(f'/odoo/dealer-applications/{application.id}',
                        'ehs_dealer_application_review', login='admin')
        application.invalidate_recordset()
        self.assertEqual(application.state, 'approved')
