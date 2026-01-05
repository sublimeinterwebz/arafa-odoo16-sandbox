/** @odoo-module **/

import { Dialog } from "@web/core/dialog/dialog";
import { browser } from "@web/core/browser/browser";

import { Component, xml, onMounted,onWillUnmount, onWillStart, useRef, useState } from "@odoo/owl";
import { _t } from "web.core";
import { sprintf } from "@web/core/utils/strings";

import { loadJS, templates } from "@web/core/assets";



/**
 * Builder for BarcodeDetector-like polyfill class using ZXing library.
 *
 * @param {ZXing} ZXing Zxing library
 * @returns {class} ZxingBarcodeDetector class
 */
function buildZXingBarcodeDetector(ZXing) {
    const ZXingFormats = new Map([
        ["aztec", ZXing.BarcodeFormat.AZTEC],
        ["code_39", ZXing.BarcodeFormat.CODE_39],
        ["code_128", ZXing.BarcodeFormat.CODE_128],
        ["data_matrix", ZXing.BarcodeFormat.DATA_MATRIX],
        ["ean_8", ZXing.BarcodeFormat.EAN_8],
        ["ean_13", ZXing.BarcodeFormat.EAN_13],
        ["itf", ZXing.BarcodeFormat.ITF],
        ["pdf417", ZXing.BarcodeFormat.PDF_417],
        ["qr_code", ZXing.BarcodeFormat.QR_CODE],
        ["upc_a", ZXing.BarcodeFormat.UPC_A],
        ["upc_e", ZXing.BarcodeFormat.UPC_E],
    ]);

    const allSupportedFormats = Array.from(ZXingFormats.keys());

    /**
     * ZXingBarcodeDetector class
     *
     * BarcodeDetector-like polyfill class using ZXing library.
     * API follows the Shape Detection Web API (specifically Barcode Detection).
     */
    class ZXingBarcodeDetector {
        /**
         * @param {object} opts
         * @param {Array} opts.formats list of codes' formats to detect
         */
        constructor(opts = {}) {
            const formats = opts.formats || allSupportedFormats;
            const hints = new Map([
                [
                    ZXing.DecodeHintType.POSSIBLE_FORMATS,
                    formats.map((format) => ZXingFormats.get(format)),
                ],
                // Enable Scanning at 90 degrees rotation
                // https://github.com/zxing-js/library/issues/291
                [ZXing.DecodeHintType.TRY_HARDER, true],
            ]);
            this.reader = new ZXing.MultiFormatReader();
            this.reader.setHints(hints);
        }

        /**
         * Detect codes in image.
         *
         * @param {HTMLVideoElement} video source video element
         * @returns {Promise<Array>} array of detected codes
         */
        async detect(video) {
            if (!(video instanceof HTMLVideoElement)) {
                throw new DOMException(
                    "imageDataFrom() requires an HTMLVideoElement",
                    "InvalidArgumentError"
                );
            }
            if (!isVideoElementReady(video)) {
                throw new DOMException("HTMLVideoElement is not ready", "InvalidStateError");
            }
            const canvas = document.createElement("canvas");
            const ctx = canvas.getContext("2d");

            canvas.width = video.videoWidth;
            canvas.height = video.videoHeight;

            ctx.drawImage(video, 0, 0, video.videoWidth, video.videoHeight);

            const luminanceSource = new ZXing.HTMLCanvasElementLuminanceSource(canvas);
            const binaryBitmap = new ZXing.BinaryBitmap(new ZXing.HybridBinarizer(luminanceSource));
            try {
                const result = this.reader.decode(binaryBitmap);
                const format = Array.from(ZXingFormats).find(
                    ([k, val]) => val === result.getBarcodeFormat()
                );
                const rawValue = result.getText();
                return [
                    {
                        format,
                        rawValue,
                    },
                ];
            } catch (err) {
                if (err.name === "NotFoundException") {
                    return [];
                }
                throw err;
            }
        }



        /**
         * Detect codes in image.
         *
         * @param {HTMLVideoElement} video source video element
         * @returns {Promise<Array>} array of detected codes
         */
        async rt_widget_qr_cam_detect(canvas) {
            // if (!(video instanceof HTMLVideoElement)) {
            //     throw new DOMException(
            //         "imageDataFrom() requires an HTMLVideoElement",
            //         "InvalidArgumentError"
            //     );
            // }
            // if (!isVideoElementReady(video)) {
            //     throw new DOMException("HTMLVideoElement is not ready", "InvalidStateError");
            // }
            // const canvas = document.createElement("canvas");
            // const ctx = canvas.getContext("2d");

            // canvas.width = video.videoWidth;
            // canvas.height = video.videoHeight;

            // ctx.drawImage(video, 0, 0, video.videoWidth, video.videoHeight);

            const luminanceSource = new ZXing.HTMLCanvasElementLuminanceSource(canvas);
            const binaryBitmap = new ZXing.BinaryBitmap(new ZXing.HybridBinarizer(luminanceSource));
            try {
                const result = this.reader.decode(binaryBitmap);
                const format = Array.from(ZXingFormats).find(
                    ([k, val]) => val === result.getBarcodeFormat()
                );
                const rawValue = result.getText();
                return [
                    {
                        format,
                        rawValue,
                    },
                ];
            } catch (err) {
                if (err.name === "NotFoundException") {
                    return [];
                }
                throw err;
            }
        }


    }

    /**
     * Supported codes formats
     *
     * @static
     * @returns {Array}
     */
    ZXingBarcodeDetector.getSupportedFormats = async () => allSupportedFormats;

    return ZXingBarcodeDetector;

}


