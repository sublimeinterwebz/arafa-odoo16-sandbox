# -*- coding: utf-8 -*-

{
    "name": "Scan barcode and QR code using mobile camera and webcam | Barcode and QR code scanner widget for many2one and character field | Search any document by barcode and QR code globally using search view",
    "version": "16.0.2",
    "license": "OPL-1",
    "support": "relief.4technologies@gmail.com",
    "author": "Relief Technologies",
    "category": "Extra Tools",
    "summary": "All in one mobile barcode QR code scanner barcode and qr code scanner widget mobile barcode mobile qr code mobile qrcode barcode scanner qr code scanner mobile qrcode scanner mobile barcode scanner mobile qrcode scanner",
    "description": """

    """,
    "depends": [
        "base",
        "web",
    ],
    "data": [],
    'assets': {
        'web.assets_backend': [
            # Library
            'rt_widget_qr_cam/static/src/libs/jsQR.js',
            'rt_widget_qr_cam/static/src/libs/quagga.min.js',

            # Barcode Dialog
            'rt_widget_qr_cam/static/src/components/barcode_dialog.xml',
            'rt_widget_qr_cam/static/src/components/barcode_dialog.js',

            # Search Bar
            'rt_widget_qr_cam/static/src/search/search_bar/search_bar.xml',
            'rt_widget_qr_cam/static/src/search/search_bar/search_bar.js',
            # 'rt_widget_qr_cam/static/src/search/search_bar/search_bar.scss',

            # Many2one field
            'rt_widget_qr_cam/static/src/many2one_field/many2one_field.js',
            'rt_widget_qr_cam/static/src/many2one_field/many2one_field.xml',
            'rt_widget_qr_cam/static/src/many2one_field/many2one_field.scss',

            # char_field field
            'rt_widget_qr_cam/static/src/char_field/char_field.js',
            'rt_widget_qr_cam/static/src/char_field/char_field.xml',
            # 'rt_widget_qr_cam/static/src/char_field/char_field.scss',

        ],

    },

    "images": ["static/description/background.png",],
    "installable": True,
    "application": True,
    "auto_install": False,
    "price": 60,
    "currency": "EUR"
}
