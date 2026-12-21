/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { sprintf } from "@web/core/utils/strings";

const STORAGE_KEY = "acc_enhance_qz_vector_unified_v1";
const DEFAULT_CONFIG = {
    // Zebra TLP 2844 Barcode Printer (per PC, QZ Tray EPL2)
    zebraPrinter: "ZebraTLP2844",
    sizeId: null,
    widthMm: 100,
    heightMm: 50,
    gapMm: 3,
    dpi: 203,
    shortLabel: "10×5",
    speed: 2,
    darkness: 13,
    barcodeDefaultCopies: 1,
    askBarcodeCopies: true,
    // POS-80C Thermal Receipt Printer (per PC, QZ Tray ESC/POS)
    receiptPrinter: "POS-80C",
    receiptWidth: "72",       // "72" (80mm POS-80C), "48" (58mm), or "custom"
    receiptCustomMm: 72,
    receiptAutoCut: true,
    receiptDefaultCopies: 1,
    askReceiptCopies: false,
    // Conventional Printing Without QZ Tray (Crisp 203-DPI Vector PDFs)
    vectorBarcodePdfEnabled: true,
    vectorReceiptPdfEnabled: true,
    pdfOpenMode: "tab",       // "tab" | "print" | "download"
};

const VECTOR_BARCODE_PDF_REPORTS = new Set([
    "acc_enhance.picking_barcode_template",
    "acc_enhance.barcode_template",
    "acc_enhance.report_productlabel_custom",
    "acc_enhance.report_productlabel_custom2",
    "acc_enhance.report_pt_barcode_noprice",
    "acc_enhance.report_pplabel_custom",
    "acc_enhance.report_pplabel_custom2",
    "acc_enhance.report_pp_barcode_noprice",
    "acc_enhance.barcode_lot_template",
    "acc_enhance.report_productlabel_mall",
]);

const VECTOR_RECEIPT_PDF_REPORTS = new Set([
    "acc_enhance.report_receipt_fresh_ar",
    "acc_enhance.report_receipt_wholesale_fresh_ar",
    "acc_enhance.report_receipt_wholesale_fresh_ar_pt",
    "acc_enhance.report_receipt_fresh_ar_cn",
    "acc_enhance.report_receipt_fresh_en",
    "acc_enhance.report_receipt_fresh_sale_ar",
]);

let activeRpc = null;
let qzSecurityConfigured = false;

function getPrinterConfig() {
    try {
        const raw =
            window.localStorage.getItem(STORAGE_KEY) ||
            window.localStorage.getItem("acc_enhance_qz_complete_v1") ||
            window.localStorage.getItem("acc_enhance_vector_pdf_config_v3") ||
            window.localStorage.getItem("acc_enhance_zebra_config_v1");
        if (raw) {
            const parsed = JSON.parse(raw);
            const merged = Object.assign({}, DEFAULT_CONFIG, parsed);
            if (!parsed.zebraPrinter && parsed.printerName) {
                merged.zebraPrinter = parsed.printerName;
            }
            if (parsed.openMode && !parsed.pdfOpenMode) {
                merged.pdfOpenMode = parsed.openMode;
            }
            if (parsed.enabled !== undefined && parsed.vectorBarcodePdfEnabled === undefined) {
                merged.vectorBarcodePdfEnabled = Boolean(parsed.enabled);
            }
            if (parsed.receiptEnabled !== undefined && parsed.vectorReceiptPdfEnabled === undefined) {
                merged.vectorReceiptPdfEnabled = Boolean(parsed.receiptEnabled);
            }
            return merged;
        }
    } catch (_e) {
        // Ignore storage errors
    }
    return Object.assign({}, DEFAULT_CONFIG);
}

function savePrinterConfig(cfg) {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(cfg));
}

function getEffectiveReceiptWidth(cfg) {
    if (cfg.receiptWidth === "custom") {
        const val = Number(cfg.receiptCustomMm);
        return Number.isFinite(val) && val >= 40 && val <= 110 ? val : 72;
    }
    const val = Number(cfg.receiptWidth);
    return Number.isFinite(val) && val >= 40 && val <= 110 ? val : 72;
}

function isRtlDocument() {
    const dirAttr = (document.documentElement.getAttribute("dir") || "").toLowerCase();
    if (dirAttr === "rtl") {
        return true;
    }
    if (document.body && document.body.classList.contains("o_rtl")) {
        return true;
    }
    try {
        return window.getComputedStyle(document.body).direction === "rtl";
    } catch (_e) {
        return false;
    }
}

// ---------------------------------------------------------------------------
// QZ Tray Loader, Security & Raw Printing Helpers
// ---------------------------------------------------------------------------
function loadScriptOnce(url) {
    return new Promise((resolve, reject) => {
        const existing = document.querySelector(`script[src="${url}"]`);
        if (existing) {
            if (window.qz) {
                resolve();
            } else {
                existing.addEventListener("load", resolve);
                existing.addEventListener("error", reject);
            }
            return;
        }
        const script = document.createElement("script");
        script.src = url;
        script.async = true;
        script.onload = resolve;
        script.onerror = reject;
        document.head.appendChild(script);
    });
}

