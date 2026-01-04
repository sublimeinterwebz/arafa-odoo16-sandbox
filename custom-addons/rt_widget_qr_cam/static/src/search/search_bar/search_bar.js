/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { SearchBar } from '@web/search/search_bar/search_bar';
// import { RTWidgetQrCamBarcodeDialog } from "@web/core/signature/signature_dialog";

import { RTWidgetQrCamBarcodeDialog } from "@rt_widget_qr_cam/components/barcode_dialog";
import {  useService } from "@web/core/utils/hooks";

import { _t } from "web.core";
import { sprintf } from "@web/core/utils/strings";


patch(SearchBar.prototype, "rt_widget_qr_cam.SearchBar", {


    setup() {
        this._super();
        this.dialogService = useService("dialog");
    },


    _rt_widget_qr_cam_on_click_search_bar_qr_scan_btn(ev) {
        // ev.preventDefault();
        //ev.stopPropagation();
        var self = this;
        // self.is_searchbar_things_already_done_once = false;
        const dialogProps = {
            // defaultName,
            // nameAndSignatureProps,
           // uploadSignature: this.uploadSignature.bind(this),
           scanning_from: 'search_bar',
           rt_widget_qr_cam_process_code: (dic_code) => this.rt_widget_qr_cam_process_code(dic_code),
        };
        this.dialogService.add(RTWidgetQrCamBarcodeDialog, dialogProps);
    },

    
    /**
     * Upload the signature image if valid and close the dialog.
     *
     * @private
     */
    rt_widget_qr_cam_process_code(dic_code) {
        var self = this;
        // @See ref in onSearchInput(ev) { in 
        // \web\static\src\search\search_bar\search_bar.js
        const query = dic_code.code;
        if (query.trim()) {
            this.computeState({ query, expanded: [], focusedIndex: 0, subItems: [] });
        } else if (this.items.length) {
            this.resetState();
        }
        if (dic_code.dont_select_autocomplete_result == "false") {
            setTimeout(function () {
                // self.focusFacet(0);
                var autocomplete = self.root.el.querySelector(".o_searchview_autocomplete li a");
                if (autocomplete) {
                    autocomplete.click();
                }
            }, 300);
        }

        // return this.props.update(signatureImage[1] || false);
    },

});