export class RTWidgetQrCamBarcodeDialog extends Component {
    //--------------------------------------------------------------------------
    // OWL Life cycle
    //--------------------------------------------------------------------------

    setup() {
        // take reference here to get DOM element by the reference.
        this.ref_video = useRef("ref_video");
        this.ref_canvas = useRef("ref_canvas");
        this.ref_cam_select = useRef("ref_cam_select");
        this.ref_scanning_wrapper = useRef("ref_scanning_wrapper");
        this.ref_setting_type_code = useRef("ref_setting_type_code");
        this.ref_setting_div = useRef("ref_setting_div");
        this.ref_result_last_scanned_code = useRef("ref_result_last_scanned_code");
        // this.ref_scan_again_button = useRef("ref_scan_again_button");
        this.ref_setting_dont_play_audio_checkbox = useRef("ref_setting_dont_play_audio_checkbox");
        this.is_code_already_detected_once = false;

        // DEFAULT SETTING STORED IN STATE AND WILL APPLY NEW/USER SPECIFIC
        // SETTINGS IN onWillStart METHOD.
        this.state = useState({
            type_code: "both",
            dont_close_dialog: "false",
            dont_play_audio: "false",
            searchview_dont_select_autocomplete_result: "false",
            searchview_auto_selection_delay: 300,
            selected_device_id: false,
        });

        onWillStart(async () => {


            let DetectorClass;
            // Use Barcode Detection API if available.
            // As support is still bleeding edge (mainly Chrome on Android),
            // also provides a fallback using ZXing library.

            await loadJS("/web/static/lib/zxing-library/zxing-library.js");
            DetectorClass = buildZXingBarcodeDetector(window.ZXing);

            const formats = await DetectorClass.getSupportedFormats();
            this.detector = new DetectorClass({ formats });

            /* 
                   ----------------------------------------------------------------------
                    Take all settings from the localStorage and store it into 
                    state in order to use it in entire system condition for better 
                    errorprone code.
                    we just use localStorage to stored setting and inside logic we only use
                    state variable to perform setting based operation.
                   ----------------------------------------------------------------------
                    */
            this.state.type_code = localStorage.getItem("rt_widget_field_char_qr_cam_setting_type_code") || "zxing_decoder";
            this.state.dont_close_dialog = localStorage.getItem("rt_widget_field_char_qr_cam_setting_dont_close_dialog") || "false";
            this.state.dont_play_audio = localStorage.getItem("rt_widget_field_char_qr_cam_setting_dont_play_audio") || "false";
            this.state.searchview_dont_select_autocomplete_result = localStorage.getItem("rt_widget_field_char_qr_cam_setting_dont_select_autocomplete_result") || "false";
            this.state.searchview_auto_selection_delay = localStorage.getItem("rt_widget_field_char_qr_cam_setting_searchview_auto_selection_delay") || 300;
            this.state.selected_device_id = localStorage.getItem("rt_widget_field_char_qr_cam_selected_device_id") || false;

            // This is flag is used to identify whether scan success or not
            this.is_searchbar_things_already_done_once = false;
            this.is_code_already_detected_once = false;

            // To play beep sound when barcode etected
            this.audio_barcode_scanner_beep_sound = new Audio("/rt_widget_qr_cam/static/src/audio/beep.mp3");
            // Get camera options front and back camera.
            this.camera_options_rt_widget_qr_cam = await this._get_camera_selection_rt_widget_qr_cam();
            // default constraints to used in navigator
            this.constraints_rt_widget_qr_cam = { audio: false, video: { facingMode: "environment" } };
            // Selected deviceId applied from constraints
            if (this.state.selected_device_id) {
                this.constraints_rt_widget_qr_cam = {
                    audio: false,
                    video: { facingMode: "environment", deviceId: this.state.selected_device_id },
                };
            }
        });

        onMounted(async () => {
            // Hide scan again button when popup opened first time.
            // this._display_scan_again_button(false);
            // To Vertically centered dialog add class modal-dialog-centered
            this.ref_scanning_wrapper.el.closest(".modal-dialog").classList.add("modal-dialog-centered");

            // z-index increase to show scanning popup above filter popup in mobile view.
            // for this click on filter icon inside searchbox and you will get filter popup and then 
            // click on barcode button inside search box.
            this.ref_scanning_wrapper.el.closest(".modal").style.zIndex  = "11055";
            // To addd all video input device/camera in camera select option
            // TODO: uncomment below when testinn done
            $(this.ref_cam_select.el).html(this.camera_options_rt_widget_qr_cam);

            // start video stream
            this.stream = await this._start_stream_rt_widget_qr_cam();
            if (this.stream) {
                // if video is loaded then start decoding barcode
                this._requestFrame();
            }

        });

        onWillUnmount(() => {
            const tracks = this.ref_video.el.srcObject ? this.ref_video.el.srcObject.getTracks() : [];
            for (const track of tracks) {
                track.stop(); //  note that this will also automatically turn the flashlight off
            }
            this.ref_video.el.srcObject = null;
            if (this.handle){
                browser.cancelAnimationFrame(this.handle);
            }
            this.stream = null;
        });
    }