async function ensureQzLoaded() {
    if (window.qz) {
        return window.qz;
    }
    const urls = [
        "https://cdn.jsdelivr.net/npm/qz-tray@2.2.4/qz-tray.min.js",
        "https://unpkg.com/qz-tray@2.2.4/qz-tray.min.js",
    ];
    for (const url of urls) {
        try {
            await loadScriptOnce(url);
            if (window.qz) {
                return window.qz;
            }
        } catch (_err) {
            // Try fallback CDN
        }
    }
    throw new Error(_t("Could not load qz-tray.min.js. Check internet connection."));
}

function configureQzSecurity(qz) {
    if (qzSecurityConfigured) {
        return;
    }
    qz.security.setCertificatePromise((resolve, reject) => {
        fetch("/acc_enhance/qz/certificate", {
            cache: "no-store",
            credentials: "same-origin",
            headers: { "Content-Type": "text/plain" },
        })
            .then((res) => (res.ok ? res.text() : Promise.reject(new Error(`Certificate HTTP ${res.status}`))))
            .then(resolve)
            .catch(reject);
    });

    if (typeof qz.security.setSignatureAlgorithm === "function") {
        qz.security.setSignatureAlgorithm("SHA512");
    }

    qz.security.setSignaturePromise((toSign) => {
        return (resolve, reject) => {
            if (!activeRpc) {
                reject(new Error("Odoo RPC service unavailable for QZ signing."));
                return;
            }
            activeRpc("/acc_enhance/qz/sign", { to_sign: toSign })
                .then((res) => {
                    if (res && res.signature) {
                        resolve(res.signature);
                    } else {
                        reject(new Error("Empty signature returned by Odoo."));
                    }
                })
                .catch(reject);
        };
    });

    qzSecurityConfigured = true;
}

async function connectQz(rpcFn) {
    if (rpcFn) {
        activeRpc = rpcFn;
    }
    const qz = await ensureQzLoaded();
    configureQzSecurity(qz);
    if (!qz.websocket.isActive()) {
        await qz.websocket.connect({ retries: 2, delay: 1 });
    }
    return qz;
}

