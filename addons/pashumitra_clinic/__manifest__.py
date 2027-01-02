{
    'name': 'PashuMitra Pet Clinic',
    'version': '20.0.2.0.0',
    'category': 'Services',
    'summary': 'Pet owners, multi-pet profiles, clinic resources, and appointment booking for PashuMitra Pet Care',
    'description': """
PashuMitra Pet Clinic Management System (Stage 2).

Core capabilities:
- Family/owner contact records linked to multiple pets
- Pet profiles with photo, temperament, allergies, microchip, and certificate attachments
- Fast search across pet name, code, owner name, phone, breed, microchip, and allergies
- Clinic staff and room master records
- Conflict-safe scheduling, owner portal and queued reminders
    """,
    'author': 'PashuMitra Team',
    'license': 'LGPL-3',
    'depends': ['base', 'mail', 'contacts', 'portal', 'account', 'stock', 'product_expiry', 'l10n_in'],
    'data': [
        'security/pashumitra_security.xml',
        'data/ir_sequence_data.xml',
        'views/pashumitra_pet_views.xml',
        'views/pashumitra_staff_views.xml',
        'views/pashumitra_room_views.xml',
        'views/pashumitra_appointment_views.xml',
        'views/res_partner_views.xml',
        'views/booking.xml',
        'views/medical.xml',
        'data/kennels.xml',
        'views/boarding.xml',
        'data/services.xml',
        'views/billing.xml',
        'views/pashumitra_menus.xml',
        'security/ir.access.csv',
    ],
    'demo': [
        'demo/pashumitra_demo.xml',
    ],
    'installable': True,
    'application': True,
}