    //--------------------------------------------------------------------------
    // OWL Life cycle
    //--------------------------------------------------------------------------

    //--------------------------------------------------------------------------
    // Private
    //--------------------------------------------------------------------------

    /**
     * Run Scan Decode the barcode or QR code from video
     * @private
     */
    async _run_scan_rt_widget_qr_cam() {
        var detected_barcode_or_qr_code = false;
        var setting_type_code = this.state.type_code;

        if (this.ref_video.el.readyState === this.ref_video.el.HAVE_ENOUGH_DATA) {
            this.ref_canvas.el.height = this.ref_video.el.videoHeight;
            this.ref_canvas.el.width = this.ref_video.el.videoWidth;
            this.ref_canvas.el.getContext("2d").drawImage(this.ref_video.el, 0, 0, this.ref_canvas.el.width, this.ref_canvas.el.height);
            var imageData = this.ref_canvas.el.getContext("2d").getImageData(0, 0, this.ref_canvas.el.width, this.ref_canvas.el.height);
        
            // ----------------------------------------------------------------
            // Zxing Detector 
            // ----------------------------------------------------------------
            if (["zxing_decoder"].indexOf(setting_type_code) != -1) {            
                try {
                    const codes = await this.detector.rt_widget_qr_cam_detect(this.ref_canvas.el);
                    // if (codes.length === 0) {
                    //     return;
                    // }
                    // this.onResult(codes[0].rawValue);
                    if (codes.length != 0) {
                        detected_barcode_or_qr_code = codes[0].rawValue;
                    }                
                
                } catch (err) {
                    // this.onError(err);
                    console.error(err);
                }
            }
            // ----------------------------------------------------------------
            // Zxing Detector 
            // ----------------------------------------------------------------

        
            // ----------------------------------------------------------------
            // jsQR
            // ----------------------------------------------------------------
            if (["qrcode", "both"].indexOf(setting_type_code) != -1) {
                try {
                    var code = await jsQR(imageData.data, imageData.width, imageData.height, {
                        inversionAttempts: "dontInvert",
                    });

                    if (code) {
                        //    std odoo code in order to show autocomplete dropdown
                        detected_barcode_or_qr_code = code.data;
                    }
                } catch (e) {
                    console.error(e);
                }
            }

            // ----------------------------------------------------------------
            // jsQR
            // ----------------------------------------------------------------

            // ----------------------------------------------------------------
            // Quagga
            // ----------------------------------------------------------------
            if (["barcode", "both"].indexOf(setting_type_code) != -1) {
                try {
                    // Create the QuaggaJS config object for the live stream
                    var fullQuality = this.ref_canvas.el.toDataURL("image/jpeg", 1.0);
                    var liveStreamConfig = {
                        src: fullQuality,
                        inputStream: {
                            type: "ImageStream",
                            size: 800,
                        },
                        locator: {
                            patchSize: "medium",
                            halfSample: true,
                        },
                        numOfWorkers: navigator.hardwareConcurrency ? navigator.hardwareConcurrency : 1,
                        decoder: {
                            readers: [
                                "code_128_reader",
                                "code_93_reader",
                                "code_39_vin_reader",
                                "code_39_reader",
                                "ean_reader",
                                "ean_8_reader",
                                "codabar_reader",
                                "i2of5_reader",
                                "2of5_reader",
                                // 'upc_reader',
                                // 'upc_e_reader',
                            ],
                            multiple: false,
                        },
                        locate: false,
                        frequency: 20,
                    };

                    await Quagga.decodeSingle(liveStreamConfig, function (result) {
                        if (result.codeResult) {
                            var countDecodedCodes = 0,
                                err = 0;
                            $.each(result.codeResult.decodedCodes, function (id, error) {
                                if (error.error != undefined) {
                                    countDecodedCodes++;
                                    err += parseFloat(error.error);
                                }
                            });
                            if (err / countDecodedCodes < 0.1) {
                                if (result.codeResult.format == "upc_e" || result.codeResult.format == "upc_a") {
                                    if (result.codeResult.code) {
                                        //$('#scanner_input').val(result.codeResult.code);
                                    } else {
                                        //alert("Unable to detect correct code. Please try again.");
                                    }
                                } else {
                                    var msg = "Incorrect barcode detected! Barcode format is: " + result.codeResult.format + " and Barcode number is: " + result.codeResult.code;
                                    detected_barcode_or_qr_code = result.codeResult.code;
                                    //code_detected_once = true
                                    //return false; // breaks
                                    //alert(code);
                                }
                            }
                        }
                    });
                } catch (e) {
                    console.error(e);
                }
            }
            // ----------------------------------------------------------------
            // Quagga
            // ----------------------------------------------------------------
            if (!this.is_searchbar_things_already_done_once) {
                if (detected_barcode_or_qr_code) {
                    this.is_searchbar_things_already_done_once = true;
                    this._render_last_scanned_code(detected_barcode_or_qr_code);
                    this._play_barcode_scanner_beep_sound(detected_barcode_or_qr_code);
                    // this._stop_tracks_on_video(detected_barcode_or_qr_code);
                    await this._handle_detected_code_rt_widget_qr_cam(detected_barcode_or_qr_code);
                }
            }
        }
    }