function downloadRawFallback(base64Data, filename) {
    const binary = window.atob(base64Data);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) {
        bytes[i] = binary.charCodeAt(i);
    }
    const blob = new Blob([bytes], { type: "application/octet-stream" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
}

async function sendRawBase64ToPrinter(base64Data, printerName, rpcFn) {
    const qz = await connectQz(rpcFn);
    const printer = await qz.printers.find(printerName);
    const printConfig = qz.configs.create(printer);
    const data = [
        {
            type: "raw",
            format: "command",
            flavor: "base64",
            data: base64Data,
        },
    ];
    await qz.print(printConfig, data);
    return printer;
}

// ---------------------------------------------------------------------------
// Crisp 203-DPI Vector PDF Helpers (Conventional Printing Without QZ Tray)
// ---------------------------------------------------------------------------
function buildVectorBarcodePdfUrl(reportName, docIds, cfg, disposition) {
    const params = new URLSearchParams({
        report_name: reportName,
        ids: (docIds || []).join(","),
        width_mm: String(cfg.widthMm || 100),
        height_mm: String(cfg.heightMm || 50),
        dpi: String(cfg.dpi || 203),
        disposition: disposition || "inline",
        _ts: String(Date.now()),
    });
    if (cfg.sizeId) {
        params.set("size_id", String(cfg.sizeId));
    }
    return `/acc_enhance/vector_barcode_pdf?${params.toString()}`;
}

function buildVectorReceiptPdfUrl(reportName, docIds, receiptWidthMm, disposition) {
    const params = new URLSearchParams({
        report_name: reportName,
        ids: (docIds || []).join(","),
        receipt_width: String(receiptWidthMm || 72),
        disposition: disposition || "inline",
        _ts: String(Date.now()),
    });
    return `/acc_enhance/vector_receipt_pdf?${params.toString()}`;
}

function triggerPdfDownload(url) {
    const a = document.createElement("a");
    a.href = url;
    a.style.display = "none";
    document.body.appendChild(a);
    a.click();
    a.remove();
}

function triggerPdfPrintIframe(url, fallbackUrl, notification) {
    const oldFrame = document.getElementById("acc_enhance_vector_print_frame");
    if (oldFrame) {
        oldFrame.remove();
    }
    const iframe = document.createElement("iframe");
    iframe.id = "acc_enhance_vector_print_frame";
    iframe.style.position = "fixed";
    iframe.style.right = "0";
    iframe.style.bottom = "0";
    iframe.style.width = "1px";
    iframe.style.height = "1px";
    iframe.style.border = "0";
    iframe.style.opacity = "0";
    iframe.src = url;

    iframe.onload = () => {
        try {
            iframe.contentWindow.focus();
            iframe.contentWindow.print();
        } catch (_err) {
            const win = window.open(url, "_blank");
            if (!win) {
                triggerPdfDownload(fallbackUrl);
                if (notification) {
                    notification.add(
                        _t("Downloaded crisp PDF (allow popups or use New Tab mode)."),
                        { type: "info" }
                    );
                }
            }
        }
    };
    document.body.appendChild(iframe);
}

function deliverVectorPdf(inlineUrl, attachUrl, openMode, notification) {
    if (openMode === "download") {
        triggerPdfDownload(attachUrl);
        return;
    }
    if (openMode === "print") {
        triggerPdfPrintIframe(inlineUrl, attachUrl, notification);
        return;
    }
    const win = window.open(inlineUrl, "_blank");
    if (!win) {
        triggerPdfDownload(attachUrl);
        if (notification) {
            notification.add(
                _t("Browser blocked the preview tab, so the crisp 203-DPI vector PDF was downloaded instead."),
                { type: "info" }
            );
        }
    }
}

function extractDocIds(action) {
    if (action.context && Array.isArray(action.context.active_ids) && action.context.active_ids.length) {
        return action.context.active_ids;
    }
    if (action.context && action.context.active_id) {
        return [action.context.active_id];
    }
    if (action.data && Array.isArray(action.data.ids) && action.data.ids.length) {
        return action.data.ids;
    }
    return [];
}

async function executeZebraPrint(env, reportName, docIds, printOpts) {
    const cfg = getPrinterConfig();
    const targetPrinter = (printOpts.printerName || cfg.zebraPrinter || "ZebraTLP2844").trim();
    env.services.ui.block();
    try {
        const res = await env.services.rpc("/acc_enhance/zebra_epl", {
            report_name: reportName,
            doc_ids: docIds,
            size_id: printOpts.sizeId || cfg.sizeId || null,
            width_mm: printOpts.widthMm || cfg.widthMm || 100,
            height_mm: printOpts.heightMm || cfg.heightMm || 50,
            gap_mm: printOpts.gapMm !== undefined ? printOpts.gapMm : (cfg.gapMm !== undefined ? cfg.gapMm : 3),
            dpi: printOpts.dpi || cfg.dpi || 203,
            speed: Number(cfg.speed || 2),
            darkness: Number(cfg.darkness !== undefined ? cfg.darkness : 13),
            copies: Number(printOpts.copies || 1),
            per_item_copies: printOpts.perItemCopies || null,
        });

        if (!res || !res.label_count) {
            env.services.notification.add(
                _t("No labels to print (copies = 0 or no records)."),
                { type: "warning" }
            );
            return;
        }

        try {
            const used = await sendRawBase64ToPrinter(res.epl_base64, targetPrinter, env.services.rpc);
            env.services.notification.add(
                sprintf(_t("Printed %s label(s) [%s] to %s."), res.label_count, res.size_text, used),
                { type: "success" }
            );
        } catch (qzErr) {
            console.error("QZ Tray Zebra error:", qzErr);
            downloadRawFallback(res.epl_base64, `${reportName.split(".").pop()}.epl`);
            env.services.notification.add(
                sprintf(
                    _t("QZ Tray error (%s). Downloaded raw .epl file instead. Check QZ Tray and the top-bar printer settings."),
                    qzErr.message || qzErr
                ),
                { type: "warning", sticky: true }
            );
        }
    } finally {
        env.services.ui.unblock();
    }
}

async function executeReceiptPrint(env, reportName, docIds, printOpts) {
    const cfg = getPrinterConfig();
    const targetPrinter = (printOpts.printerName || cfg.receiptPrinter || "POS-80C").trim();
    const widthMm = printOpts.widthMm || getEffectiveReceiptWidth(cfg);
    const autoCut = printOpts.autoCut !== undefined ? Boolean(printOpts.autoCut) : Boolean(cfg.receiptAutoCut);
    const copies = Math.max(1, Math.min(99, Number(printOpts.copies || cfg.receiptDefaultCopies || 1)));

    env.services.ui.block();
    try {
        const res = await env.services.rpc("/acc_enhance/escpos_receipt", {
            report_name: reportName,
            doc_ids: docIds,
            width_mm: widthMm,
            auto_cut: autoCut,
            copies: copies,
        });

        if (!res || !res.receipt_count) {
            env.services.notification.add(_t("No receipts found to print."), { type: "warning" });
            return;
        }

        try {
            const used = await sendRawBase64ToPrinter(res.escpos_base64, targetPrinter, env.services.rpc);
            env.services.notification.add(
                sprintf(_t("Printed %s receipt copy/copies to %s."), res.receipt_count, used),
                { type: "success" }
            );
        } catch (qzErr) {
            console.error("QZ Tray POS-80C error:", qzErr);
            downloadRawFallback(res.escpos_base64, `${reportName.split(".").pop()}.bin`);
            env.services.notification.add(
                sprintf(
                    _t("QZ Tray error (%s). Downloaded raw ESC/POS .bin file instead. Check QZ Tray and POS-80C printer name."),
                    qzErr.message || qzErr
                ),
                { type: "warning", sticky: true }
            );
        }
    } finally {
        env.services.ui.unblock();
    }
}

// ---------------------------------------------------------------------------
// 1. Owl 2 Copies Modal Dialog (for Multi-Copy QZ Barcodes, Carpet & Receipts)
// ---------------------------------------------------------------------------
class QzPrintCopiesDialog extends Component {
    setup() {
        this.copiesInputRef = useRef("copiesInput");
        const cfg = getPrinterConfig();
        const isBarcode = this.props.mode === "barcode";
        const initialCopies = isBarcode
            ? Number(cfg.barcodeDefaultCopies || 1)
            : Number(cfg.receiptDefaultCopies || 1);

        const initialItems = (this.props.items || []).map((it) => ({
            key: it.key,
            name: it.name,
            code: it.code,
            copies: initialCopies,
        }));

        let initSizeId = cfg.sizeId ? "" + cfg.sizeId : "";
        const sizes = this.props.sizes || [];
        if (isBarcode && sizes.length) {
            const found = sizes.find((s) => "" + s.id === initSizeId) || sizes[0];
            initSizeId = "" + found.id;
        }

        this.state = useState({
            copies: initialCopies,
            selectedSizeId: initSizeId,
            autoCut: Boolean(cfg.receiptAutoCut),
            items: initialItems,
        });

        onMounted(() => {
            if (this.copiesInputRef.el) {
                this.copiesInputRef.el.focus();
                this.copiesInputRef.el.select();
            }
        });
    }

    get totalLabelsCount() {
        if (this.props.mode === "barcode" && this.state.items.length > 1) {
            return this.state.items.reduce((acc, it) => acc + Math.max(0, Number(it.copies) || 0), 0);
        }
        const mult = Math.max(1, this.state.items.length || 1);
        return Math.max(1, Number(this.state.copies) || 1) * mult;
    }

    setQuickCopies(n) {
        this.state.copies = n;
        for (const it of this.state.items) {
            it.copies = n;
        }
    }

    onGlobalCopiesInput(ev) {
        const val = Math.max(1, Math.min(999, parseInt(ev.target.value, 10) || 1));
        this.state.copies = val;
        for (const it of this.state.items) {
            it.copies = val;
        }
    }

    onKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.onConfirm();
        }
    }

    onConfirm() {
        const copies = Math.max(1, Math.min(999, parseInt(this.state.copies, 10) || 1));
        let perItemCopies = null;
        if (this.props.mode === "barcode" && this.state.items.length > 1) {
            perItemCopies = {};
            for (const it of this.state.items) {
                perItemCopies[it.key] = Math.max(0, Math.min(999, parseInt(it.copies, 10) || 0));
            }
        }
        const chosenSize = (this.props.sizes || []).find(
            (s) => "" + s.id === "" + this.state.selectedSizeId
        );
        this.props.onPrint({
            copies,
            perItemCopies,
            autoCut: this.state.autoCut,
            sizeId: chosenSize ? chosenSize.id : null,
            widthMm: chosenSize ? chosenSize.width_mm : undefined,
            heightMm: chosenSize ? chosenSize.height_mm : undefined,
            gapMm: chosenSize ? chosenSize.gap_mm : undefined,
            dpi: chosenSize ? chosenSize.dpi : undefined,
        });
        this.props.close();
    }
}

