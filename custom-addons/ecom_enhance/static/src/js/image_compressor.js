/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ImageField } from "@web/views/fields/image/image_field";

patch(ImageField.prototype, "product_variant_image_compress_patch", {
    async onFileUploaded(info) {
        const base64Source = info && info.data;
        if (!base64Source || typeof base64Source !== "string") {
            return this._super ? this._super(...arguments) : null;
        }

        // Skip already-small images (< ~200 KB) to avoid unnecessary re-encoding
        if (base64Source.length < 270000) {
            return this._super ? this._super(...arguments) : this.props.update(base64Source);
        }

        const mimeType = (info && info.type && info.type.startsWith("image/")) ? info.type : "image/jpeg";
        if (mimeType === "image/svg+xml" || mimeType === "image/gif") {
            return this._super ? this._super(...arguments) : this.props.update(base64Source);
        }

        try {
            const compressedBase64 = await new Promise((resolve, reject) => {
                const img = new Image();
                img.onload = () => {
                    try {
                        const canvas = document.createElement("canvas");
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

                        const dataUrl = canvas.toDataURL("image/jpeg", 0.85);
                        resolve(dataUrl.split(",")[1]);
                    } catch (err) {
                        reject(err);
                    }
                };
                img.onerror = reject;
                img.src = base64Source.startsWith("data:")
                    ? base64Source
                    : `data:${mimeType};base64,${base64Source}`;
            });

            if (compressedBase64) {
                return this.props.update(compressedBase64);
            }
        } catch (err) {
            console.error("[ecom_enhance] Image compression failed, falling back to original:", err);
        }

        return this._super ? this._super(...arguments) : this.props.update(base64Source);
    },
});