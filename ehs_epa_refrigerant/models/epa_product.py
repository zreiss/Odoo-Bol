from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class ResCompany(models.Model):
    _inherit = 'res.company'

    epa_category_id = fields.Many2one('product.category', string='Refrigerants category')
    epa_enabled = fields.Boolean(string='Enforce EPA refrigerant controls', default=False)
    epa_start_date = fields.Date(string='EPA recordkeeping start date')

    def write(self, vals):
        if {'epa_category_id', 'epa_enabled', 'epa_start_date'} & set(vals):
            self.env['ehs.epa.credential']._check_epa_user(manager=True)
            for company in self:
                enabled = vals.get('epa_enabled', company.epa_enabled)
                root = vals.get('epa_category_id', company.epa_category_id.id)
                start = vals.get('epa_start_date', company.epa_start_date)
                if enabled and (not root or not start):
                    raise ValidationError(_('Choose the Refrigerants category and recordkeeping start date before enabling EPA controls.'))
                if enabled and fields.Date.to_date(start) > fields.Date.today():
                    raise ValidationError(_('Use today or an earlier recordkeeping start date. Enable controls only when the business is ready.'))
        return super().write(vals)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    epa_required = fields.Boolean(
        string='EPA required outside category',
        help='Also restrict this refrigerant when it is outside the selected Refrigerants category.',
    )
    epa_refrigerant = fields.Char(string='Refrigerant designation', help='For example: R-410A.')
    epa_net_lb = fields.Float(
        string='Net refrigerant lb per base unit', digits=(16, 4),
        help='Net refrigerant contents, not cylinder or shipping weight. Alternative selling units are converted to the product base unit.',
    )

    @api.constrains('epa_net_lb')
    def _check_epa_contents(self):
        if any(product.epa_net_lb < 0 for product in self):
            raise ValidationError(_('Net refrigerant contents cannot be negative.'))

    @api.model_create_multi
    def create(self, vals_list):
        if any({'epa_required', 'epa_refrigerant', 'epa_net_lb'} & set(vals) for vals in vals_list):
            self.env['ehs.epa.credential']._check_epa_user(manager=True)
        return super().create(vals_list)

    def write(self, vals):
        if {'epa_required', 'epa_refrigerant', 'epa_net_lb'} & set(vals):
            self.env['ehs.epa.credential']._check_epa_user(manager=True)
        if 'categ_id' in vals:
            new_category = self.env['product.category'].browse(vals['categ_id'])
            for product in self:
                for company in self.env['res.company'].sudo().search([]):
                    root = company.epa_category_id
                    new_required = bool(root and new_category and str(root.id) in (new_category.parent_path or '').split('/'))
                    if (product._epa_is_required(company) or new_required) and vals['categ_id'] != product.categ_id.id:
                        self.env['ehs.epa.credential']._check_epa_user(manager=True)
        return super().write(vals)

    def _epa_is_required(self, company):
        self.ensure_one()
        if self.epa_required:
            return True
        root = company.sudo().epa_category_id
        return bool(root and self.categ_id and str(root.id) in (self.categ_id.parent_path or '').split('/'))


class ProductCategory(models.Model):
    _inherit = 'product.category'

    def write(self, vals):
        if 'parent_id' in vals:
            roots = self.env['res.company'].sudo().search([]).epa_category_id
            if roots and self.search_count([
                '|', ('id', 'child_of', roots.ids), ('id', 'parent_of', roots.ids),
                ('id', 'in', self.ids),
            ]):
                self.env['ehs.epa.credential']._check_epa_user(manager=True)
        return super().write(vals)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _epa_is_required(self, company):
        self.ensure_one()
        return self.product_tmpl_id._epa_is_required(company)

    def _epa_quantity(self, quantity, uom):
        self.ensure_one()
        if not self.epa_refrigerant or self.epa_net_lb <= 0:
            raise UserError(_('%s: enter the refrigerant designation and net pounds per base unit on the product.') % self.display_name)
        if len(self.product_tmpl_id.product_variant_ids) > 1:
            raise UserError(_('%s: use a separate product for each cylinder size before selling regulated refrigerant.') % self.display_name)
        if not uom or not uom._has_common_reference(self.uom_id):
            raise UserError(_('%s: the selling unit cannot be converted to the configured refrigerant base unit.') % self.display_name)
        units = uom._compute_quantity(quantity, self.uom_id, round=False)
        return units, units * self.epa_net_lb