QzPrintCopiesDialog.components = { Dialog };
QzPrintCopiesDialog.template = "acc_enhance.QzPrintCopiesDialog";

// ---------------------------------------------------------------------------
// 2. Unified Odoo 16 Report Action Handler:
//    - qweb-text -> QZ Tray Direct (Zebra EPL2 Barcodes + Carpet + POS-80C)
//    - qweb-pdf  -> Crisp 203-DPI ReportLab Vector PDFs (Barcodes, Carpet, Receipts)
// ---------------------------------------------------------------------------
registry.category("ir.actions.report handlers").add("acc_enhance_unified_thermal", async (action, options, env) => {
    if (!action.report_name) {
        return false;
    }

    const cfg = getPrinterConfig();
    const docIds = extractDocIds(action);

    // --- PATH A: Direct QZ Tray Hardware Printing (qweb-text) ---
    if (action.report_type === "qweb-text") {
        const isZebra = action.report_name.startsWith("acc_enhance.zebra_epl_");
        const isEscPos = action.report_name.startsWith("acc_enhance.escpos_receipt_");
        if (!isZebra && !isEscPos) {
            return false;
        }

        if (isZebra) {
            if (!cfg.askBarcodeCopies) {
                await executeZebraPrint(env, action.report_name, docIds, {
                    copies: Number(cfg.barcodeDefaultCopies || 1),
                });
                return true;
            }

            let sizes = [];
            let items = [];
            try {
                const [sRes, iRes] = await Promise.all([
                    env.services.rpc("/acc_enhance/barcode_sizes", {}),
                    env.services.rpc("/acc_enhance/zebra_epl/preview_items", {
                        report_name: action.report_name,
                        doc_ids: docIds,
                    }),
                ]);
                sizes = (sRes && sRes.sizes) || [];
                items = (iRes && iRes.items) || [];
            } catch (_err) {
                // Fallback to cached config
            }

            const dlgTitle =
                action.report_name === "acc_enhance.zebra_epl_carpet_label"
                    ? sprintf(_t("Print Carpet Label — %s"), cfg.zebraPrinter)
                    : sprintf(_t("Print Zebra Labels — %s"), cfg.zebraPrinter);

            env.services.dialog.add(QzPrintCopiesDialog, {
                title: dlgTitle,
                mode: "barcode",
                printerName: cfg.zebraPrinter,
                sizes,
                items,
                onPrint: (opts) => {
                    executeZebraPrint(env, action.report_name, docIds, opts);
                },
            });
            return true;
        }

        if (isEscPos) {
            if (!cfg.askReceiptCopies) {
                await executeReceiptPrint(env, action.report_name, docIds, {
                    copies: Number(cfg.receiptDefaultCopies || 1),
                });
                return true;
            }

            env.services.dialog.add(QzPrintCopiesDialog, {
                title: sprintf(_t("Print Receipt — %s"), cfg.receiptPrinter),
                mode: "receipt",
                printerName: cfg.receiptPrinter,
                sizes: [],
                items: [],
                onPrint: (opts) => {
                    executeReceiptPrint(env, action.report_name, docIds, opts);
                },
            });
            return true;
        }
    }

    // --- PATH B: Crisp 203-DPI ReportLab Vector PDFs (qweb-pdf, No QZ Needed) ---
    if (action.report_type === "qweb-pdf") {
        if (VECTOR_BARCODE_PDF_REPORTS.has(action.report_name)) {
            if (!cfg.vectorBarcodePdfEnabled) {
                return false;
            }
            const inlineUrl = buildVectorBarcodePdfUrl(action.report_name, docIds, cfg, "inline");
            const attachUrl = buildVectorBarcodePdfUrl(action.report_name, docIds, cfg, "attachment");
            deliverVectorPdf(inlineUrl, attachUrl, cfg.pdfOpenMode, env.services.notification);
            return true;
        }

        if (VECTOR_RECEIPT_PDF_REPORTS.has(action.report_name)) {
            if (!cfg.vectorReceiptPdfEnabled) {
                return false;
            }
            const rWidth = getEffectiveReceiptWidth(cfg);
            const inlineUrl = buildVectorReceiptPdfUrl(action.report_name, docIds, rWidth, "inline");
            const attachUrl = buildVectorReceiptPdfUrl(action.report_name, docIds, rWidth, "attachment");
            deliverVectorPdf(inlineUrl, attachUrl, cfg.pdfOpenMode, env.services.notification);
            return true;
        }
    }

    return false;
});

