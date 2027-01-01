{
    'name': 'Dharti Agri Rentals - Booking Desk',
    'version': '20.0.1.0.0',
    'category': 'Services/Agriculture',
    'summary': 'Farmer & village directory, saved field profiles, booking intake, and Hindi confirmations',
    'description': """
Dharti Agri Rentals - Part 1: Booking Desk
==========================================
* Farmer & Village Directory: Extend res.partner with farmer flag, village, and configurable district bigha-to-acre conversion (40 villages around Indore).
* Saved Field Profiles (dharti.field): Store field name, village, area in bigha, auto-calculated area in acres, and usual crop for instant reuse on repeat bookings.
* Booking Intake (dharti.booking): List, Form, Search, and Kanban views with Inquiry -> Confirmed -> Scheduled -> In Progress -> Done -> Cancelled workflow, request source, service requested, crop, preferred date/time, and group booking with agreed group rates.
* Hindi Confirmation Notifications: One-click pre-formatted Hindi confirmation message logged in Odoo Chatter along with follow-up call notes.
    """,
    'author': 'Dharti Agri Rentals Team',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'contacts',
        'mail',
    ],
    'data': [
        'security/agri_booking_security.xml',
        'data/ir_sequence_data.xml',
        'data/agri_district_village_data.xml',
        'data/agri_group_rate_data.xml',
        'wizard/agri_call_note_wizard_views.xml',
        'views/agri_district_views.xml',
        'views/agri_village_views.xml',
        'views/res_partner_views.xml',
        'views/agri_field_views.xml',
        'views/agri_group_rate_views.xml',
        'views/agri_booking_views.xml',
        'views/agri_booking_menus.xml',
        'security/ir.access.csv',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
