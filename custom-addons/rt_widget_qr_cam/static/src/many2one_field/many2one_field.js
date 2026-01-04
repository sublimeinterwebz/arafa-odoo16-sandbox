/** @odoo-module */

import { registry } from '@web/core/registry';
import { Many2OneField } from '@web/views/fields/many2one/many2one_field';

import { RTWidgetQrCamBarcodeDialog } from "@rt_widget_qr_cam/components/barcode_dialog";
// import {  useService } from "@web/core/utils/hooks";

import { _t } from "web.core";
import { sprintf } from "@web/core/utils/strings";

export class RTWidgetFieldMany2oneQrCam extends Many2OneField {

    // setup() {
    //     super.setup();
    //     // this.dialogService = useService("dialog");
    // }


    async rt_widget_qr_cam_on_click_many2one_qr_scan_btn() {
        const dialogProps = {
            // defaultName,
            // nameAndSignatureProps,
           // uploadSignature: this.uploadSignature.bind(this),
           scanning_from: 'field',
           rt_widget_qr_cam_process_code: (dic_code) => this.rt_widget_qr_cam_process_code(dic_code),
        };
        this.dialog.add(RTWidgetQrCamBarcodeDialog, dialogProps);
    }


  
    /**
     * Upload the signature image if valid and close the dialog.
     *
     * @private
     */
    async rt_widget_qr_cam_process_code(dic_code) {
        const results = await this.search(dic_code.code);   
        var is_found_record_in_dropdown_list = false;
        const searchInput = this.autocompleteContainerRef.el.querySelector("input");
        for (var i = 0; i < results.length; i++) {
            if (results[i].hasOwnProperty('id')){
                is_found_record_in_dropdown_list = true;
                this.update([{ id: results[0].id, name: results[0].name }]);
                break;
             }
         }
        if (is_found_record_in_dropdown_list) {
            searchInput.classList.add("rt_widget_field_many2one_qr_cam_bg_success");
            searchInput.classList.remove("rt_widget_field_many2one_qr_cam_bg_danger");
        } else {
            this.update(false);
            searchInput.classList.remove("rt_widget_field_many2one_qr_cam_bg_success");
            searchInput.classList.add("rt_widget_field_many2one_qr_cam_bg_danger");
            alert(sprintf(_t("Record not found for this scanned barcode/QR code: %s"), dic_code.code));
        }

    }


 }
RTWidgetFieldMany2oneQrCam.template = 'rt_widget_qr_cam.RTWidgetFieldMany2oneQrCam';

registry.category('fields').add('rt_widget_field_many2one_qr_cam', RTWidgetFieldMany2oneQrCam);



