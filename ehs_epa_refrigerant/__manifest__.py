{
    'name': 'EPA Refrigerant Account Records',
    'version': '19.0.2.0.0',
    'category': 'Sales/Sales',
    'summary': 'EPA 608 account evidence, refrigerant sale checks and retailer logs',
    'description': """
Private, retained EPA account evidence, category-based sales restrictions,
invoice and handover records, and PDF/Excel retailer logs. Controls default OFF
and require reviewed company/product setup before enablement. Optional website
and POS bridges install with their respective sales applications.

Custom payment/credit integrations require Staging verification before use.
See README for deployment prerequisites and unresolved-document limitations.
    """,
    'depends': ['sale_management', 'sale_stock', 'stock_account', 'account_payment', 'web'],
    'external_dependencies': {'python': ['xlsxwriter']},
    'data': [
        'security/epa_security.xml',
        'security/ir.model.access.csv',
        'views/res_partner_views.xml',
        'views/epa_views.xml',
        'reports/epa_reports.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'ehs_epa_refrigerant/static/src/epa_account.js',
            'ehs_epa_refrigerant/static/src/epa_account.xml',
            'ehs_epa_refrigerant/static/src/epa_account.scss',
        ],
        'web.assets_tests': [
            'ehs_epa_refrigerant/static/tests/tours/epa_account.js',
            'ehs_epa_refrigerant/static/tests/tours/epa_controls.js',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
