{
    'name': 'Eastern HVAC Dealer Applications',
    'version': '19.0.1.0.0',
    'category': 'Sales/CRM',
    'summary': 'Online dealer applications and private customer review',
    'depends': ['website', 'contacts', 'account'],
    'data': [
        'security/dealer_security.xml',
        'security/ir.model.access.csv',
        'views/dealer_views.xml',
        'views/application_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'ehs_dealer_application/static/src/frontend/application.js',
            'ehs_dealer_application/static/src/frontend/application.xml',
            'ehs_dealer_application/static/src/frontend/application.scss',
        ],
        'web.assets_backend': [
            'ehs_dealer_application/static/src/backend/review.js',
            'ehs_dealer_application/static/src/backend/review.xml',
            'ehs_dealer_application/static/src/backend/review.scss',
        ],
        'web.assets_tests': [
            'ehs_dealer_application/static/tests/tours/application.js',
        ],
    },
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
