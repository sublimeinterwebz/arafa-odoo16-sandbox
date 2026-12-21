# Odoo 16 runtime plus the extra Python libraries the client's custom
# modules import (Arabic PDF text, Excel import).
FROM odoo:16
USER root
RUN pip3 install --no-cache-dir arabic-reshaper python-bidi openpyxl
USER odoo
