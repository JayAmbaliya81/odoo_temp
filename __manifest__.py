{
    'name': 'Dharti Field & Tools',
    'version': '1.0',
    'summary': 'Field job logging, diesel tracking, and small tools rental for Dharti Agri Rentals',
    'category': 'Operations',
    'depends': ['base', 'mail', 'contacts', 'fleet', 'hr', 'stock'],
    'data': [
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'views/menus.xml',
        'views/job_log_views.xml',
        'views/diesel_log_views.xml',
        'views/tool_rental_views.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
