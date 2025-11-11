/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";

patch(FormController.prototype, "partner_form_debug", {
    async createRecord(params = {}) {
        console.log("🟢 DEBUG: createRecord called with params:", params);
        console.log("🟢 DEBUG: model:", this.model.root.resModel);
        console.log("🟢 DEBUG: context:", this.model.root.context);
        return await this._super(params);
    },
});
