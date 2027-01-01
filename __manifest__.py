
{
    'name': 'Agricultural Rental System',
    'version': '1.0.0',
    'category': 'Services',
    'summary': 'Agricultural Machinery Rental and Management',

    'depends': [
        'base',
        'contacts',
        'website',
        'mail',
        'account',
        'hr',
        'fleet',
        'stock',
        'maintenance',
    ],

    'data': [
        'security/ir.access.csv',
        'views/subsidy_views.xml',
        'views/operator_payout_views.xml',
        'views/khata_views.xml',
        'views/invoice_views.xml',  
        'views/menu_views.xml',
         ],

    'application': True,
    'installable': True,
    'license': 'LGPL-3',
}
