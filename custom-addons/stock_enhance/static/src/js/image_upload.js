/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ImageField } from "@web/views/fields/image/image_field";

patch(ImageField.prototype, "image_compress_patch", {
    async onFileUploaded(info) {
        console.log("File Upload Triggered!", info);

        let base64Source = info.data;

        if (!base64Source || typeof base64Source !== 'string') {
            console.log("No base64 data found, using default upload.");
            return super.onFileUploaded ? super.onFileUploaded(info) : (this._super ? this._super(...arguments) : null);
        }

        // 1. Calculate actual file size in MB from Base64 string
        // Base64 encoding inflates size by 4/3, so we multiply by 0.75 for true byte size
        const sizeInBytes = base64Source.length * 0.75;
        const sizeInMB = sizeInBytes / (1024 * 1024);

        console.log(`Uploaded image size: ~${sizeInMB.toFixed(2)} MB`);

        // 2. The 2 MB Guard
        if (sizeInMB <= 2.0) {
            console.log("Image is under 2 MB limit. Skipping compression entirely.");
            // Pass the original image directly to Odoo's standard uploader
            return super.onFileUploaded 
                ? super.onFileUploaded(info) 
                : (this._super ? this._super(...arguments) : this.props.update(base64Source));
        }

        console.log("Image exceeds 2 MB. Starting compression...");

        const img = new Image();
        img.src = base64Source.startsWith('data:') ? base64Source : `data:image/jpeg;base64,${base64Source}`;

        img.onload = () => {
            const canvas = document.createElement('canvas');
            const MAX_SIZE = 1920; // Increased from 1024 to preserve eCommerce quality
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

            // 3. Compress to JPEG at 80% quality (0.8 instead of destructive 0.6)
            const compressedBase64 = canvas.toDataURL("image/jpeg", 0.8).split(',')[1];

            this.props.update(compressedBase64);
            
            const newSizeInKB = Math.round((compressedBase64.length * 0.75) / 1024);
            console.log(`SUCCESS: Image shrunken from ${Math.round(sizeInBytes / 1024)} KB to ${newSizeInKB} KB`);
        };

        img.onerror = () => {
            console.error("Failed to load image for compression. Falling back to default.");
            return super.onFileUploaded 
                ? super.onFileUploaded(info) 
                : (this._super ? this._super(...arguments) : null);
        };
    }
});