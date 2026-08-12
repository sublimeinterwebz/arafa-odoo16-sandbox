odoo.define('arafa_ecommerce.variant_carousel_fix', function (require) {
    'use strict';

    var publicWidget = require('web.public.widget');

    publicWidget.registry.ArafaVariantCarouselFix = publicWidget.Widget.extend({
        selector: '#wrapwrap',
        events: {
            'change input.js_variant_change, select.js_variant_change, input[name="product_id"]': '_onVariantChanged',
            'click .js_attribute_value, .css_attribute_color': '_onVariantChanged',
        },

        start: function () {
            this._updateVariantMedia();
            return this._super.apply(this, arguments);
        },

        _onVariantChanged: function () {
            var self = this;
            setTimeout(function () {
                self._updateVariantMedia();
            }, 150);
        },

        _updateVariantMedia: function () {
            var $productIdInput = $('input[name="product_id"]');
            if (!$productIdInput.length) return;
            var variantId = $productIdInput.val();
            if (!variantId) return;

            var $carousel = $('#o-carousel-product');
            if (!$carousel.length) return;

            // 1. Toggle Slides Visibility
            var $items = $carousel.find('.carousel-item');
            $items.each(function () {
                var $item = $(this);
                if ($item.hasClass('o_variant_media')) {
                    if ($item.hasClass('o_variant_media_' + variantId)) {
                        $item.removeClass('d-none');
                    } else {
                        $item.addClass('d-none');
                        $item.removeClass('active');
                    }
                }
            });

            // 2. Toggle Indicators Visibility
            var $indicators = $carousel.find('.carousel-indicators li, .carousel-indicators button');
            $indicators.each(function () {
                var $ind = $(this);
                if ($ind.hasClass('o_variant_media')) {
                    if ($ind.hasClass('o_variant_media_' + variantId)) {
                        $ind.removeClass('d-none');
                    } else {
                        $ind.addClass('d-none');
                        $ind.removeClass('active');
                    }
                }
            });

            // 3. Ensure active states are properly assigned
            setTimeout(function () {
                var $activeItem = $carousel.find('.carousel-item.active');
                if (!$activeItem.length || $activeItem.hasClass('d-none') || $activeItem.css('display') === 'none') {
                    $carousel.find('.carousel-item').not('.d-none').first().addClass('active');
                }
                var $activeInd = $carousel.find('.carousel-indicators .active');
                if (!$activeInd.length || $activeInd.hasClass('d-none')) {
                    $carousel.find('.carousel-indicators li:not(.d-none), .carousel-indicators button:not(.d-none)').first().addClass('active');
                }
            }, 50);
        }
    });
});