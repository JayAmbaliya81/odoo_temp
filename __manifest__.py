{
    'name': 'Dharti Agri Rentals',
    'version': '20.0.2.0.0',
    'category': 'Services/Agriculture',
    'summary': (
        'Farmer bookings, fleet management, machine dispatch, '
        'rain queue, maintenance and customer follow-up'
    ),
    'description': """
Dharti Agri Rentals - Complete Management System
================================================

Part 1: Booking Desk
--------------------
* Farmer and Village Directory
* Configurable district bigha-to-acre conversion
* Directory of 40 villages around Indore
* Saved field profiles with automatic area conversion
* Booking intake and workflow management
* Crop and service selection
* Group bookings and agreed group rates
* Hindi confirmation messages
* Customer follow-up calls and chatter notes

Part 2: Agri Machine Manager
----------------------------
* Agricultural machine and fleet management
* Machine scheduling and dispatch management
* Dispatch guards
* Rain queue management
* Booking rescheduling
* Engine-hour-based maintenance
* Employee management integration
* Stock and inventory integration
* Daily service checks and straw reaper follow-ups
    """,
    'author': 'Dharti Agri Rentals Team',
    'license': 'LGPL-3',

    'excludes': ['agri_machine_manager'],
    'depends': [
        'base',
        'contacts',
        'hr',
        'maintenance',
        'stock',
        'mail',
    ],

    'data': [
        # Security
        'security/agri_booking_security.xml',
        'security/ir.access.csv',

        # Master Data
        'data/ir_sequence_data.xml',
        'data/agri_district_village_data.xml',
        'data/agri_group_rate_data.xml',
        'data/dispatch_guard.xml',

        # Booking Desk Wizards
        'wizard/agri_call_note_wizard_views.xml',

        # Booking Desk Views
        'views/agri_district_views.xml',
        'views/agri_village_views.xml',
        'views/res_partner_views.xml',
        'views/agri_field_views.xml',
        'views/agri_group_rate_views.xml',
        'views/agri_booking_views.xml',

        # Machine Management Views
        'views/machine_views.xml',
        'views/schedule_views.xml',

        # Machine Management Wizards
        'wizard/reschedule_views.xml',

        # Menus
        'views/agri_booking_menus.xml',
        'views/menus.xml',

        # Scheduled Actions
        'data/cron.xml',
    ],

    'installable': True,
    'application': True,
    'auto_install': False,
}