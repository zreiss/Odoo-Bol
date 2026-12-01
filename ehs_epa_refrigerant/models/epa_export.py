import base64
import io

import xlsxwriter

from odoo import fields, models, _
from odoo.exceptions import ValidationError


COLUMNS = [
    ('date', 'Sale Date'), ('document', 'Invoice / Order #'), ('purchaser', 'Purchaser / Company'),
    ('refrigerant', 'Refrigerant Type'), ('size', 'Container Size'), ('qty', 'Qty Containers'),
    ('total', 'Total Qty Refrigerant (lb)'), ('eligibility', 'Purchaser Eligibility / Documentation'),
    ('buyer', 'Tech / Authorized Buyer'), ('proof', 'Cert Copy / Employer Proof on File'),
    ('resale', 'Resale Only?'), ('seller', 'Seller Initials'), ('notes', 'Notes'),
]


class EpaLogExport(models.TransientModel):
    _name = 'ehs.epa.log.export'
    _description = 'Export EPA Refrigerant Retailer Log'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    date_from = fields.Date(required=True, default=lambda self: fields.Date.today().replace(day=1))
    date_to = fields.Date(required=True, default=fields.Date.today)
    customer_id = fields.Many2one('res.partner', string='Customer (optional)')
    product_id = fields.Many2one('product.product', string='Refrigerant product (optional)')
    export_format = fields.Selection([('pdf', 'PDF'), ('xlsx', 'Excel')], default='pdf', required=True)
    output_file = fields.Binary(attachment=False, readonly=True)
    output_name = fields.Char(readonly=True)

    def _get_rows(self):
        self.ensure_one()
        self.check_access('read')
        if self.company_id not in self.env.companies:
            raise ValidationError(_('Select an allowed company.'))
        if self.date_from > self.date_to:
            raise ValidationError(_('The start date must not be after the end date.'))
        domain = [('company_id', '=', self.company_id.id), ('live', '=', True)]
        if self.customer_id:
            domain.append(('partner_id', '=', self.customer_id.commercial_partner_id.id))
        if self.product_id:
            domain.append(('product_id', '=', self.product_id.id))
        # Include future invoice links when allocating earlier handovers; filter
        # by the retained first-sale date only after deduplicating quantities.
        events = self.env['ehs.epa.sale.log'].search(domain)
        start, end = fields.Date.to_string(self.date_from), fields.Date.to_string(self.date_to)
        return [row for row in events._report_rows() if start <= row['date'] <= end]

    def action_export(self):
        self.ensure_one()
        rows = self._get_rows()
        if self.export_format == 'pdf':
            return self.env.ref('ehs_epa_refrigerant.action_report_epa_log').report_action(self)
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False})
        sheet = book.add_worksheet('EPA Refrigerant Log')
        title = book.add_format({'bold': True, 'font_size': 16})
        heading = book.add_format({'bold': True, 'text_wrap': True, 'bg_color': '#E7EDF0', 'border': 1})
        sheet.merge_range(0, 0, 0, 12, self.company_id.name + ' — EPA Refrigerant Retailer Log', title)
        source = self.env['ir.config_parameter'].sudo().get_param('web.base.url', 'Odoo')
        sheet.merge_range(1, 0, 1, 12, '%s to %s | Source: %s | Retrieved: %s UTC' % (self.date_from, self.date_to, source, fields.Datetime.now()))
        sheet.merge_range(2, 0, 2, 12, 'Retain records and supporting proof for at least 3 years. Adjustments are separate; original gross sales retained.')
        for col, (key, label) in enumerate(COLUMNS):
            sheet.write(4, col, label, heading)
        for index, row in enumerate(rows, start=5):
            for col, (key, label) in enumerate(COLUMNS):
                sheet.write(index, col, row[key])
        if not rows:
            sheet.write(5, 0, 'No refrigerant sales in this period.')
        sheet.freeze_panes(5, 0)
        sheet.autofilter(4, 0, max(5, len(rows) + 4), 12)
        sheet.set_column(0, 1, 20)
        sheet.set_column(2, 2, 30)
        sheet.set_column(3, 12, 23)
        sheet.set_column(12, 12, 60)
        book.close()
        self.write({'output_file': base64.b64encode(output.getvalue()), 'output_name': 'EPA-Refrigerant-%s-%s.xlsx' % (self.date_from, self.date_to)})
        return {'type': 'ir.actions.act_url', 'url': '/web/content?model=ehs.epa.log.export&id=%s&field=output_file&filename_field=output_name&download=true' % self.id, 'target': 'download'}


class ReportEpaLog(models.AbstractModel):
    _name = 'report.ehs_epa_refrigerant.report_epa_log'
    _description = 'EPA Retailer Sales Log Report'

    def _get_report_values(self, docids, data=None):
        docs = self.env['ehs.epa.log.export'].browse(docids)
        return {'doc_ids': docids, 'doc_model': 'ehs.epa.log.export', 'docs': docs,
                'columns': COLUMNS, 'rows_by_doc': {doc.id: doc._get_rows() for doc in docs},
                'generated_at': fields.Datetime.now(),
                'source_url': self.env['ir.config_parameter'].sudo().get_param('web.base.url', 'Odoo')}