    /**
     * @private
     */
    _requestFrame() {
        const animate = async () => {
            // Start code decoding
            await this._run_scan_rt_widget_qr_cam();
            if (!this.is_searchbar_things_already_done_once) {
                // Call animate function at each frame
                // again and again until we didn't found any code
                // from the video
                this.handle = browser.requestAnimationFrame(animate);
            }
        };
        browser.cancelAnimationFrame(this.handle);
        // Call animate function first time
        // When called _requestFrame() function
        animate();
    }

    /**
     * Iterates tracks of the provided MediaStream, calling the `stop`
     * method on each of them.
     *
     */
    // _display_scan_again_button(display = true) {
    //     if (display) {
    //         // Show scan again button
    //         this.ref_scan_again_button.el.style.display = "block";
    //     } else {
    //         // Hide scan again button
    //         this.ref_scan_again_button.el.style.display = "none";
    //     }
    // }

    /**
     * Iterates tracks of the provided MediaStream, calling the `stop`
     * method on each of them.
     *
     */
    _stop_tracks_on_video() {
        // FIXME: THINK  ABOUT THIS METHOD FOR FIELD WIDGET AND SEARCH BAR
        const tracks = this.ref_video.el.srcObject ? this.ref_video.el.srcObject.getTracks() : [];
        for (const track of tracks) {
            track.stop(); //  note that this will also automatically turn the flashlight off
        }
        this.ref_video.el.srcObject = null;
        // this._display_scan_again_button(true);
    }