// ---------------------------------------------------------------------------
// 3. Unified Systray Widget: QZ Tray (Zebra + POS-80C) + Crisp Vector PDFs
//    Includes RTL/LTR viewport-safe positioning so the dropdown NEVER clips!
// ---------------------------------------------------------------------------
class QzPrinterSystray extends Component {
    setup() {
        this.rpc = useService("rpc");
        this.actionService = useService("action");
        this.notification = useService("notification");
        this.rootRef = useRef("root");

        const initial = getPrinterConfig();
        this.state = useState({
            open: false,
            menuStyle: "",
            loadingPrinters: false,
            printers: [],
            sizes: [],
            savingSize: false,
            // Barcode printer settings (shared label size for QZ EPL2 & Vector PDF)
            zebraPrinter: initial.zebraPrinter,
            selectedSizeId: initial.sizeId ? "" + initial.sizeId : "",
            widthMm: initial.widthMm,
            heightMm: initial.heightMm,
            gapMm: initial.gapMm,
            dpi: initial.dpi,
            shortLabel: initial.shortLabel,
            speed: initial.speed,
            darkness: initial.darkness,
            barcodeDefaultCopies: initial.barcodeDefaultCopies,
            askBarcodeCopies: initial.askBarcodeCopies,
            // Inline size editor ("none" | "new" | "edit")
            editorMode: "none",
            editId: null,
            editName: "",
            editWidthMm: 50,
            editHeightMm: 25,
            editGapMm: 3,
            editDpi: 203,
            editLockRatio: true,
            // Receipt printer settings (shared width for QZ POS-80C & Vector PDF)
            receiptPrinter: initial.receiptPrinter,
            receiptWidth: initial.receiptWidth,
            receiptCustomMm: initial.receiptCustomMm,
            receiptAutoCut: initial.receiptAutoCut,
            receiptDefaultCopies: initial.receiptDefaultCopies,
            askReceiptCopies: initial.askReceiptCopies,
            // Conventional Vector PDF settings
            vectorBarcodePdfEnabled: initial.vectorBarcodePdfEnabled,
            vectorReceiptPdfEnabled: initial.vectorReceiptPdfEnabled,
            pdfOpenMode: initial.pdfOpenMode,
        });

        this._onOutsideClick = (ev) => {
            if (this.state.open && this.rootRef.el && !this.rootRef.el.contains(ev.target)) {
                this.state.open = false;
                this.state.editorMode = "none";
            }
        };
        this._onWindowResize = () => {
            if (this.state.open) {
                this._updateMenuPosition();
            }
        };
        window.addEventListener("click", this._onOutsideClick);
        window.addEventListener("resize", this._onWindowResize);
        onWillUnmount(() => {
            window.removeEventListener("click", this._onOutsideClick);
            window.removeEventListener("resize", this._onWindowResize);
        });

        this.loadSizes();
    }

