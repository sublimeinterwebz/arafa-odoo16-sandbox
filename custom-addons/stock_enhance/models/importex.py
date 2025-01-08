import base64
import xlrd
from xlwt import Workbook
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from io import BytesIO
import xlwt  # Ensure xlwt is imported

class ImportLotsQuantitiesWizard(models.TransientModel):
    _name = 'import.lots.quantities.wizard'
    _description = 'Import Lots and Quantities Wizard'

    file = fields.Binary(string='File', required=True)
    filename = fields.Char(string='Filename')

    def import_lots_and_quantities(self):
        """Process the uploaded file and create stock move lines."""
        if not self.file:
            raise UserError(_('Please upload a file.'))

        try:
            # Decode the uploaded file
            data = base64.b64decode(self.file)
            book = xlrd.open_workbook(file_contents=data)
            sheet = book.sheet_by_index(0)

            # Retrieve the stock.move record using active_id
            move_id = self.env.context.get('active_id')
            stock_move = self.env['stock.move'].browse(move_id)

            for row_idx in range(1, sheet.nrows):  # Skip the header row
                raw_lot_name = sheet.cell(row_idx, 0).value  # Get the raw lot name from the sheet
                qty_done = sheet.cell(row_idx, 1).value

                # Check if the lot name is a number and convert it to int if it is
                if isinstance(raw_lot_name, (int, float)):
                    lot_name = str(int(raw_lot_name))  # Convert to integer and then to string to remove .0
                else:
                    lot_name = str(raw_lot_name).strip()  # Ensure `lot_name` is treated as text

                if not lot_name or not isinstance(qty_done, (int, float)):
                    raise UserError(_('Invalid data in row %s. Lot Name and Quantity Done are required.') % (row_idx + 1))

                # Create a stock.move.line using values from the stock.move record
                self.env['stock.move.line'].create({
                    'move_id': stock_move.id,
                    'lot_name': lot_name,
                    'qty_done': qty_done,
                    'picking_id': stock_move.picking_id.id,  # Set the picking_id from the related stock.move
                    'product_uom_category_id': stock_move.product_uom_category_id.id,  # Set product_uom_category_id
                    'product_id': stock_move.product_id.id,  # Set product_id
                    'picking_code': stock_move.picking_type_id.code,  # Set picking_code from picking_type
                })

        except Exception as e:
            raise UserError(_('Error processing the file: %s') % e)



    @api.model
    def download_template(self):
        """Generate and download an Excel template for import."""
        try:
            # Create an Excel workbook and add a sheet
            workbook = xlwt.Workbook()
            sheet = workbook.add_sheet('Template')

            # Add headers
            sheet.write(0, 0, 'Lot Name')  # Column A
            sheet.write(0, 1, 'Quantity Done')  # Column B

            # Save the workbook to a BytesIO object
            output = BytesIO()
            workbook.save(output)
            output.seek(0)  # Move the cursor to the beginning of the BytesIO buffer

            # Encode the output to base64
            file_data = base64.b64encode(output.read())
            file_name = 'Import_Lots_Quantities_Template.xls'

            # Return the file for download
            return {
                'type': 'ir.actions.act_url',
                'url': f'/web/content/{self._name}/download_template/filename/{file_name}',
                'target': 'new',
            }

        except Exception as e:
            raise UserError(_('Error generating template: %s') % e)

    @api.model
    def get_template_file(self):
        """To handle file download properly."""
        file_data = self.download_template()
        return file_data