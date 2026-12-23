(function () {
  // The description starts open; shoppers can still fold it
  var body = document.getElementById('collapseEcommDesc');
  var head = document.querySelector('#headingEcommDesc .accordion-button');
  if (body) { body.classList.add('show'); }
  if (head) { head.classList.remove('collapsed'); head.setAttribute('aria-expanded', 'true'); }
  // Fabric colours that only have a code show a photo of the colour instead. The code stays for screen readers.
  document.querySelectorAll('[data-ar-swatch]').forEach(function (el) {
    var input = document.querySelector('#product_detail input[data-value_id="' + el.dataset.arSwatch + '"]');
    if (!input) { return; }
    var value = input.parentNode.querySelector('.radio_input_value');
    input.closest('.js_attribute_value').classList.add(el.dataset.photo ? 'o_arafa_design' : 'o_arafa_coded');
    if (!el.dataset.src) {
      value.classList.add('o_nophoto');
      input.title = 'Photo coming soon';
      return;
    }
    var img = document.createElement('img');
    img.src = el.dataset.src;
    img.alt = '';
    value.prepend(img);
  });
  // Designs as photos: picking one keeps only the sizes it is made in, and moves to one of them when needed
  var made = document.getElementById('o_arafa_designs');
  if (made) {
    var designs = JSON.parse(made.dataset.designs), combos = JSON.parse(made.dataset.variants);
    var form = document.querySelector('#product_detail .js_add_cart_variants');
    var picks = function () { return Array.prototype.slice.call(form.querySelectorAll('input[data-value_id]')); };
    var idOf = function (i) { return Number(i.dataset.value_id); };
    var isDesign = function (i) { return designs.indexOf(idOf(i)) !== -1; };
    var fit = function (move) {
      var on = picks().filter(function (i) { return i.checked; });
      var design = on.filter(isDesign)[0];
      if (!design) { return; }
      var mine = combos.filter(function (c) { return c[0].indexOf(idOf(design)) !== -1; });
      var others = on.filter(function (i) { return i !== design; });
      var score = function (c) { return others.filter(function (i) { return c[0].indexOf(idOf(i)) !== -1; }).length * 2 + c[1]; };
      var best = mine.slice().sort(function (a, b) { return score(b) - score(a); })[0];
      picks().forEach(function (i) {
        if (isDesign(i)) {
          // Faded only when no size of it is left
          i.closest('.js_attribute_value').classList.toggle('o_out', !combos.some(function (c) { return c[1] ? c[0].indexOf(idOf(i)) !== -1 : false; }));
          return;
        }
        i.closest('.js_attribute_value').classList.toggle('d-none', !mine.some(function (c) { return c[0].indexOf(idOf(i)) !== -1; }));
        if (move) { if (best) { if (best[0].indexOf(idOf(i)) !== -1) { i.checked = true; } } }
      });
    };
    // Designs first: they decide the sizes
    var li = form.querySelector('.o_arafa_design').closest('.variant_attribute');
    li.parentNode.prepend(li);
    li.querySelector('.attribute_name').textContent = 'Design';
    // Before Odoo reads the choice, so it always sees a real one
    form.addEventListener('change', function (ev) { if (ev.target.dataset.value_id) { fit(isDesign(ev.target)); } }, true);
    fit(true);
    window.addEventListener('load', function () { [300, 1500].forEach(function (ms) { setTimeout(function () { fit(false); }, ms); }); });
  }
  // Website names: the heading follows the chosen variant
  var names = document.getElementById('o_arafa_names');
  if (names) {
    var known = JSON.parse(names.dataset.names), h1 = document.querySelector('#product_detail h1');
    var rename = function () {
      var id = document.querySelector('#product_detail input.product_id');
      if (!id || !Number(id.value)) { return; }
      var text = known[id.value] || names.dataset.name;
      [h1, document.querySelector('.o_arafa_crumb .o_arafa_wname')].forEach(function (el) { if (el.textContent !== text) { el.textContent = text; } });
    };
    // Only when variants of this page differ in name; designs shown separately have one name each
    var tries = 0;
    (function hook() {
      if (window.jQuery) { window.jQuery(document).on('change', '#product_detail input.product_id', rename); return; }
      tries += 1;
      if (tries !== 150) { setTimeout(hook, 200); }
    })();
  }
  // Sizes that another code with the same website name comes in, placed among the sizes of this one
  document.querySelectorAll('.o_arafa_same').forEach(function (link) {
    var order = JSON.parse(link.dataset.order), at = order.indexOf(Number(link.dataset.value));
    var rows = Array.prototype.slice.call(document.querySelectorAll('#product_detail .js_attribute_value')).filter(function (li) {
      var i = li.querySelector('input[data-value_id]');
      return i ? order.indexOf(Number(i.dataset.value_id)) !== -1 : false;
    });
    if (!rows.length) { return; }
    var li = document.createElement('li'), url = link.href;
    li.className = rows[0].className + ' o_arafa_other';
    link.className = 'o_arafa_size';
    li.dataset.at = at;
    li.appendChild(link);
    var next = Array.prototype.slice.call(rows[0].parentNode.children).filter(function (el) {
      var i = el.querySelector('input[data-value_id]');
      return Math.max(i ? order.indexOf(Number(i.dataset.value_id)) : Number(el.dataset.at), at) !== at;
    })[0] || null;
    rows[0].parentNode.insertBefore(li, next);
    // Back still leads to the page before this carpet
    link.addEventListener('click', function (ev) {
      if (ev.metaKey || ev.ctrlKey || ev.shiftKey) { return; }
      ev.preventDefault();
      location.replace(url);
    });
  });
  // One name in several shades: photos to choose from, each opens that shade, in the same size when it can be bought
  var shades = document.getElementById('o_arafa_shades'), options = document.querySelector('#product_detail .js_add_cart_variants');
  if (shades ? options : false) {
    var all = JSON.parse(shades.dataset.variants), done = [];
    var row = document.createElement('li'), title = document.createElement('strong'), picked = document.createElement('span'), list = document.createElement('ul');
    row.className = 'variant_attribute o_arafa_shades';
    title.className = 'attribute_name';
    title.textContent = 'Shade';
    picked.className = 'o_arafa_chosen';
    picked.textContent = shades.dataset.shade;
    title.appendChild(picked);
    list.className = 'list-inline o_wsale_product_attribute';
    all.forEach(function (v) {
      if (done.indexOf(v[0]) !== -1) { return; }
      done.push(v[0]);
      var item = document.createElement('li'), a = document.createElement('a'), img = document.createElement('img');
      a.href = v[2];
      a.title = v[0];
      a.setAttribute('aria-label', v[0]);
      if (v[0] === shades.dataset.shade) { a.setAttribute('aria-current', 'true'); }
      img.src = v[1];
      img.alt = '';
      a.appendChild(img);
      a.addEventListener('click', function (ev) {
        if (ev.metaKey || ev.ctrlKey || ev.shiftKey) { return; }
        ev.preventDefault();
        if (v[0] === shades.dataset.shade) { return; }
        var on = Array.prototype.slice.call(options.querySelectorAll('input:checked')).map(function (i) { return Number(i.dataset.value_id); });
        var score = function (o) { return o[4] * 2 + (o[3].some(function (id) { return on.indexOf(id) !== -1; }) ? 1 : 0); };
        location.replace(all.filter(function (o) { return o[0] === v[0]; }).sort(function (x, y) { return score(y) - score(x); })[0][2]);
      });
      item.appendChild(a);
      list.appendChild(item);
    });
    row.appendChild(title);
    row.appendChild(list);
    options.prepend(row);
  }
  // Photo counter, kept right when a new colour brings new photos
  var photos = document.querySelector('.o_wsale_product_images');
  function count(at) {
    var outer = photos.querySelector('.o_carousel_product_outer');
    if (!outer) { return; }
    var items = Array.prototype.slice.call(outer.querySelectorAll('.carousel-item'));
    var tag = outer.querySelector('.o_arafa_count');
    if (Math.min(items.length, 2) !== 2) { return; }
    if (!tag) { tag = document.createElement('span'); tag.className = 'o_arafa_count'; outer.appendChild(tag); }
    var active = items.findIndex(function (i) { return i.classList.contains('active'); });
    var text = ((at === undefined ? Math.max(active, 0) : at) + 1) + ' / ' + items.length;
    if (tag.textContent !== text) { tag.textContent = text; }
  }
  if (photos) {
    count();
    document.addEventListener('slide.bs.carousel', function (ev) { if (photos.contains(ev.target)) { count(ev.to); } });
    new MutationObserver(function () { if (!photos.querySelector('.o_arafa_count')) { count(); } }).observe(photos, { childList: true, subtree: true });
  }
  // Colour squares: name the chosen one next to the heading
  document.querySelectorAll('#product_detail .variant_attribute').forEach(function (li) {
    if (!li.querySelector('.css_attribute_color')) { return; }
    var name = document.createElement('span');
    name.className = 'o_arafa_chosen';
    function show() {
      var input = li.querySelector('input:checked');
      // A bare number says nothing about the colour
      name.textContent = input ? input.dataset.value_name.trim().replace(/^\d+$/, '') : '';
    }
    li.querySelector('.attribute_name').appendChild(name);
    li.addEventListener('change', show);
    show();
  });
  // Delivery and returns lines, one row each with an icon
  var terms = document.querySelector('#o_product_terms_and_share p');
  if (terms) {
    var lines = terms.innerText.split('\n').map(function (t) { return t.trim(); }).filter(Boolean);
    terms.textContent = '';
    lines.forEach(function (text) {
      var row = document.createElement('span'), icon = document.createElement('i'), body = document.createElement('span');
      row.className = 'o_arafa_note';
      icon.className = 'fa ' + (/ship|deliver.*day|شحن/i.test(text) ? 'fa-truck' : /guarantee|ضمان/i.test(text) ? 'fa-shield' : 'fa-check');
      body.textContent = text;
      row.appendChild(icon);
      row.appendChild(body);
      terms.appendChild(row);
    });
  }
  // Frequently Bought Together: running total of the ticked items
  var fbt = document.querySelector('.o_arafa_fbt');
  if (fbt) {
    var total = fbt.querySelector('.o_arafa_fbt_total .oe_currency_value') || fbt.querySelector('.o_arafa_fbt_total');
    var sum = function () {
      var on = Array.prototype.slice.call(fbt.querySelectorAll('input:checked'));
      var value = on.reduce(function (t, i) { return t + Number(i.dataset.price); }, 0);
      total.textContent = value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
      fbt.querySelector('.o_arafa_fbt_count').textContent = on.length;
      fbt.querySelector('.o_arafa_fbt_n').textContent = on.length;
      fbt.querySelector('.o_arafa_fbt_add').disabled = !on.length;
    };
    fbt.addEventListener('change', sum);
    sum();
  }
})();
