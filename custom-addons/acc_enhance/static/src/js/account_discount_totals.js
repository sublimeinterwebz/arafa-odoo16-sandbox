/** @odoo-module **/
"use strict";

import { Component, useState, onWillUpdateProps } from "owl";
import AbstractFieldOwl from "web.AbstractFieldOwl";
import field_registry from "web.field_registry_owl";
import fieldUtils from "web.field_utils";
import session from "web.session";

/**
 * DiscountTotalsWidget is a new widget written from scratch that displays
 * discount_total and amount_before_discount along with tax subtotals and tax groups.
 */
class DiscountTotalsWidget extends AbstractFieldOwl {
    setup() {
        super.setup();
        // Initialize the totals state from the field value.
        this.totals = useState({ value: this.value || {} });
        // Determine if the field is read-only.
        this.readonly =
            this.mode === "readonly" ||
            this.record.evalModifiers(this.attrs.modifiers).readonly;
        // Recompute formats when properties update.
        onWillUpdateProps(this.onWillUpdateProps);
        this._computeTotals();
    }

    onWillUpdateProps(nextProps) {
        this.totals.value = nextProps.record.data[this.props.fieldName] || {};
        this._computeTotals();
    }

    /**
     * _computeTotals:
     * - Formats discount_total and amount_before_discount.
     * - Formats subtotals and tax groups (if available) using the current currency.
     * - Computes the overall total.
     */
    _computeTotals() {
        if (!this.totals.value) return;

        // Retrieve currency from the record; use default if missing.
        let currency;
        if (
            this.props.record.data.currency_id &&
            this.props.record.data.currency_id.data
        ) {
            currency = session.get_currency(
                this.props.record.data.currency_id.data.id
            );
        } else {
            // Fallback currency formatting (digits: 2)
            currency = { digits: [16, 2] };
        }

        // Format the discount_total and amount_before_discount fields.
        this.totals.value.formatted_discount_total = fieldUtils.format.monetary(
            this.totals.value.discount_total,
            null,
            { currency: currency }
        );
        this.totals.value.formatted_amount_before_discount = fieldUtils.format.monetary(
            this.totals.value.amount_before_discount,
            null,
            { currency: currency }
        );

        // If subtotals_order exists, process tax subtotals and groups.
        if (this.totals.value.subtotals_order) {
            let amount_untaxed = this.totals.value.amount_untaxed || 0;
            let amount_tax = 0;
            let subtotals = [];
            for (let subtotalName of this.totals.value.subtotals_order) {
                // Here we simply add untaxed amount and tax accumulated so far.
                let amount_total = amount_untaxed + amount_tax;
                subtotals.push({
                    name: subtotalName,
                    amount: amount_total,
                    formatted_amount: fieldUtils.format.monetary(
                        amount_total,
                        null,
                        { currency: currency }
                    ),
                });
                let group =
                    this.totals.value.groups_by_subtotal &&
                    this.totals.value.groups_by_subtotal[subtotalName];
                if (group) {
                    // For each tax group, accumulate the tax and format the amounts.
                    for (let i = 0; i < group.length; i++) {
                        amount_tax += group[i].tax_group_amount;
                        group[i].formatted_tax_group_amount = fieldUtils.format.monetary(
                            group[i].tax_group_amount,
                            null,
                            { currency: currency }
                        );
                        group[i].formatted_tax_group_base_amount = fieldUtils.format.monetary(
                            group[i].tax_group_base_amount,
                            null,
                            { currency: currency }
                        );
                    }
                }
            }
            this.totals.value.subtotals = subtotals;
            this.totals.value.amount_total = amount_untaxed + amount_tax;
            this.totals.value.formatted_amount_total = fieldUtils.format.monetary(
                this.totals.value.amount_total,
                null,
                { currency: currency }
            );
        }
    }
}

DiscountTotalsWidget.template = "account.DiscountTotalsWidgetTemplate";
field_registry.add("account-discount-totals-field", DiscountTotalsWidget);

export default DiscountTotalsWidget;
