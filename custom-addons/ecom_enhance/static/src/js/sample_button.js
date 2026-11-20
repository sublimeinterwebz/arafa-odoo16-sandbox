odoo.define('ecom_enhance.order_sample', function (require) {
    "use strict";

    var publicWidget = require('web.public.widget');
    var ajax = require('web.ajax');

    publicWidget.registry.OrderSampleButton = publicWidget.Widget.extend({
        // This selector targets the main product page wrapper
        selector: '#product_detail',
        events: {
            'click #order_sample_btn': '_onClickOrderSample',
            'change input.product_id': '_onChangeVariant',
        },

        _getSelectedProductId: function ($btn) {
            var $form = $btn.closest('form');
            var $productContainer = $btn.closest('.js_product');
            var rawId = ($form.length && $form.find('input.product_id').val())
                || ($productContainer.length && $productContainer.find('input.product_id').val())
                || this.$('.js_main_product input.product_id').val()
                || this.$('input.product_id').first().val()
                || $btn.attr('data-product-id')
                || $btn.data('product-id');
            return parseInt(rawId, 10);
        },

        _onChangeVariant: function (ev) {
            var $input = $(ev.currentTarget);
            var $btn = this.$('#order_sample_btn');
            if (!$btn.length) {
                return;
            }
            var $btnForm = $btn.closest('form');
            if ($btnForm.length && !$btnForm.is($input.closest('form'))) {
                return;
            }
            var variantId = parseInt($input.val(), 10);
            if (variantId) {
                $btn.attr('data-product-id', variantId);
            }
        },

        _showAddedNotice: function ($btn) {
            var $wrapper = $btn.parent();
            $wrapper.find('.sample-added-notice').remove();
            var $notice = $(
                '<div class="sample-added-notice alert alert-success py-2 px-3 mt-2 mb-0 small d-flex align-items-center justify-content-between" role="status">' +
                    '<span><i class="fa fa-check-circle me-1"></i> Sample added to cart.</span>' +
                    '<a href="/shop/cart" class="alert-link ms-2 text-nowrap">View Cart</a>' +
                '</div>'
            );
            $wrapper.append($notice);
            clearTimeout(this._sampleNoticeTimer);
            this._sampleNoticeTimer = setTimeout(function () {
                $notice.fadeOut(300, function () {
                    $(this).remove();
                });
            }, 4000);
        },

        _onClickOrderSample: function (ev) {
            ev.preventDefault();
            var self = this;
            var $btn = $(ev.currentTarget);
            var productId = this._getSelectedProductId($btn);

            if (!productId) {
                alert('Please select a valid product variant first.');
                return;
            }

            // Disable the button and add a loading spinner to prevent double-clicks
            $btn.prop('disabled', true).prepend('<i class="fa fa-spinner fa-spin me-1"></i> ');

            // Make the call to our Python controller
            ajax.jsonRpc('/shop/cart/add_sample', 'call', {
                'product_id': productId,
            }).then(function (data) {
                $btn.prop('disabled', false).find('.fa-spinner').remove();
                if (data.error) {
                    // If the Python code returns an error (e.g., out of stock)
                    alert(data.error);
                } else if (data.success) {
                    // Update navbar cart badge and stay on the product page
                    if (typeof data.cart_quantity !== 'undefined') {
                        $('.my_cart_quantity').text(data.cart_quantity).removeClass('d-none');
                        $('.o_wsale_my_cart').removeClass('d-none');
                        try {
                            sessionStorage.setItem('website_sale_cart_quantity', data.cart_quantity);
                        } catch (e) {
                            // Ignore storage errors in restricted browsing modes
                        }
                    }
                    self._showAddedNotice($btn);
                }
            }).guardedCatch(function () {
                // Failsafe in case of server error
                $btn.prop('disabled', false).find('.fa-spinner').remove();
            });
        },
    });
});
