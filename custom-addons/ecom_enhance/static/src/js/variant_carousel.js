odoo.define('ecom_enhance.carousel_options', function (require) {
    'use strict';

    var options = require('web_editor.snippets.options');

    options.registry.RandomCarouselOptions = options.Class.extend({
        _select: function (previewMode, widgetValue, params) {
            var self = this;
            return this._super.apply(this, arguments).then(function () {
                // Trigger live re-render of this specific carousel instance in the editor
                if (window.initRandomCarousels) {
                    window.initRandomCarousels(self.$target[0]);
                }
            });
        },
    });
});