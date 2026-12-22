// Bag page: a tap on + or - shows at once, and the shop confirms it behind.
// Odoo waits half a second and the server before it changes anything on the page.
document.addEventListener('DOMContentLoaded', function () {
// Odoo's loader is ready only now
odoo.define('arafa_custom.bag', function (require) {
  var core = require('web.core');
  var utils = require('website_sale.utils');
  var table = '#cart_products';
  var waiting = {}; // line id: what the shopper wants, not sent yet
  var sending = null, timer = null, goTo = null;

  if (document.body.classList.contains('editor_enable')) { return; }

  function all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function field(id) { return document.querySelector(table + ' input.js_quantity[data-line-id="' + id + '"]'); }
  function known(input) { return parseInt(input.defaultValue, 10) || 0; } // what the shop last confirmed
  function read(el) { return parseFloat(el.textContent.replace(/[^\d.-]/g, '')) || 0; }
  function write(el, amount) {
    el.textContent = amount.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function shift(sel, by) {
    // The page holds two summaries, for phones and for wide screens
    all('.js_cart_summary').forEach(function (box) {
      var el = box.querySelector(sel + ' .oe_currency_value');
      if (el) { write(el, read(el) + by); }
    });
  }
  function count(n) {
    all('.my_cart_quantity').forEach(function (el) { el.textContent = n || ''; });
    try { sessionStorage.setItem('website_sale_cart_quantity', n); } catch (e) { return; }
  }

  // Shows a quantity with its prices, the order total and the bag count
  function show(input, qty) {
    var row = input.closest('tr');
    var was = parseInt(input.dataset.shown || input.defaultValue, 10) || 0;
    var by = qty - was;
    input.value = qty;
    input.dataset.shown = qty;
    row.classList.toggle('o_arafa_leaving', qty === 0);
    if (!by) { return; }
    var badge = document.querySelector('.my_cart_quantity');
    if (badge) { count(Math.max(0, (parseInt(badge.textContent, 10) || 0) + by)); }
    var moved = {};
    ['now', 'old'].forEach(function (kind) {
      var el = row.querySelector('.o_arafa_sum_' + kind);
      if (!el) { return; }
      var each = parseFloat(el.dataset.each);
      moved[kind] = Math.round(each * qty * 100) / 100 - Math.round(each * was * 100) / 100;
      if (qty) { write(el.querySelector('.oe_currency_value'), each * qty); }
    });
    // Taxes and promo codes are for the shop to work out
    if (document.querySelector('.js_cart_summary #order_total_taxes, ' + table + ' [data-reward]')) { return; }
    var full = 'old' in moved ? moved.old : moved.now;
    shift('#order_total_untaxed', full);
    shift('#order_total_custom_discount', full - moved.now);
    shift('#order_total', moved.now);
  }

  function want(input, qty) {
    show(input, qty);
    waiting[input.dataset.lineId] = { line_id: parseInt(input.dataset.lineId, 10), product_id: parseInt(input.dataset.productId, 10), set_qty: qty };
    clearTimeout(timer);
    timer = setTimeout(send, 250);
  }

  function call(params) {
    return fetch('/shop/cart/update_json', {
      method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ jsonrpc: '2.0', method: 'call', params: params })
    }).then(function (r) { return r.json(); }).then(function (r) {
      if (r.error) { throw new Error('refused'); }
      return r.result;
    });
  }

  // One change at a time, always with the latest number
  function send() {
    clearTimeout(timer);
    if (sending) { return; }
    var id = Object.keys(waiting)[0];
    if (!id) {
      if (goTo) { window.location.href = goTo; }
      return;
    }
    sending = waiting[id];
    delete waiting[id];
    call(sending).then(function (data) {
      sending = null;
      if (Object.keys(waiting).length) { return send(); }
      if (!data.cart_quantity) { count(0); window.location.href = '/shop/cart'; return; }
      settle(data);
      // The shopper has to see a warning before leaving the bag
      if (data.warning) { goTo = null; }
      send();
    }).catch(function () {
      // Not saved: back to what the shop has
      sending = null;
      waiting = {};
      goTo = null;
      all(table + ' input.js_quantity').forEach(function (input) { show(input, known(input)); });
      if (window.o_arafa_say) { window.o_arafa_say('Your bag could not be updated. Please try again.'); }
    });
  }

  // The shop's own numbers replace ours, in place, so nothing blinks
  function settle(data) {
    var fresh = document.createElement('div');
    fresh.innerHTML = data['website_sale.cart_lines'];
    var side = document.createElement('div');
    side.innerHTML = data['website_sale.short_cart_summary'];
    function ids(root) { return all(table + ' input.js_quantity', root).map(function (i) { return i.dataset.lineId; }).join(); }
    var totals = all('.js_cart_summary #cart_total');
    var newTotals = side.querySelector('#cart_total');
    var simple = !data.warning;
    if (ids(fresh) !== ids(document)) { simple = false; }
    if (fresh.querySelector('.alert, .fa-warning') || document.querySelector('#data_warning, .js_cart_lines .fa-warning')) { simple = false; }
    if (!totals.length || !newTotals) { simple = false; }
    if (simple) {
      all(table + ' input.js_quantity', fresh).forEach(function (input) {
        var here = field(input.dataset.lineId);
        here.defaultValue = input.defaultValue;
        here.value = input.defaultValue;
        delete here.dataset.shown;
        if (input.dataset.max) { here.dataset.max = input.dataset.max; }
        var a = here.closest('tr').querySelector('.td-price'), b = input.closest('tr').querySelector('.td-price');
        if (a.innerHTML !== b.innerHTML) { a.innerHTML = b.innerHTML; }
      });
      totals.forEach(function (el) { if (el.innerHTML !== newTotals.innerHTML) { el.innerHTML = newTotals.innerHTML; } });
      count(data.cart_quantity);
    } else {
      all('#data_warning').forEach(function (el) { el.remove(); });
      utils.updateCartNavBar(data);
      utils.showWarning(data.warning);
      if (data.warning) {
        var note = document.querySelector('#data_warning');
        if (note) { note.scrollIntoView({ block: 'center', behavior: 'smooth' }); }
      }
    }
    core.bus.trigger('cart_amount_changed', data.amount, data.minor_amount);
  }

  function stop(ev) { ev.preventDefault(); ev.stopPropagation(); }

  // Caught before Odoo's own handlers, so a tap is never counted twice
  document.addEventListener('click', function (ev) {
    if (!ev.target.closest) { return; }
    var step = ev.target.closest(table + ' a.js_add_cart_json, ' + table + ' a.js_delete_product');
    if (step) {
      var input = step.closest('tr').querySelector('input.js_quantity[data-line-id]');
      if (!input) { return; }
      stop(ev);
      if (step.classList.contains('js_delete_product')) { want(input, 0); return; }
      var now = parseInt(input.value, 10) || 0;
      if (step.querySelector('.fa-minus')) {
        if (now) { want(input, now - 1); }
        return;
      }
      var max = Math.floor(parseFloat(input.dataset.max));
      if (Math.max(max, now) === now) {
        if (window.o_arafa_say) { window.o_arafa_say(max ? 'Only ' + max + ' available.' : 'No more available.'); }
        return;
      }
      want(input, now + 1);
      return;
    }
    // Leaving for the checkout waits for the last change to be saved
    var link = ev.target.closest('a[href*="/shop/checkout"]');
    if (!link) { return; }
    if (!sending) { if (!Object.keys(waiting).length) { return; } }
    stop(ev);
    goTo = link.href;
    send();
  }, true);
  document.addEventListener('change', function (ev) {
    if (!ev.target.matches(table + ' input.js_quantity[data-line-id]')) { return; }
    ev.stopPropagation();
    var typed = parseInt(ev.target.value || 0, 10);
    want(ev.target, isNaN(typed) ? 1 : Math.max(0, typed));
  }, true);
  // Any other way out: send what is left
  window.addEventListener('pagehide', function () {
    Object.keys(waiting).forEach(function (id) { call(waiting[id]).catch(function () { return; }); });
    waiting = {};
  });
});
});