    _updateMenuPosition() {
        const vw = window.innerWidth || 1024;
        const vh = window.innerHeight || 768;
        const margin = 8;
        const menuW = Math.min(360, Math.max(260, vw - margin * 2));
        const rtl = isRtlDocument();

        let top = 46;
        let left = margin;
        if (this.rootRef.el) {
            const rect = this.rootRef.el.getBoundingClientRect();
            top = Math.round(rect.bottom + 4);
            // In Arabic RTL, systray sits on the left -> anchor menu's left edge to button's left edge.
            // In English LTR, systray sits on the right -> anchor menu's right edge to button's right edge.
            const preferredLeft = rtl ? rect.left : rect.right - menuW;
            const maxLeft = Math.max(margin, vw - menuW - margin);
            left = Math.round(Math.min(Math.max(preferredLeft, margin), maxLeft));
        }

        const maxH = Math.max(240, vh - top - 12);
        const dirCss = rtl ? "rtl" : "ltr";
        const textAlign = rtl ? "right" : "left";
        this.state.menuStyle =
            `position: fixed; top: ${top}px; left: ${left}px; right: auto; ` +
            `width: ${menuW}px; max-width: calc(100vw - 16px); max-height: ${maxH}px; ` +
            `overflow-y: auto; z-index: 1060; direction: ${dirCss}; text-align: ${textAlign};`;
    }

    async loadSizes() {
        try {
            const res = await this.rpc("/acc_enhance/barcode_sizes", {});
            const sizes = (res && res.sizes) || [];
            this.state.sizes = sizes;
            this._syncSelectedSize(sizes);
        } catch (_err) {
            // Keep cached fallback
        }
    }

    _syncSelectedSize(sizes) {
        if (!sizes.length) {
            return;
        }
        let match = null;
        if (this.state.selectedSizeId) {
            match = sizes.find((s) => "" + s.id === "" + this.state.selectedSizeId);
        }
        if (!match) {
            match = sizes.find(
                (s) =>
                    Math.abs(s.width_mm - Number(this.state.widthMm)) < 0.1 &&
                    Math.abs(s.height_mm - Number(this.state.heightMm)) < 0.1
            );
        }
        if (!match) {
            match = sizes[0];
        }
        this._applySizeToState(match, true);
    }

    _applySizeToState(sz, persist = false) {
        if (!sz) {
            return;
        }
        this.state.selectedSizeId = "" + sz.id;
        this.state.widthMm = sz.width_mm;
        this.state.heightMm = sz.height_mm;
        this.state.gapMm = sz.gap_mm !== undefined ? sz.gap_mm : 3;
        this.state.dpi = sz.dpi || 203;
        this.state.shortLabel = sz.short_label;
        if (persist) {
            savePrinterConfig(this._currentCfg());
        }
    }

    get selectedSizeObj() {
        return this.state.sizes.find((s) => "" + s.id === "" + this.state.selectedSizeId) || null;
    }

    toggleMenu() {
        this.state.open = !this.state.open;
        if (this.state.open) {
            this.state.editorMode = "none";
            this._updateMenuPosition();
            this.loadSizes();
        }
    }

    async refreshPrinters() {
        this.state.loadingPrinters = true;
        try {
            const qz = await connectQz(this.rpc);
            const list = await qz.printers.find();
            this.state.printers = Array.isArray(list) ? list : [list];
        } catch (err) {
            this.notification.add(
                sprintf(
                    _t("QZ Tray not detected on this PC (%s). Crisp Vector PDFs still work without QZ Tray."),
                    err.message || err
                ),
                { type: "warning" }
            );
        } finally {
            this.state.loadingPrinters = false;
        }
    }

