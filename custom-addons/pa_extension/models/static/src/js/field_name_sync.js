odoo.define('pa_extension.field_name_sync', function (require) {
    "use strict";

    const FormView = require('web.FormView');
    const fieldRegistry = require('web.field_registry');

    const FieldNameSync = FormView.include({
        // Overriding the start function
        start: function () {
            this._super.apply(this, arguments);

            // Find the size_name field
            const sizeNameField = this.$('.o_field_widget[name="size_name"]');
            const nameField = this.$('.o_field_widget[name="name"]');

            // Update the name field when size_name changes
            sizeNameField.on('change', () => {
                const newValue = sizeNameField.val();
                nameField.val(newValue);  // Set name field to the value of size_name
            });
        }
    });

    fieldRegistry.add('name', FieldNameSync);
});
