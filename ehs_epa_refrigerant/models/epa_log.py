from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


class EpaSaleLog(models.Model):
    _name = 'ehs.epa.sale.log'
    _description = 'Retained EPA Refrigerant Sale Evidence'
    _order = 'occurred_at, id'
    _rec_name = 'document'

    company_id = fields.Many2one('res.company', required=True, ondelete='restrict', index=True)
    partner_id = fields.Many2one('res.partner', required=True, ondelete='restrict')
    purchaser = fields.Char(required=True)
    purchaser_address = fields.Text()
    account_ref = fields.Char()
    product_id = fields.Many2one('product.product', required=True, ondelete='restrict')
    refrigerant = fields.Char(required=True)
    container_lb = fields.Float(digits=(16, 4))
    quantity = fields.Float(digits=(16, 4))
    total_lb = fields.Float(digits=(16, 4))
    occurred_at = fields.Datetime(required=True)
    sale_date = fields.Date(required=True, index=True)
    document = fields.Char(required=True)
    event_type = fields.Selection([
        ('invoice', 'Invoiced sale'), ('delivery', 'Customer handover'),
        ('credit', 'Credit adjustment'), ('return', 'Physical return'),
    ], required=True)
    invoice_line_id = fields.Many2one('account.move.line', ondelete='restrict', index=True)
    stock_move_id = fields.Many2one('stock.move', ondelete='restrict', index=True)
    sale_line_id = fields.Many2one('sale.order.line', ondelete='restrict', index=True)
    credential_id = fields.Many2one('ehs.epa.credential', ondelete='restrict')
    credential_type = fields.Char()
    license_number = fields.Char()
    technician = fields.Char()
    buyer = fields.Char()
    seller = fields.Char()
    eligibility = fields.Char()
    proof = fields.Char()
    notes = fields.Text()
    live = fields.Boolean(default=True, required=True, index=True)
    void_reason = fields.Char()
    resolution = fields.Selection([
        ('linked', 'Linked'), ('standalone', 'Standalone document'),
        ('review', 'Document allocation needs review'),
    ], default='linked', required=True)
    report_quantity = fields.Float(compute='_compute_report_quantity', string='Report containers')
    report_lb = fields.Float(compute='_compute_report_quantity', string='Report net lb')

    _live_invoice_unique = models.UniqueIndex('(invoice_line_id) WHERE live AND invoice_line_id IS NOT NULL')
    _live_stock_unique = models.UniqueIndex('(stock_move_id) WHERE live AND stock_move_id IS NOT NULL')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('EPA sales evidence is generated from completed sales documents, not entered manually.'))

    def write(self, vals):
        raise AccessError(_('EPA sales evidence is retained. Correct the source document instead.'))

    def unlink(self):
        raise UserError(_('EPA sales evidence cannot be deleted.'))

    @api.model
    def _append(self, company, partner, product, quantity, uom, credential, **source):
        """Internal trusted document hooks only. No RPC/context escape hatch."""
        # Serialize duplicate completion callbacks by their exact source row.
        source_key = 'invoice_line_id' if source.get('invoice_line_id') else 'stock_move_id'
        source_id = source.get(source_key)
        if source_id:
            table = 'account_move_line' if source_key == 'invoice_line_id' else 'stock_move'
            self.env.cr.execute('SELECT id FROM ' + table + ' WHERE id = %s FOR UPDATE', [source_id])
            existing = self.sudo().search([(source_key, '=', source_id), ('live', '=', True)], limit=1)
            if existing:
                return existing
        units, pounds = product._epa_quantity(quantity, uom)
        timestamp = source.pop('occurred_at', False) or fields.Datetime.now()
        date = source.pop('sale_date', False) or fields.Date.to_date(timestamp)
        account = partner.commercial_partner_id
        if company.epa_start_date and fields.Date.to_date(date) < company.epa_start_date:
            raise UserError(_('This transaction predates the EPA launch date. Keep it in a separately labelled historical review; do not backdate verified sales evidence.'))
        vals = {
            'company_id': company.id, 'partner_id': account.id,
            'purchaser': account.display_name, 'purchaser_address': account.contact_address,
            'account_ref': account.ref, 'product_id': product.id,
            'refrigerant': product.epa_refrigerant, 'container_lb': product.epa_net_lb,
            'quantity': units, 'total_lb': pounds, 'occurred_at': timestamp, 'sale_date': date,
            'credential_id': credential.id or False,
            'credential_type': credential.credential_type or '',
            'license_number': credential.number or '', 'technician': credential.technician_name or '',
            'buyer': partner.name, 'seller': self.env.user.name,
            'eligibility': ('608 Employer' if credential.employer_required else '608 Technician') if credential else 'Linked adjustment / review required',
            'proof': ('License copy; employer evidence' if credential.employer_required else 'License copy') if credential else 'See original sale',
            **source,
        }
        return super(EpaSaleLog, self.sudo()).create(vals)

    def _void(self, reason):
        return super(EpaSaleLog, self.sudo()).write({'live': False, 'void_reason': reason})

    def _compute_report_quantity(self):
        for record in self:
            record.report_quantity = 0
            record.report_lb = 0
        if not self:
            return
        peers = self.sudo().search([
            ('company_id', 'in', self.company_id.ids), ('live', '=', True),
            '|', ('sale_line_id', 'in', self.sale_line_id.ids), ('id', 'in', self.ids),
        ])
        for row in peers.with_user(self.env.user)._report_rows():
            if row['_event_id'] in self.ids:
                record = self.browse(row['_event_id'])
                record.report_quantity += row['qty']
                record.report_lb += row['total']

    def _report_rows(self):
        """Union of invoiced and handed-over units, not their sum.

        Allocate positive gross invoice/delivery quantities FIFO per exact SO line.
        Refunds and physical returns are separate informational rows, never used to
        reopen sale coverage. Original sale dates and evidence remain unchanged.
        """
        groups = defaultdict(list)
        rows = []
        for event in self.sorted(lambda item: (item.occurred_at, item.id)):
            if not event.live:
                continue
            key = (event.company_id.id, event.sale_line_id.id, event.product_id.id)
            if not event.sale_line_id:
                key += (event.id,)
            groups[key].append(event)
        for events in groups.values():
            invoices = [event for event in events if event.event_type == 'invoice' and event.resolution != 'review']
            deliveries = [event for event in events if event.event_type == 'delivery' and event.resolution != 'review']
            remaining = {event.id: event.quantity for event in invoices + deliveries}
            for delivery in deliveries:
                for invoice in invoices:
                    matched = min(remaining[delivery.id], remaining[invoice.id])
                    if matched <= 0.00001:
                        continue
                    first = min((delivery, invoice), key=lambda event: (event.sale_date, event.occurred_at, event.id))
                    rows.append(first._row(matched, invoice.document + ' / ' + delivery.document, 'Invoiced; handover linked'))
                    remaining[delivery.id] -= matched
                    remaining[invoice.id] -= matched
            for event in events:
                if event.resolution == 'review':
                    rows.append(event._row(0, event.document, 'REVIEW REQUIRED: unresolved source quantity allocation; source quantity %s' % event.quantity))
                elif event.event_type in ('invoice', 'delivery'):
                    qty = remaining[event.id]
                    if qty > 0.00001:
                        note = 'Awaiting invoice — equivalent handover record' if event.event_type == 'delivery' else 'Invoiced sale'
                        if not event.sale_line_id:
                            note += '; standalone: not automatically matched to other documents'
                        rows.append(event._row(qty, event.document, note))
                else:
                    rows.append(event._row(event.quantity, event.document,
                        'ADJUSTMENT ONLY — original gross sale retained; do not subtract both return and credit'))
        return sorted(rows, key=lambda row: (row['date'], row['document'], row['_event_id']))

    def _row(self, quantity, document, note):
        self.ensure_one()
        return {
            '_event_id': self.id, 'date': fields.Date.to_string(self.sale_date),
            'document': document, 'purchaser': self.purchaser,
            'refrigerant': self.refrigerant, 'size': '%g lb' % self.container_lb,
            'qty': quantity, 'total': quantity * self.container_lb,
            'eligibility': self.eligibility, 'buyer': self.buyer or self.technician,
            'proof': self.proof, 'resale': 'No',
            'seller': ''.join(word[0].upper() for word in self.seller.split() if word),
            'notes': '; '.join(filter(None, [note, self.notes])),
            'adjustment': self.event_type in ('credit', 'return'),
        }