    /**
     * Play Barcode Scanner Beep Sound
     *
     * @private
     */
    _play_barcode_scanner_beep_sound(code) {
        if (this.state.dont_play_audio == "false") {
            // Added .catch() to suppress browser permission errors
            this.audio_barcode_scanner_beep_sound.play().catch(function(error) {
                console.warn("Barcode beep suppressed due to browser permissions.");
            });
        }
    }

    /**
     * Render/display last scanned code in popup.
     *
     * @private
     */
    _render_last_scanned_code(code) {
        var color_random_hex_code = "#" + ("000000" + Math.floor(Math.random() * 16777215).toString(16)).slice(-6);
        this.ref_result_last_scanned_code.el.style.backgroundColor = color_random_hex_code;
        this.ref_result_last_scanned_code.el.innerHTML = sprintf(_t("Last scanned: %s"), code);
    }

    /**
     * pass the detected code in search view componant or many2one or char
     *
     * @private
     */
    async _handle_detected_code_rt_widget_qr_cam(code) {
        await this.props.rt_widget_qr_cam_process_code({
            code: code,
            dont_select_autocomplete_result: this.state.searchview_dont_select_autocomplete_result,
        });
        // FIXME: should work based on settgins if field widget or search view
        if (this.props.scanning_from == 'search_bar'){
            this.props.close();
        }else if (this.props.scanning_from == 'field' && this.state.dont_close_dialog == 'false'){
            this.props.close();
        } else {
            // await this.testing();
            this.is_searchbar_things_already_done_once = false;
            if (this.stream) {
                this._requestFrame();
            }else{
                this.stream = await this._start_stream_rt_widget_qr_cam();
                if (this.stream) {
                    this._requestFrame();
                }            
            }
        }
    }


    

    /**
     * Get Camera Selection.
     * @private
     */
    async _get_camera_selection_rt_widget_qr_cam() {
        var self = this;
        const devices = await navigator.mediaDevices.enumerateDevices();
        const videoDevices = devices.filter((device) => device.kind === "videoinput");
        const options = videoDevices.map((videoDevice) => {
            var selected = "";
            var deviceId = videoDevice.deviceId || "";
            var label = videoDevice.label || "";
            if (self.state.selected_device_id == videoDevice.deviceId) {
                selected = 'selected=""';
            }
            return "<option " + selected + ' value="' + deviceId + '">' + label + "</option>";
        });
        return options.join("");
    }

