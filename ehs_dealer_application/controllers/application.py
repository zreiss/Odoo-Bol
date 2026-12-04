import base64
import hashlib
import hmac
import io
import math
import re
import secrets
from datetime import datetime, timedelta

from PIL import Image, ImageChops, UnidentifiedImageError
from werkzeug.utils import secure_filename

from odoo import fields, http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request

from ..form_schema import CREDIT_TERMS, FORM_FIELDS, GUARANTEE_TERMS, SECTIONS, SIGNER_FIELDS, UPLOADS


MAX_FILE = 5 * 1024 * 1024


def _signature(value):
    try:
        raw = base64.b64decode(value or '', validate=True)
        if not raw or len(raw) > 512 * 1024:
            raise ValueError()
        with Image.open(io.BytesIO(raw)) as image:
            if image.format != 'PNG' or image.width > 3000 or image.height > 1500:
                raise ValueError()
            image.verify()
        with Image.open(io.BytesIO(raw)).convert('RGBA') as image:
            paper = Image.new('RGBA', image.size, 'white')
            paper.alpha_composite(image)
            ink = ImageChops.difference(paper.convert('RGB'), Image.new('RGB', image.size, 'white'))
            if not ink.getbbox():
                raise ValueError()
        return base64.b64encode(raw)
    except (ValueError, UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return False


def _validate(data):
    values, errors = {}, {}
    for spec in FORM_FIELDS:
        key = spec['name']
        value = str(data.get(key, '')).strip()
        if len(value) > (4000 if spec['kind'] == 'text' else 255):
            errors[key] = 'This answer is too long.'
            continue
        if spec['required'] and not value:
            errors[key] = 'Please complete this field.'
        if not value:
            continue
        kind = spec['kind']
        if kind == 'selection' and value not in dict(spec['options']):
            errors[key] = 'Choose an option from the list.'
        elif kind in ('integer', 'money'):
            try:
                number = int(value) if kind == 'integer' else float(value)
                if not math.isfinite(number) or number < 0 or number > 1_000_000_000:
                    raise ValueError()
                values[key] = number
            except (ValueError, OverflowError):
                errors[key] = 'Enter a nonnegative whole number.' if kind == 'integer' else 'Enter a valid nonnegative amount.'
        elif kind == 'date':
            try:
                date = datetime.strptime(value, '%Y-%m-%d').date()
                if date > fields.Date.today():
                    raise ValueError()
                values[key] = date
            except ValueError:
                errors[key] = 'Enter today’s date or an earlier date.'
        elif kind == 'email' and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
            errors[key] = 'Enter a valid email address.'
        else:
            values[key] = value
    if data.get('epa_certified') == 'yes':
        for key in ('epa_type', 'epa_number'):
            if not values.get(key):
                errors[key] = 'Required when EPA certified is Yes.'
    elif data.get('epa_certified') == 'no':
        values.update(epa_type=False, epa_number=False)
    if data.get('bankrupt') == 'yes' and not values.get('bankruptcy_explanation'):
        errors['bankruptcy_explanation'] = 'Please explain the bankruptcy.'
    if data.get('annual_sales') == 'other' and not str(data.get('annual_sales_other', '')).strip():
        errors['annual_sales_other'] = 'Please enter the other sales amount.'
    for key in ('credit_consent', 'guarantee_consent'):
        if data.get(key) != 'yes':
            errors[key] = 'Please read and accept this acknowledgment.'
        values[key] = data.get(key) == 'yes'
    for key in ('application_signature', 'guarantee_signature'):
        values[key] = _signature(data.get(key))
        if not values[key]:
            errors[key] = 'Please provide this signature again.'
    return values, errors


class DealerApplicationController(http.Controller):
    def _render_form(self, token, data=None, errors=None, status=200):
        response = request.render('ehs_dealer_application.application_page', {
            'sections': SECTIONS, 'signer_fields': SIGNER_FIELDS,
            'uploads': UPLOADS, 'values': data or {}, 'errors': errors or {},
            'form_token': token, 'credit_terms': CREDIT_TERMS,
            'guarantee_terms': GUARANTEE_TERMS,
        }, status=status)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return response

    @http.route('/dealer-application', type='http', auth='public', website=True,
                methods=['GET'], sitemap=False)
    def application_form(self, **kwargs):
        token = secrets.token_urlsafe(32)
        tokens = list(request.session.get('dealer_form_tokens', []))[-4:]
        request.session['dealer_form_tokens'] = tokens + [token]
        return self._render_form(token)

    @http.route('/dealer-application/submit', type='http', auth='public', website=True,
                methods=['POST'], sitemap=False, captcha='dealer_application')
    def application_submit(self, **data):
        token = str(data.get('form_token', ''))
        if not token or token not in request.session.get('dealer_form_tokens', []):
            return self._render_form('', data, {'form': 'This form has expired. Open a new application and try again.'}, 400)
        Application = request.env['ehs.dealer.application'].sudo()
        # Lock the nonce across workers so double submissions create one customer.
        lock_key = int.from_bytes(hashlib.sha256(token.encode()).digest()[:8], 'big', signed=True)
        request.env.cr.execute('SELECT pg_advisory_xact_lock(%s)', [lock_key])
        existing = Application.search_count([('submission_key', '=', token)])
        if existing:
            return request.redirect('/dealer-application/received', code=303)
        if data.get('website_url'):
            return self._render_form(token, data, {'form': 'Unable to accept the application. Please try again.'}, 400)
        secret = request.env['ir.config_parameter'].sudo().get_param('database.secret')
        address = request.httprequest.remote_addr or 'unknown'
        digest = hmac.new(secret.encode(), address.encode(), hashlib.sha256).hexdigest()
        ip_lock = int.from_bytes(bytes.fromhex(digest)[:8], 'big', signed=True)
        request.env.cr.execute('SELECT pg_advisory_xact_lock(%s)', [ip_lock])
        if Application.search_count([('ip_digest', '=', digest),
                                     ('create_date', '>=', fields.Datetime.now() - timedelta(hours=1))]) >= 5:
            return self._render_form(token, data, {'form': 'Too many applications from this connection. Please try again in an hour.'}, 429)
        values, errors = _validate(data)
        for key, label in UPLOADS:
            upload = request.httprequest.files.get(key)
            if not upload or not upload.filename:
                continue
            raw = upload.read(MAX_FILE + 1)
            filename = secure_filename(upload.filename)[:160]
            valid = len(raw) <= MAX_FILE and filename
            if filename.lower().endswith('.pdf'):
                valid = valid and raw.startswith(b'%PDF-') and b'%%EOF' in raw[-2048:]
            elif filename.lower().endswith(('.png', '.jpg', '.jpeg')):
                try:
                    with Image.open(io.BytesIO(raw)) as image:
                        valid = valid and image.format in ('PNG', 'JPEG') and image.width * image.height <= 25_000_000
                        image.verify()
                except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
                    valid = False
            else:
                valid = False
            if not valid:
                errors[key] = f'{label}: use a PDF, PNG or JPG no larger than 5 MB.'
            else:
                values[key] = base64.b64encode(raw)
                values[key.replace('_file', '_filename')] = filename
        if errors:
            return self._render_form(token, data, errors, 400)
        try:
            with request.env.cr.savepoint():
                company = request.website.company_id
                partner_values = {
                    'name': values['name'], 'is_company': True, 'company_id': company.id,
                    'street': values['street'], 'city': values['city'], 'zip': values['zip'],
                    'email': values['owner_email'], 'phone': values['owner_phone'], 'customer_rank': 1,
                }
                country = request.env['res.country'].sudo().search([('code', '=', 'US')], limit=1)
                state = request.env['res.country.state'].sudo().search([
                    ('country_id', '=', country.id), '|',
                    ('code', '=ilike', values['state_name']), ('name', '=ilike', values['state_name'])], limit=1)
                if state:
                    partner_values.update(country_id=country.id, state_id=state.id)
                # Public submissions never match/overwrite an existing customer's details.
                partner = request.env['res.partner'].sudo().with_context(
                    tracking_disable=True, mail_create_nosubscribe=True,
                    mail_create_nolog=True).create(partner_values)
                values.update(partner_id=partner.id, company_id=company.id,
                              website_id=request.website.id, submission_key=token, ip_digest=digest,
                              credit_terms=CREDIT_TERMS, guarantee_terms=GUARANTEE_TERMS)
                Application.create(values)
        except (ValidationError, UserError):
            return self._render_form(token, data, {'form': 'We could not save this application. Check your details and try again. Please reselect documents and sign again.'}, 400)
        return request.redirect('/dealer-application/received', code=303)

    @http.route('/dealer-application/received', type='http', auth='public', website=True,
                methods=['GET'], sitemap=False)
    def application_received(self, **kwargs):
        response = request.render('ehs_dealer_application.application_received')
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return response
