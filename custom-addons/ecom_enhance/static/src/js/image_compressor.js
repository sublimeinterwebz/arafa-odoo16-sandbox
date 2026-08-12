/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ImageField } from "@web/views/fields/image/image_field";

// 1. Diagnostics: Top-level log to confirm the file loaded in the browser
console.log(">>> [ECOM_ENHANCE] Image Compressor JS Loaded!");

patch(ImageField.prototype, "product_variant_image_compress_patch", {
    async onFileUploaded(info) {
        console.log(">>> [ECOM_ENHANCE] File Upload Triggered!", info);

        let base64Source = info && info.data;
        if (!base64Source || typeof base64Source !== 'string') {
            console.log(">>> [ECOM_ENHANCE] No valid base64 data found in info.");
            return this._super ? this._super(...arguments) : null;
        }

        console.log(">>> [ECOM_ENHANCE] Starting canvas compression...");

        const img = new Image();
        img.src = base64Source.startsWith('data:') ? base64Source : `data:image/jpeg;base64,${base64Source}`;

        img.onload = () => {
            const canvas = document.createElement('canvas');
            const MAX_SIZE = 1920; 
            let width = img.width;
            let height = img.height;

            if (width > height && width > MAX_SIZE) {
                height = Math.round((height * MAX_SIZE) / width);
                width = MAX_SIZE;
            } else if (height > MAX_SIZE) {
                width = Math.round((width * MAX_SIZE) / height);
                height = MAX_SIZE;
            }

            canvas.width = width;
            canvas.height = height;
            const ctx = canvas.getContext("2d");
            ctx.drawImage(img, 0, 0, width, height);

            const compressedBase64 = canvas.toDataURL("image/jpeg", 0.85).split(',')[1];

            // Save compressed image back into Odoo state
            this.props.update(compressedBase64);
            
            console.log(">>> [ECOM_ENHANCE] SUCCESS: Compressed from " + 
                Math.round(base64Source.length / 1024) + "KB to " + 
                Math.round(compressedBase64.length / 1024) + "KB");
        };

        img.onerror = (err) => {
            console.error(">>> [ECOM_ENHANCE] Failed to load image element:", err);
            if (this._super) this._super(...arguments);
        };
    }
});