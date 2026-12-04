"""The public field allowlist and shared labels; no submitted HTML is trusted."""


def text(name, label, kind='char', required=False, options=None):
    return {'name': name, 'label': label, 'kind': kind,
            'required': required, 'options': options or []}


YES_NO = [('yes', 'Yes'), ('no', 'No')]
BUSINESS_TYPES = [
    ('dealer', 'Dealer'), ('wholesaler', 'Wholesaler'),
    ('hvac_contractor', 'HVAC Contractors'), ('government', 'Government'),
    ('corporate', 'Corporate'), ('congregation', 'Congregation'),
]
SECTIONS = [
    ('Company information', [
        text('name', 'Company name', required=True),
        text('street', 'Street address', required=True),
        text('city', 'City', required=True),
        text('state_name', 'State', required=True),
        text('zip', 'ZIP code', required=True),
        text('tax_id', 'Tax ID number'),
        text('epa_certified', 'EPA certified?', 'selection', True, YES_NO),
        text('epa_type', 'EPA Type'),
        text('epa_number', 'EPA certification number'),
        text('business_type', 'Business type', 'selection', True, BUSINESS_TYPES),
        text('sales_rep', 'Sales representative'),
        text('sales_rep_extension', 'Representative extension'),
    ]),
    ('Contact information', [
        text(f'{role}_{key}', f'{role.title()} — {label}', kind,
             role == 'owner' and key in ('first_name', 'last_name', 'email', 'phone'))
        for role in ('owner', 'buyer', 'manager')
        for key, label, kind in [
            ('first_name', 'First name', 'char'), ('last_name', 'Last name', 'char'),
            ('phone', 'Phone', 'tel'), ('fax', 'Fax', 'tel'), ('email', 'Email', 'email'),
        ]
    ]),
    ('Organization and operations', [
        text('organization', 'Organizational form', 'selection', True, [
            ('sole_proprietor', 'Sole proprietor'), ('partnership', 'Partnership'),
            ('corporation', 'Corporation'),
        ]),
        text('incorporation_date', 'Incorporation date', 'date'),
        text('incorporation_state', 'State of incorporation'),
        text('bankrupt', 'Has the firm or any principals ever been bankrupt?', 'selection', True, YES_NO),
        text('bankruptcy_explanation', 'If yes, please explain', 'text'),
        text('location_type', 'Business location', 'selection', False, [
            ('home', 'Home'), ('commercial', 'Commercial building')]),
        text('occupancy', 'Location ownership', 'selection', False, [('own', 'Own'), ('rent', 'Rent')]),
        text('employees', 'Number of employees', 'integer'),
        text('years_operation', 'Years in operation', 'integer'),
        text('trucks', 'Number of trucks on the road', 'integer', True),
        text('technicians', 'Number of technicians', 'integer', True),
        text('duns', 'Dun & Bradstreet number'),
        text('annual_sales', 'Annual sales volume', 'selection', False, [
            ('1m_5m', '$1,000,000–$5,000,000'),
            ('5m_10m', '$5,000,000–$10,000,000'), ('other', 'Other amount')]),
        text('annual_sales_other', 'Other annual sales amount (USD)', 'money'),
    ]),
]
for index in range(1, 5):
    SECTIONS.append((f'Trade reference {index}', [
        text(f'trade_{index}_{key}', label, kind)
        for key, label, kind in [
            ('name', 'Company name', 'char'), ('street', 'Address', 'char'),
            ('city', 'City', 'char'), ('state', 'State', 'char'), ('zip', 'ZIP code', 'char'),
            ('phone', 'Phone', 'tel'), ('fax', 'Fax', 'tel'),
            ('business', 'Type of business', 'char'), ('terms', 'Payment terms', 'char'),
        ]
    ]))
for index in range(1, 3):
    SECTIONS.append((f'Bank reference {index}', [
        text(f'bank_{index}_{key}', label, kind)
        for key, label, kind in [
            ('name', 'Bank name', 'char'), ('street', 'Address', 'char'),
            ('city', 'City', 'char'), ('state', 'State', 'char'), ('zip', 'ZIP code', 'char'),
            ('account_type', 'Type of account', 'char'), ('account_number', 'Account number', 'char'),
            ('contact', 'Contact person', 'char'), ('phone', 'Phone', 'tel'), ('fax', 'Fax', 'tel'),
        ]
    ]))
SIGNER_FIELDS = [
    text('signer_name', 'Application signer — full name', required=True),
    text('signer_title', 'Signer title', required=True),
    text('signed_date', 'Application signature date', 'date', True),
    text('guarantor_name', 'Owner / guarantor — printed full name', required=True),
    text('guarantee_date', 'Personal guarantee signature date', 'date', True),
    text('guarantor_address', 'Guarantor home address', required=True),
    text('guarantor_phone', 'Guarantor home phone', 'tel', True),
]
FORM_FIELDS = [field for _title, fields in SECTIONS for field in fields] + SIGNER_FIELDS
UPLOADS = [
    ('incorporation_file', 'Certificate of incorporation'),
    ('resale_file', 'Resale certificate'),
    ('financial_file', 'Recent financial statement'),
]
CREDIT_TERMS = '''I hereby certify that all information presented on this application is correct to the best of my knowledge. My signature below constitutes an authorization for Second Ave Supply DBA Eastern HVAC Supply (EHS) to contact the above references and investigate my personal credit & financial records so that "Second Ave Supply DBA Eastern HVAC Supply (EHS)" may consider granting net terms privileges to us. As part of such investigation, I authorize "Second Ave Supply DBA Eastern HVAC Supply (EHS)" to request and obtain consumer credit reports on me in connection to opening, monitoring, renewal or extension of this and other accounts with "Second Ave Supply DBA Eastern HVAC Supply (EHS)". We believe our company is financially able to meet all of the commitments which we have made, and that we will make prompt payments. Should those terms now or at any future date include a service change for late payments or collection and attorney fees in the event of legal action, we agree to pay 1.5% per month on unpaid balances or max allowed by law which ever is less. In addition, my signature below signifies approval for my bank and creditors to respond to any credit inquiries about us.'''
GUARANTEE_TERMS = '''By signing the application, I acknowledge that I have personally guaranteed the debts and obligations of my business and agree that I am personally obligated to perform all of the terms of and make all payments to Second Ave Supply DBA Eastern HVAC Supply (EHS) required by, the agreement of which this application is a part.'''
