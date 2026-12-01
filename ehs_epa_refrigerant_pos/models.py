from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    @api.model
    def _load_pos_data_domain(self, data, config):
        domain = super()._load_pos_data_domain(data, config)
        if config.company_id.epa_enabled:
            domain += [('epa_required', '=', False)]
            if config.company_id.epa_category_id:
                domain += [('categ_id', 'not child_of', config.company_id.epa_category_id.id)]
        return domain


class ProductProduct(models.Model):
    _inherit = 'product.product'

    epa_pos_restricted = fields.Boolean(compute='_compute_epa_pos_restricted')

    @api.depends_context('company')
    def _compute_epa_pos_restricted(self):
        for product in self:
            product.epa_pos_restricted = bool(self.env.company.epa_enabled and product._epa_is_required(self.env.company))

    @api.model
    def _load_pos_data_fields(self, config):
        return super()._load_pos_data_fields(config) + ['epa_pos_restricted']

    @api.model
    def _load_pos_data_read(self, records, config):
        return super(ProductProduct, self.with_company(config.company_id))._load_pos_data_read(records.with_company(config.company_id), config)


class PosOrder(models.Model):
    _inherit = 'pos.order'

    @api.model
    def epa_check_pos_products(self, config_id, product_ids):
        config = self.env['pos.config'].browse(config_id)
        config.check_access('read')
        if config.company_id not in self.env.companies:
            raise ValidationError(_('Select an allowed company.'))
        if config.company_id.epa_enabled:
            products = self.env['product.product'].browse(product_ids).exists()
            if any(product._epa_is_required(config.company_id) for product in products):
                raise UserError(_('Sell refrigerant through a Sales order with a verified EPA account. Refrigerant Point of Sale payments are disabled.'))
        return True

    def _process_order(self, order, existing_order):
        config_id = order.get('config_id')
        if config_id:
            products = [command[2]['product_id'] for command in order.get('lines', [])
                        if len(command) > 2 and isinstance(command[2], dict) and command[2].get('qty', 0) > 0 and command[2].get('product_id')]
            self.epa_check_pos_products(config_id, products)
        return super()._process_order(order, existing_order)


class EpaProductTemplate(models.Model):
    _inherit = 'product.template'

    def write(self, vals):
        if {'epa_required', 'categ_id'} & set(vals):
            if self.env['pos.session'].sudo().search_count([
                ('state', '!=', 'closed'), ('company_id.epa_enabled', '=', True),
            ]):
                raise UserError(_('Close and refresh Point of Sale sessions before changing EPA product classification.'))
        return super().write(vals)


class ResCompany(models.Model):
    _inherit = 'res.company'

    def write(self, vals):
        if vals.get('epa_enabled') or vals.get('epa_category_id'):
            if self.env['pos.session'].sudo().search_count([('company_id', 'in', self.ids), ('state', '!=', 'closed')]):
                raise UserError(_('Close all Point of Sale sessions before enabling or changing EPA controls. Reopen and refresh the devices afterward.'))
        return super().write(vals)
