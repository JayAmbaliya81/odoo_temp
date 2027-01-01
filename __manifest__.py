
{
    'name': 'Dharti Agri Rentals',
    'version': '20.0.2.0.0',
    'category': 'Services/Agriculture',
    'summary': (
        'Farmer bookings, fleet management, machine dispatch, '
        'rain queue, maintenance and customer follow-up'
        'rain queue, maintenance, field job logging, diesel tracking, and small tools rental'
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

Part 3: Dharti Field & Tools
----------------------------
* Field job logging with hour-meter and downtime tracking
* Diesel log tracking standalone and per job
* Small tools rental with deposit, late fee, and damage settlement
    """,
    'author': 'Dharti Agri Rentals Team',
    'license': 'LGPL-3',

    'excludes': ['agri_machine_manager'],
    'depends': [
        'base',
        'contacts',
        'fleet',
        'hr',
        'maintenance',
        'stock',
        'mail',
        'account',
    ],

    'data': [
        # Security
        'security/agri_booking_security.xml',
        'security/ir.access.csv',

        # Master Data
        'data/ir_sequence_data.xml',
        'data/sequence.xml',
        'data/agri_district_village_data.xml',
        'data/agri_group_rate_data.xml',
        'data/dispatch_guard.xml',
        'data/machine_pricing_data.xml',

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

        # Field & Tools Views
        'views/job_log_views.xml',
        'views/diesel_log_views.xml',
        'views/tool_rental_views.xml',

        # Accounting & Owner Dashboard Views
        'views/subsidy_views.xml',
        'views/operator_payout_views.xml',
        'views/khata_views.xml',
        'views/invoice_views.xml',
        'views/machine_pricing_views.xml',
        'views/maintenance_cost_views.xml',
        'views/owner_dashboard_views.xml',
        'views/menu_views.xml',
        'views/owner_dashboard_menu.xml',

        # Reports
        'report/owner_dashboard_report.xml',

        # Scheduled Actions
        'data/cron.xml',
    ],

    'application': True,
    'installable': True,
    'auto_install': False,
}
