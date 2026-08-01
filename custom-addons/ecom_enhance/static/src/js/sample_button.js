odoo.define('ecom_enhance.order_sample', function (require) {
    "use strict";

    var publicWidget = require('web.public.widget');
    var ajax = require('web.ajax');

    publicWidget.registry.OrderSampleButton = publicWidget.Widget.extend({
        // This selector targets the main product page wrapper
        selector: '#product_detail', 
        events: {
            'click #order_sample_btn': '_onClickOrderSample',
        },

        _onClickOrderSample: function (ev) {
            ev.preventDefault();
            var $btn = $(ev.currentTarget);
            var productId = $btn.data('product-id');

            // Disable the button and add a loading spinner to prevent double-clicks
            $btn.prop('disabled', true).prepend('<i class="fa fa-spinner fa-spin me-1"></i> ');

            // Make the call to our Python controller
            ajax.jsonRpc('/shop/cart/add_sample', 'call', {
                'product_id': productId,
            }).then(function (data) {
                if (data.error) {
                    // If the Python code returns an error (e.g., out of stock)
                    alert(data.error);
                    $btn.prop('disabled', false).find('.fa-spinner').remove();
                } else if (data.success) {
                    // On success, redirect the user straight to the cart!
                    window.location.href = '/shop/cart';
                }
            }).guardedCatch(function () {
                // Failsafe in case of server error
                $btn.prop('disabled', false).find('.fa-spinner').remove();
            });
        },
    });
});