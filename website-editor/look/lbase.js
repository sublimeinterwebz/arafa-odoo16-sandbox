(function () {
  function all(sel) { return Array.prototype.slice.call(document.querySelectorAll(sel)); }
  function make(tag, cls, parent) {
    var el = document.createElement(tag);
    if (cls) { el.className = cls; }
    if (parent) { parent.appendChild(el); }
    return el;
  }
  function setBag(count) {
    all('.my_cart_quantity, .o_arafa_bag span').forEach(function (el) { el.textContent = count; el.classList.remove('d-none'); });
    // Odoo keeps the count here for the next page
    try { sessionStorage.setItem('website_sale_cart_quantity', count); } catch (e) { return; }
  }
  var toast, timer;
  function say(text, bag) {
    if (!toast) {
      toast = make('div', 'o_arafa_toast', document.getElementById('wrapwrap'));
      toast.setAttribute('role', 'status');
      make('span', '', toast);
      var link = make('a', '', toast);
      link.href = '/shop/cart';
      link.textContent = 'View bag';
    }
    toast.querySelector('span').textContent = text;
    toast.querySelector('a').hidden = !bag;
    toast.hidden = false;
    clearTimeout(timer);
    timer = setTimeout(function () { toast.hidden = true; }, 6000);
  }
  // Adds variants one after the other. Resolves with the shop's stock warnings, if any.
  function add(ids) {
    var notes = [];
    return ids.reduce(function (before, id) {
      return before.then(function () {
        return fetch('/shop/cart/update_json', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ jsonrpc: '2.0', method: 'call', params: { product_id: Number(id), add_qty: 1, display: false } })
        }).then(function (r) { return r.json(); }).then(function (data) {
          var res = data.result;
          if (!res) { throw new Error('cart'); }
          if (res.cart_quantity === undefined) { throw new Error('cart'); }
          setBag(res.cart_quantity);
          if (res.warning) { notes.push(res.warning); }
        });
      });
    }, Promise.resolve()).then(function () { return notes.join(' '); });
  }
  function failed() { say('Could not add this. Please try again.', false); }

  document.addEventListener('click', function (ev) {
    // Colour squares on a card: show that colour, and link to it
    var sw = ev.target.closest('.o_arafa_sw');
    if (sw) {
      var card = sw.closest('.o_arafa_card'), plus = card.querySelector('.o_arafa_plus');
      card.querySelectorAll('.o_arafa_sw').forEach(function (s) { s.setAttribute('aria-pressed', s === sw ? 'true' : 'false'); });
      if (sw.dataset.img) { card.querySelector('.o_arafa_card_media img').src = sw.dataset.img; }
      card.querySelectorAll('a[data-go]').forEach(function (a) { a.href = sw.dataset.url; });
      if (plus) { plus.dataset.variant = sw.dataset.variant || ''; plus.dataset.url = sw.dataset.url; }
      return;
    }
    // + adds the item, or opens the product when there is still something to choose
    var btn = ev.target.closest('.o_arafa_plus');
    if (btn) {
      if (!btn.dataset.variant) { window.location.href = btn.dataset.url; return; }
      btn.disabled = true;
      add([btn.dataset.variant]).then(function (note) {
        say(note || (btn.dataset.name + ' added'), true);
        var icon = btn.querySelector('i');
        btn.classList.add('o_done');
        icon.className = 'fa fa-check';
        setTimeout(function () { btn.classList.remove('o_done'); icon.className = 'fa fa-plus'; }, 1800);
      }).catch(failed).then(function () { btn.disabled = false; });
      return;
    }
    // Frequently bought together
    var buy = ev.target.closest('.o_arafa_fbt_add');
    if (buy) {
      var ids = all('.o_arafa_fbt input:checked').map(function (i) { return i.value; });
      if (!ids.length) { return; }
      buy.disabled = true;
      add(ids).then(function (note) { say(note || (ids.length === 1 ? '1 item added' : ids.length + ' items added'), true); })
        .catch(failed).then(function () { buy.disabled = false; });
    }
  });

  function init() {
    // Header: search and bag, always in reach
    var toggler = document.querySelector('#top .navbar-toggler');
    if (!toggler) { return; }
    if (document.querySelector('.o_arafa_tools')) { return; }
    var qty = document.querySelector('#top .my_cart_quantity');
    var tools = make('div', 'o_arafa_tools');
    var find = make('button', 'o_arafa_find', tools);
    find.type = 'button';
    find.setAttribute('aria-label', 'Search');
    find.setAttribute('aria-expanded', 'false');
    make('i', 'fa fa-search', find);
    var bag = make('a', 'o_arafa_bag', tools);
    bag.href = '/shop/cart';
    make('i', 'fa fa-shopping-bag', bag);
    var n = make('span', '', bag);
    function count() { n.textContent = qty ? (qty.textContent.trim() || '0') : '0'; }
    count();
    toggler.parentNode.insertBefore(tools, toggler);
    if (qty) { new MutationObserver(count).observe(qty, { childList: true, characterData: true, subtree: true }); }
    var form = make('form', 'o_arafa_search', toggler.closest('nav').parentNode);
    form.action = '/shop';
    form.hidden = true;
    var input = make('input', 'form-control', form);
    input.type = 'search';
    input.name = 'search';
    input.placeholder = 'Search products';
    input.setAttribute('aria-label', 'Search products');
    var go = make('button', 'btn btn-primary', form);
    go.textContent = 'Search';
    find.addEventListener('click', function () {
      form.hidden = !form.hidden;
      find.setAttribute('aria-expanded', form.hidden ? 'false' : 'true');
      if (!form.hidden) { input.focus(); }
    });
  }
  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', init); } else { init(); }
})();