    onSizeSelectChange(ev) {
        const newId = ev.target.value;
        const sz = this.state.sizes.find((s) => "" + s.id === "" + newId);
        if (sz) {
            this._applySizeToState(sz, false);
        }
    }

    startNewSize() {
        this.state.editorMode = "new";
        this.state.editId = null;
        this.state.editName = "";
        this.state.editWidthMm = 50;
        this.state.editHeightMm = 25;
        this.state.editGapMm = 3;
        this.state.editDpi = 203;
        this.state.editLockRatio = true;
    }

    startEditSize() {
        const sz = this.selectedSizeObj;
        if (!sz) {
            this.startNewSize();
            return;
        }
        this.state.editorMode = "edit";
        this.state.editId = sz.id;
        this.state.editName = sz.name;
        this.state.editWidthMm = sz.width_mm;
        this.state.editHeightMm = sz.height_mm;
        this.state.editGapMm = sz.gap_mm !== undefined ? sz.gap_mm : 3;
        this.state.editDpi = sz.dpi || 203;
        const ratio = sz.height_mm ? sz.width_mm / sz.height_mm : 2.0;
        this.state.editLockRatio = Math.abs(ratio - 2.0) < 0.05;
    }

    cancelEditor() {
        this.state.editorMode = "none";
    }

    onEditWidthInput(ev) {
        const w = parseFloat(ev.target.value);
        this.state.editWidthMm = ev.target.value;
        if (this.state.editLockRatio && Number.isFinite(w) && w > 0) {
            this.state.editHeightMm = Math.round((w / 2.0) * 100) / 100;
        }
    }

    onEditHeightInput(ev) {
        const h = parseFloat(ev.target.value);
        this.state.editHeightMm = ev.target.value;
        if (this.state.editLockRatio && Number.isFinite(h) && h > 0) {
            this.state.editWidthMm = Math.round((h * 2.0) * 100) / 100;
        }
    }

    async saveSizeRecord() {
        this.state.savingSize = true;
        try {
            const res = await this.rpc("/acc_enhance/barcode_sizes/save", {
                size_id: this.state.editorMode === "edit" ? this.state.editId : null,
                name: this.state.editName,
                width_mm: Number(this.state.editWidthMm),
                height_mm: Number(this.state.editHeightMm),
                gap_mm: Number(this.state.editGapMm),
                dpi: Number(this.state.editDpi || 203),
            });
            if (res && res.error) {
                this.notification.add(res.error, { type: "danger" });
                return;
            }
            if (res && res.sizes) {
                this.state.sizes = res.sizes;
            }
            if (res && res.size) {
                this._applySizeToState(res.size, true);
                this.notification.add(
                    sprintf(_t("Saved size: %s (%s × %s mm)"), res.size.name, res.size.width_mm, res.size.height_mm),
                    { type: "success" }
                );
            }
            this.state.editorMode = "none";
        } catch (err) {
            this.notification.add(
                sprintf(_t("Could not save size: %s"), err.message || err),
                { type: "danger" }
            );
        } finally {
            this.state.savingSize = false;
        }
    }

    async deleteSizeRecord() {
        if (!this.state.editId) {
            return;
        }
        this.state.savingSize = true;
        try {
            const res = await this.rpc("/acc_enhance/barcode_sizes/delete", {
                size_id: this.state.editId,
            });
            if (res && res.error) {
                this.notification.add(res.error, { type: "warning" });
                return;
            }
            const sizes = (res && res.sizes) || [];
            this.state.sizes = sizes;
            this.state.selectedSizeId = "";
            this._syncSelectedSize(sizes);
            this.state.editorMode = "none";
            this.notification.add(_t("Label size deleted."), { type: "info" });
        } catch (err) {
            this.notification.add(
                sprintf(_t("Could not delete size: %s"), err.message || err),
                { type: "danger" }
            );
        } finally {
            this.state.savingSize = false;
        }
    }

    openSizesManager() {
        this.state.open = false;
        this.state.editorMode = "none";
        this.actionService.doAction("acc_enhance.action_barcode_label_size");
    }

    downloadOverrideCert() {
        window.location.href = "/acc_enhance/qz/override.crt";
    }

