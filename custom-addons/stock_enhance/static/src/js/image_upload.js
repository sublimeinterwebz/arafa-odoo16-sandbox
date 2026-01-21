/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ImageField } from "@web/views/fields/image/image_field";

patch(ImageField.prototype, "image_compress_patch", {
    async onFileUploaded(info) {
        console.log("File Upload Triggered!", info);

        // 1. Extract the Base64 data from the Odoo object
        // Based on your log, the data is in 'info.data'
        let base64Source = info.data;

        if (!base64Source || typeof base64Source !== 'string') {
            console.log("No base64 data found, using default upload.");
            return this._super ? this._super(...arguments) : null;
        }

        console.log("Found Base64 string. Starting compression...");

        // 2. Create an image object to hold the data
        const img = new Image();
        
        // Handle both raw base64 and data-urls
        img.src = base64Source.startsWith('data:') ? base64Source : `data:image/jpeg;base64,${base64Source}`;

        img.onload = () => {
            // 3. Setup Canvas for resizing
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

            // 4. Compress to JPEG (0.6 quality = very small file)
            const compressedBase64 = canvas.toDataURL("image/jpeg", 0.6).split(',')[1];

            // 5. Update the Odoo field
            this.props.update(compressedBase64);
            
            console.log("SUCCESS: Image shrunken from " + Math.round(base64Source.length / 1024) + "KB to " + Math.round(compressedBase64.length / 1024) + "KB");
        };

        img.onerror = () => {
            console.error("Failed to load image for compression. Falling back.");
            if (this._super) this._super(...arguments);
        };
    }
});