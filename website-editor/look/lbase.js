(function () {
  // The site view and a page must never both start this
  if (window.o_arafa_glide) { return; }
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
  window.o_arafa_say = say;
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

  // A highlight that slides to the chosen item of a row. Returns its move function.
  window.o_arafa_glide = function (row, items, chosen, line) {
    var pill = make('span', 'o_arafa_glide', row);
    pill.setAttribute('aria-hidden', 'true');
    row.classList.add('o_arafa_glides');
    function current() {
      return items.filter(function (i) { return ['true', 'page'].indexOf(i.getAttribute(chosen)) !== -1; })[0];
    }
    function place() {
      var el = current();
      if (!el) { return; }
      var h = line ? 2 : el.offsetHeight;
      pill.style.width = el.offsetWidth + 'px';
      pill.style.height = h + 'px';
      pill.style.transform = 'translate(' + el.offsetLeft + 'px,' + (el.offsetTop + el.offsetHeight - h) + 'px)';
    }
    function centre(el, behavior) {
      row.scrollTo({ left: el.offsetLeft - (row.clientWidth - el.offsetWidth) / 2, behavior: behavior });
    }
    function settle() {
      // Resizing or late fonts: follow at once, without sliding
      pill.classList.remove('o_arafa_glide_on');
      place();
    }
    settle();
    // The page opens with the chosen item in view
    if (current()) { centre(current(), 'instant'); }
    if (window.ResizeObserver) {
      var sizes = new ResizeObserver(settle);
      items.forEach(function (i) { sizes.observe(i); });
    }
    return function (el) {
      pill.classList.add('o_arafa_glide_on');
      place();
      centre(el, 'smooth');
    };
  };

  // ---- The small celebration when something lands in the bag --------------
  function calm() { return window.matchMedia('(prefers-reduced-motion: reduce)').matches ? true : !document.body.animate; }
  // A few small specks fly out from the edge of the button
  function burst(el) {
    var at = el.getBoundingClientRect(), box = make('div', 'o_arafa_burst', document.body);
    box.setAttribute('aria-hidden', 'true');
    Array.from({ length: 14 }, function (x, i) {
      var turn = (i + Math.random() * 0.6) / 14 * 2 * Math.PI, far = 22 + Math.random() * 22;
      var dx = Math.cos(turn), dy = Math.sin(turn), bit = make('i', '', box);
      var left = at.left + at.width / 2 + dx * Math.min(64, at.width * 0.45), top = at.top + at.height / 2 + dy * at.height * 0.45;
      function spot(way, drop, size) { return 'translate(' + (left + dx * way) + 'px, ' + (top + dy * way + drop) + 'px) rotate(' + turn + 'rad) scale(' + size + ')'; }
      bit.animate([
        { transform: spot(0, 0, 0.4), opacity: 1 },
        { transform: spot(far * 0.85, 0, 1), opacity: 1, offset: 0.45 },
        { transform: spot(far, 8, 0.2), opacity: 0 }
      ], { duration: 560 + Math.random() * 180, easing: 'cubic-bezier(.15, .7, .4, 1)', fill: 'both' });
    });
    setTimeout(function () { box.remove(); }, 800);
  }
  function bounceBag() {
    all('.o_arafa_bag').forEach(function (bag) {
      bag.querySelector('span').animate({ transform: ['scale(1)', 'scale(1.5)', 'scale(.88)', 'scale(1.1)', 'scale(1)'] }, { duration: 620, delay: 120, easing: 'ease-out' });
      bag.querySelector('.fa').animate({ transform: ['none', 'translateY(2px) scale(1.06, .92)', 'translateY(-3px)', 'none'] }, { duration: 460, delay: 120, easing: 'ease-out' });
    });
  }
  // On buttons with words, "Added" with a tick covers them for a moment
  function added(btn) {
    var old = btn.querySelector('.o_arafa_added');
    if (old) { old.remove(); }
    if (getComputedStyle(btn).position === 'static') { btn.style.position = 'relative'; }
    var cover = make('span', 'o_arafa_added', btn);
    cover.setAttribute('aria-hidden', 'true');
    make('i', 'fa fa-check', cover);
    // Small buttons have room for the tick only
    if (Math.sign(btn.offsetWidth - 110) === 1) { make('b', '', cover).textContent = 'Added'; }
    setTimeout(function () { cover.remove(); }, 1800);
    return cover.firstChild;
  }
  // While something is on its way to the bag: a turning circle, and waves from the middle to the sides.
  // Returns what puts the button back; its after() lets a very quick answer wait until the first wave is out.
  window.o_arafa_busy = function (btn) {
    var plus = btn.classList.contains('o_arafa_plus'), home = plus ? btn.querySelector('i') : btn, at = Date.now();
    if (getComputedStyle(home).position === 'static') { home.style.position = 'relative'; }
    var cover = make('span', 'o_arafa_busy', home);
    cover.setAttribute('aria-hidden', 'true');
    btn.setAttribute('aria-busy', 'true');
    [0, 1, 2].forEach(function () { make('b', 'o_wave', cover); });
    make('b', 'o_turn', cover);
    function rest() {
      if (!cover) { return; }
      var gone = cover;
      cover = null;
      btn.removeAttribute('aria-busy');
      // Under "Added" it stays until that has faded in, so the name doesn't flash through
      if (!btn.querySelector('.o_arafa_added')) { gone.classList.add('o_gone'); }
      setTimeout(function () { gone.remove(); }, 260);
    }
    rest.after = function (value) {
      return new Promise(function (go) { setTimeout(function () { go(value); }, Math.max(0, 850 - (Date.now() - at))); });
    };
    return rest;
  };
  function cheer(btn, tick) {
    if (calm()) { return; }
    tick.animate({ transform: ['scale(.3)', 'scale(1.25)', 'scale(.94)', 'scale(1)'] }, { duration: 480, easing: 'ease-out' });
    burst(tick.closest('.o_arafa_plus') ? tick : btn);
    bounceBag();
  }
  window.o_arafa_added = function (btn) { cheer(btn, added(btn)); };

  // The + on a card, once the item is in the bag
  function done(btn) {
    var icon = btn.querySelector('i');
    btn.classList.add('o_done');
    icon.className = 'fa fa-check';
    cheer(btn, icon);
    setTimeout(function () { btn.classList.remove('o_done'); icon.className = 'fa fa-plus'; }, 1800);
  }

  // Picker for cards with something left to choose: a sheet on phones, over the card on wide screens
  var sheet;
  function closePicker(back) {
    if (!sheet) { return; }
    sheet.root.remove();
    if (back) { sheet.btn.focus(); }
    sheet = null;
  }
  function openPicker(btn) {
    closePicker();
    var data = JSON.parse(btn.dataset.pick), card = btn.closest('.o_arafa_card');
    var wide = window.matchMedia('(min-width: 900px)').matches;
    var root = make('div', 'o_arafa_pick ' + (wide ? 'o_over' : 'o_sheet'), wide ? card : document.getElementById('wrapwrap'));
    var box = make('div', 'o_arafa_pick_box', root);
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-label', 'Choose options for ' + btn.dataset.name);
    var head = make('div', 'o_arafa_pick_head', box);
    make('b', '', head).textContent = btn.dataset.name;
    var x = make('button', 'o_arafa_pick_x', head);
    x.type = 'button';
    x.setAttribute('aria-label', 'Close');
    make('i', 'fa fa-times', x);
    var groups = make('div', 'o_arafa_pick_groups', box);
    var foot = make('div', 'o_arafa_pick_foot', box);
    var price = make('span', 'o_arafa_pick_price', foot);
    price.setAttribute('aria-live', 'polite');
    var go = make('button', 'btn btn-primary', foot);
    go.type = 'button';
    go.textContent = 'Add to bag';
    sheet = { root: root, btn: btn };

    // Start on the colour chosen on the card, or on the first item in stock
    var pressed = card.querySelector('.o_arafa_sw[aria-pressed="true"]');
    var want = pressed ? Number(pressed.dataset.value) : 0;
    var stock = data.variants.filter(function (v) { return v[2]; });
    var now = stock.filter(function (v) { return v[1].indexOf(want) !== -1; })[0] || stock[0];
    // The variant for a tapped value, keeping the other choices where possible
    function match(value) {
      var others = now[1].filter(function (id) { return value.group.indexOf(id) === -1; });
      var fits = data.variants.filter(function (v) { return v[1].indexOf(value.id) !== -1; });
      function score(v) {
        return (v[2] ? 1 : 0) + 2 * others.filter(function (id) { return v[1].indexOf(id) !== -1; }).length;
      }
      return fits.sort(function (a, b) { return score(b) - score(a); })[0];
    }
    // Colours known only by a number or code show no name
    function bare(g, o) { return g.code || /^\d+$/.test(o[1].trim()); }
    var values = [], names = [];
    data.groups.forEach(function (g) {
      var label = make('p', 'o_arafa_label', groups);
      label.appendChild(document.createTextNode(g.label));
      var chosen = make('span', '', label), row = make('div', 'o_arafa_pick_row', groups);
      row.setAttribute('role', 'group');
      row.setAttribute('aria-label', g.label);
      var ids = g.options.map(function (o) { return o[0]; });
      names.push(function () {
        var o = g.options.filter(function (i) { return now[1].indexOf(i[0]) !== -1; })[0];
        chosen.textContent = g.colour ? (o ? (bare(g, o) ? '' : o[1]) : '') : '';
      });
      g.options.forEach(function (o) {
        var b = make('button', (g.colour ? 'o_colour' : '') + (g.photo ? ' o_photo' : ''), row);
        b.type = 'button';
        if (g.colour) {
          b.setAttribute('aria-label', o[1]);
          b.title = bare(g, o) ? '' : o[1];
          if (o[2]) { b.style.backgroundColor = o[2]; } else if (o[3]) { b.style.backgroundImage = 'url(' + o[3] + ')'; } else { b.classList.add('o_nophoto'); b.title = 'Photo coming soon'; }
        } else { b.textContent = o[1]; }
        values.push({ el: b, id: o[0], group: ids, photo: g.photo });
      });
    });
    function draw() {
      names.forEach(function (f) { f(); });
      var design = values.filter(function (v) { return v.photo ? now[1].indexOf(v.id) !== -1 : false; })[0];
      values.forEach(function (v) {
        v.el.setAttribute('aria-pressed', now[1].indexOf(v.id) !== -1 ? 'true' : 'false');
        var m = match(v);
        v.el.classList.toggle('o_out', m ? !m[2] : true);
        // With photo designs, only the sizes this design is made in
        if (design) { if (!v.photo) { v.el.hidden = !data.variants.some(function (i) { return i[1].indexOf(design.id) !== -1 ? i[1].indexOf(v.id) !== -1 : false; }); } }
      });
      go.disabled = !now[2];
      go.textContent = now[2] ? 'Add to bag' : 'Sold out';
      price.classList.add('o_busy');
      var asked = now[0];
      fetch('/sale/get_combination_info_website', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ jsonrpc: '2.0', method: 'call', params: { product_template_id: data.product, product_id: asked, combination: now[1].filter(function (id) { return Math.sign(id) === 1; }), add_qty: 1, pricelist_id: false, context: { website_sale_no_images: true } } })
      }).then(function (r) { return r.json(); }).then(function (r) {
        if (asked !== now[0]) { return; }
        var shown = card.querySelector('.o_arafa_price b span');
        var unit = shown.textContent.replace(/[\d.,]+/, '#');
        price.textContent = unit.replace('#', r.result.price.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })) + (data.unit ? ' / ' + data.unit : '');
        price.classList.remove('o_busy');
      }).catch(function () { price.textContent = ''; });
    }
    values.forEach(function (v) {
      v.el.addEventListener('click', function () { now = match(v) || now; draw(); });
    });
    go.addEventListener('click', function () {
      go.disabled = true;
      var rest = window.o_arafa_busy(go);
      add([now[0]]).then(rest.after).then(function (note) {
        say(note || (btn.dataset.name + ' added'), true);
        closePicker(true);
        if (!note) { done(btn); }
      }).catch(function () { rest(); go.disabled = false; failed(); });
    });
    x.addEventListener('click', function () { closePicker(true); });
    root.addEventListener('click', function (ev) { if (ev.target === root) { closePicker(true); } });
    draw();
    x.focus({ preventScroll: true });
  }
  document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') { closePicker(true); } });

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
    // + adds the item, asking first when there is still something to choose
    var btn = ev.target.closest('.o_arafa_plus');
    if (btn) {
      if (!btn.dataset.variant) {
        if (btn.dataset.pick) { openPicker(btn); } else { window.location.href = btn.dataset.url; }
        return;
      }
      btn.disabled = true;
      var rest = window.o_arafa_busy(btn);
      add([btn.dataset.variant]).then(rest.after).then(function (note) {
        say(note || (btn.dataset.name + ' added'), true);
        if (!note) { done(btn); }
      }).catch(failed).then(function () { rest(); btn.disabled = false; });
      return;
    }
    // Frequently bought together
    var buy = ev.target.closest('.o_arafa_fbt_add');
    if (buy) {
      var ids = all('.o_arafa_fbt input:checked').map(function (i) { return i.value; });
      if (!ids.length) { return; }
      buy.disabled = true;
      var rested = window.o_arafa_busy(buy);
      add(ids).then(rested.after).then(function (note) { say(note || (ids.length === 1 ? '1 item added' : ids.length + ' items added'), true); if (!note) { window.o_arafa_added(buy); } })
        .catch(failed).then(function () { rested(); buy.disabled = false; });
    }
  });

  function init() {
    // A title band without a title (only a stock photo) is not shown
    if (!document.body.classList.contains('editor_enable')) {
      all('#wrap section.s_title').forEach(function (s) { if (!s.textContent.replace(/[\s\u200b]/g, '')) { s.hidden = true; } });
    }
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
    // Odoo's own button on a product page. The shop has said yes once Odoo adds its flying photo to the
    // page; Odoo raises the count only when that photo has landed, more than a second later.
    var asked = null;
    document.addEventListener('click', function (ev) {
      var btn = ev.target.closest ? ev.target.closest('#add_to_cart') : null;
      if (!btn) { return; }
      if (asked) { if (asked.rest) { asked.rest(); } }
      asked = { btn: btn, at: Date.now(), had: Number(n.textContent) || 0, rest: window.o_arafa_busy(btn) };
      watch(asked);
    }, true);
    // Odoo may also ask something first, or say no: then the button goes back to normal
    function watch(ask) {
      setTimeout(function () {
        if (ask !== asked) { return; }
        var open = document.querySelector('.modal.show'), late = Math.sign(Date.now() - ask.at - 15000) === 1;
        var works = Math.sign(1500 - (Date.now() - ask.at)) === 1 ? true : ask.btn.matches('.o_website_btn_loading, .pe-none');
        if (late) {
          // No answer from the shop: Odoo would keep the button locked for good
          ask.btn.classList.remove('o_website_btn_loading', 'disabled', 'pe-none');
          ask.btn.disabled = false;
          ask.btn.querySelectorAll('.fa-spin').forEach(function (i) { i.remove(); });
        }
        if (open || late || !works) { ask.rest(); return; }
        watch(ask);
      }, 250);
    }
    function count() {
      n.textContent = qty ? (qty.textContent.trim() || '0') : '0';
      bag.setAttribute('aria-label', 'Bag, items: ' + n.textContent);
      landed();
    }
    function landed() {
      if (asked) {
        if (Math.sign(Number(n.textContent) - asked.had) === 1) {
          if (Math.sign(Date.now() - asked.at - 15000) !== 1) { window.o_arafa_added(asked.btn); }
          asked.rest();
          asked = null;
        }
      }
    }
    count();
    toggler.parentNode.insertBefore(tools, toggler);
    if (qty) {
      new MutationObserver(count).observe(qty, { childList: true, characterData: true, subtree: true });
      new MutationObserver(function () {
        if (!asked) { return; }
        if (!document.querySelector('.o_website_sale_animate')) { return; }
        var field = document.querySelector('#product_detail input[name=add_qty]');
        n.textContent = asked.had + (field ? Number(field.value) || 1 : 1);
        landed();
      }).observe(document.body, { childList: true });
    }
    window.o_arafa_search(find);
  }
  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', init); } else { init(); }
})();
