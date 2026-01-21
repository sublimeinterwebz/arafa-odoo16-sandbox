/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ImageField } from "@web/views/fields/image/image_field";

patch(ImageField.prototype, "image_compress_patch", {
    async onFileUploaded(info) {
        // --- RESTRICTION LOGIC ---
        // Check if the current model is a product (template or variant)
        const model = this.props.record && this.props.record.resModel;
        const isProduct = ['product.template', 'product.product'].includes(model);

        if (!isProduct) {
            console.log("Not a product model (" + model + "), skipping compression.");
            return this._super ? this._super(...arguments) : null;
        }
        // -------------------------

        console.log("Product detected! Checking data...");

        let base64Source = info.data;
        if (!base64Source || typeof base64Source !== 'string') {
            return this._super ? this._super(...arguments) : null;
        }

        const img = new Image();
        img.src = base64Source.startsWith('data:') ? base64Source : `data:image/jpeg;base64,${base64Source}`;

        img.onload = () => {
            const canvas = document.createElement('canvas');
            const MAX_SIZE = 1024; 
            let width = img.width;
            let height = img.height;

            if (width > height && width > MAX_SIZE) {
                height *= MAX_SIZE / width;
                width = MAX_SIZE;
            } else if (height > MAX_SIZE) {
                width *= MAX_SIZE / height;
                height = MAX_SIZE;
            }

            canvas.width = width;
            canvas.height = height;
            const ctx = canvas.getContext("2d");
            ctx.drawImage(img, 0, 0, width, height);

            const compressedBase64 = canvas.toDataURL("image/jpeg", 0.6).split(',')[1];
            this.props.update(compressedBase64);
            
            console.log("SUCCESS: Product image shrunken to ~" + Math.round(compressedBase64.length / 1024) + "KB");
        };

        img.onerror = () => {
            if (this._super) this._super(...arguments);
        };
    }
});