    /**
     * Start Stream
     * Play Video Through navigator
     * @return video stream
     * @private
     */
    async _start_stream_rt_widget_qr_cam() {
        var self = this;
        let stream = null;
        try {
            stream = await navigator.mediaDevices.getUserMedia(self.constraints_rt_widget_qr_cam);
            self.ref_video.el.srcObject = stream;
            self.ref_video.el.setAttribute("playsinline", true); // required to tell iOS safari we don't want fullscreen
            self.ref_video.el.play();
            /* use the stream */
        } catch (err) {
            /* handle the error */
            console.log(err.name + ": " + err.message);
            var alert_div = '<div class="alert alert-danger" role="alert">' + err.name + ": " + err.message + "</div>";
            self.ref_scanning_wrapper.el.innerHTML = alert_div;
        }
        return stream;
    }

    //--------------------------------------------------------------------------
    // Private
    //--------------------------------------------------------------------------

    /**
     * ----------------------------------------------------------------------------
     * UI event Handler
     * ----------------------------------------------------------------------------
     */

    // async on_click_scan_again_button() {
    //     this.is_searchbar_things_already_done_once = false;
    //     var stream = await this._start_stream_rt_widget_qr_cam();
    //     if (stream) {
    //         this._requestFrame();
    //     }
    //     this._display_scan_again_button(false);
    // }

    on_change_cam_select(newValue) {
        this.constraints = {
            audio: false,
            video: { facingMode: "environment", deviceId: newValue },
        };
        localStorage.setItem("rt_widget_field_char_qr_cam_selected_device_id", newValue);
        this.state.selected_device_id = newValue;
        const tracks = this.ref_video.el.srcObject ? this.ref_video.el.srcObject.getTracks() : [];
        for (const track of tracks) {
            track.stop(); //  note that this will also automatically turn the flashlight off
        }
        location.reload();
    }

    on_change_type_code_select(newValue) {
        localStorage.setItem("rt_widget_field_char_qr_cam_setting_type_code", newValue);
        this.state.type_code = newValue;
    }

    _toggle_setting_dont_close_dialog_checkbox({ currentTarget }) {
        localStorage.setItem("rt_widget_field_char_qr_cam_setting_dont_close_dialog", currentTarget.checked);
        this.state.dont_close_dialog = currentTarget.checked.toString();
    }

    _toggle_setting_dont_play_audio_checkbox({ currentTarget }) {
        localStorage.setItem("rt_widget_field_char_qr_cam_setting_dont_play_audio", currentTarget.checked);
        this.state.dont_play_audio = currentTarget.checked.toString();
    }

    _toggle_setting_dont_select_autocomplete_result_checkbox({ currentTarget }) {
        localStorage.setItem("rt_widget_field_char_qr_cam_setting_dont_select_autocomplete_result", currentTarget.checked);
        this.state.searchview_dont_select_autocomplete_result = currentTarget.checked.toString();
    }
    _on_change_searchview_auto_selection_delay(ev) {
        var n = isNaN(ev.target.value) ? 300 : parseInt(ev.target.value);
        if (n < 300) {
            alert("Delay must be greater than 300");
            ev.target.value = 300;
        } else {
            localStorage.setItem("rt_widget_field_char_qr_cam_setting_searchview_auto_selection_delay", n);
            this.state.searchview_auto_selection_delay = n;
        }
    }

    on_click_close_dialog_and_stop_scanning_button() {
        try {
            const tracks = this.ref_video.el.srcObject ? this.ref_video.el.srcObject.getTracks() : [];
            for (const track of tracks) {
                track.stop(); //  note that this will also automatically turn the flashlight off
            }
            this.ref_video.el.srcObject = null;
            //setTimeout(function(){ }, 1000);
            // dialog.close();
            this.props.close();
        } catch (error) {
            console.error(error);
        }
    }
    
    
    /**
     * ----------------------------------------------------------------------------
     * UI event Handler
     * ----------------------------------------------------------------------------
     */
}

RTWidgetQrCamBarcodeDialog.template = "rt_widget_qr_cam.RTWidgetQrCamBarcodeDialog";
RTWidgetQrCamBarcodeDialog.components = { Dialog };