{
    'name': 'EPA Refrigerant POS Protection',
    'version': '19.0.1.0.0',
    'depends': ['ehs_epa_refrigerant', 'point_of_sale'],
    'auto_install': True,
    'assets': {'point_of_sale._assets_pos': ['ehs_epa_refrigerant_pos/static/src/epa_pos.js']},
    'installable': True,
    'license': 'LGPL-3',
}