    _currentCfg() {
        const sz = this.selectedSizeObj;
        return {
            zebraPrinter: (this.state.zebraPrinter || "").trim() || "ZebraTLP2844",
            sizeId: sz ? sz.id : (this.state.selectedSizeId ? Number(this.state.selectedSizeId) : null),
            widthMm: sz ? sz.width_mm : Number(this.state.widthMm || 100),
            heightMm: sz ? sz.height_mm : Number(this.state.heightMm || 50),
            gapMm: sz ? sz.gap_mm : Number(this.state.gapMm !== undefined ? this.state.gapMm : 3),
            dpi: sz ? sz.dpi : Number(this.state.dpi || 203),
            shortLabel: sz ? sz.short_label : (this.state.shortLabel || "10×5"),
            speed: Number(this.state.speed || 2),
            darkness: Number(this.state.darkness !== undefined ? this.state.darkness : 13),
            barcodeDefaultCopies: Math.max(1, Number(this.state.barcodeDefaultCopies || 1)),
            askBarcodeCopies: Boolean(this.state.askBarcodeCopies),
            receiptPrinter: (this.state.receiptPrinter || "").trim() || "POS-80C",
            receiptWidth: this.state.receiptWidth,
            receiptCustomMm: Number(this.state.receiptCustomMm || 72),
            receiptAutoCut: Boolean(this.state.receiptAutoCut),
            receiptDefaultCopies: Math.max(1, Number(this.state.receiptDefaultCopies || 1)),
            askReceiptCopies: Boolean(this.state.askReceiptCopies),
            vectorBarcodePdfEnabled: Boolean(this.state.vectorBarcodePdfEnabled),
            vectorReceiptPdfEnabled: Boolean(this.state.vectorReceiptPdfEnabled),
            pdfOpenMode: this.state.pdfOpenMode || "tab",
        };
    }

    saveSettings() {
        const cfg = this._currentCfg();
        savePrinterConfig(cfg);
        this.state.open = false;
        this.state.editorMode = "none";
        this.notification.add(
            sprintf(
                _t("Saved for this PC — Zebra: %s (%s) | Receipt: %s"),
                cfg.zebraPrinter,
                cfg.shortLabel,
                cfg.receiptPrinter
            ),
            { type: "success" }
        );
    }

    async testZebraPrint() {
        const cfg = this._currentCfg();
        savePrinterConfig(cfg);
        try {
            const res = await this.rpc("/acc_enhance/zebra_epl", {
                report_name: "acc_enhance.zebra_epl_test",
                doc_ids: [],
                size_id: cfg.sizeId,
                width_mm: cfg.widthMm,
                height_mm: cfg.heightMm,
                gap_mm: cfg.gapMm,
                dpi: cfg.dpi,
                speed: cfg.speed,
                darkness: cfg.darkness,
                copies: 1,
            });
            const used = await sendRawBase64ToPrinter(res.epl_base64, cfg.zebraPrinter, this.rpc);
            this.notification.add(
                sprintf(_t("Test QZ label (%s) printed to %s."), res.size_text, used),
                { type: "success" }
            );
        } catch (err) {
            this.notification.add(
                sprintf(_t("Zebra QZ test failed: %s"), err.message || err),
                { type: "danger", sticky: true }
            );
        }
    }

    async testReceiptPrint() {
        const cfg = this._currentCfg();
        savePrinterConfig(cfg);
        try {
            const res = await this.rpc("/acc_enhance/escpos_receipt", {
                report_name: "acc_enhance.escpos_receipt_test",
                doc_ids: [],
                width_mm: getEffectiveReceiptWidth(cfg),
                auto_cut: cfg.receiptAutoCut,
                copies: 1,
            });
            const used = await sendRawBase64ToPrinter(res.escpos_base64, cfg.receiptPrinter, this.rpc);
            this.notification.add(
                sprintf(_t("Test QZ receipt printed to %s."), used),
                { type: "success" }
            );
        } catch (err) {
            this.notification.add(
                sprintf(_t("POS-80C QZ test failed: %s"), err.message || err),
                { type: "danger", sticky: true }
            );
        }
    }

    previewTestPdfBarcode() {
        const cfg = this._currentCfg();
        savePrinterConfig(cfg);
        const inlineUrl = buildVectorBarcodePdfUrl("acc_enhance.vector_pdf_test", [], cfg, "inline");
        const attachUrl = buildVectorBarcodePdfUrl("acc_enhance.vector_pdf_test", [], cfg, "attachment");
        deliverVectorPdf(inlineUrl, attachUrl, cfg.pdfOpenMode, this.notification);
    }

    previewTestPdfReceipt() {
        const cfg = this._currentCfg();
        savePrinterConfig(cfg);
        const rWidth = getEffectiveReceiptWidth(cfg);
        const inlineUrl = buildVectorReceiptPdfUrl("acc_enhance.vector_receipt_test", [], rWidth, "inline");
        const attachUrl = buildVectorReceiptPdfUrl("acc_enhance.vector_receipt_test", [], rWidth, "attachment");
        deliverVectorPdf(inlineUrl, attachUrl, cfg.pdfOpenMode, this.notification);
    }
}

QzPrinterSystray.template = "acc_enhance.QzPrinterSystray";

registry.category("systray").add(
    "acc_enhance.qz_printer_systray",
    { Component: QzPrinterSystray },
    { sequence: 25 }
);
