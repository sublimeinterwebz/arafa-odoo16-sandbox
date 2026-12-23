// Search: a panel that slides down from the top. It opens with popular searches and best sellers,
// and shows categories and products while typing. Everything comes from one list, /search-list
// (view look_search), fetched when the search is first opened, so typing is never waiting for the server.
(function () {
  if (window.o_arafa_search) { return; }
  var KEPT = 'o_arafa_search_list', MINUTES = 10, DURATION = 380;
  // Words customers use for things the shop calls something else
  var ALSO = {
    tablecloth: 'table cloth', rug: 'carpet', quilt: 'duvet', comforter: 'duvet', blanket: 'throw', bedding: 'bed', bedsheet: 'bed',
    sheet: 'bed', towel: 'bath', bathroom: 'bath', bedroom: 'bed', kitchen: 'cook', cup: 'mug', flask: 'thermos', curtain: 'fabric',
    drape: 'fabric', sofa: 'fabric', cushion: 'fabric', upholstery: 'fabric', grey: 'gray', gray: 'grey'
  };
  var panel, input, clear, body, shade, opener, wrap, list = null, asked = null, isOpen = false, timer, wait;

  function over(a, b) { return Math.sign(a - b) === 1; }
  function make(tag, cls, parent, text) {
    var el = document.createElement(tag);
    if (cls) { el.className = cls; }
    if (text) { el.textContent = text; }
    if (parent) { parent.appendChild(el); }
    return el;
  }
  function button(cls, parent, text, run) {
    var el = make('button', cls, parent, text);
    el.type = 'button';
    el.addEventListener('click', run);
    return el;
  }

  // ---- The list ---------------------------------------------------------
  // "Duvet Covers" becomes duvet, cover
  function words(text) {
    return text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f\u200b-\u202e]/g, '').split(/[^\p{L}\p{N}]+/u).filter(Boolean).map(function (w) {
      if (/^.{3,}ies$/.test(w)) { return w.slice(0, -3) + 'y'; }
      if (/(ch|sh|ss|x)es$/.test(w)) { return w.slice(0, -2); }
      return /^.{2,}[^s]s$/.test(w) ? w.slice(0, -1) : w;
    });
  }
  function prepare(data) {
    var names = {};
    data.categories.forEach(function (c) {
      names[c.id] = words(c.name);
      c.words = names[c.id];
      c.used = data.products.some(function (p) { return p.categories.includes(c.id); });
      // A parent's only sub-category goes by the parent's name
      if (c.parent) { if (data.categories.filter(function (o) { return o.parent === c.parent; }).length === 1) { c.used = false; } }
    });
    data.products.forEach(function (p) {
      p.words = words(p.name);
      p.others = words(p.more);
      p.places = p.categories.reduce(function (all, id) { return all.concat(names[id] || []); }, []);
    });
    return data;
  }
  function load() {
    if (list) { return Promise.resolve(list); }
    if (asked) { return asked; }
    var key = KEPT + document.documentElement.lang, kept = null;
    try { kept = JSON.parse(sessionStorage.getItem(key)); } catch (e) { kept = null; }
    if (kept) { if (over(MINUTES * 60000, Date.now() - kept.at)) { list = prepare(kept.data); return Promise.resolve(list); } }
    asked = fetch('/search-list', { credentials: 'same-origin' }).then(function (r) {
      if (!r.ok) { throw new Error('search'); }
      return r.text();
    }).then(function (html) {
      var data = JSON.parse(new DOMParser().parseFromString(html, 'text/html').getElementById('o_arafa_list').textContent);
      try { sessionStorage.setItem(key, JSON.stringify({ at: Date.now(), data: data })); } catch (e) { kept = null; }
      list = prepare(data);
      return list;
    });
    asked.catch(function () { asked = null; });
    return asked;
  }

  // ---- Matching ---------------------------------------------------------
  // How many letters apart two words are
  function apart(a, b) {
    var row = Array.from({ length: b.length + 1 }, function (x, i) { return i; });
    a.split('').forEach(function (ch, i) {
      var before = row[0];
      row[0] = i + 1;
      b.split('').forEach(function (other, j) {
        var was = row[j + 1];
        row[j + 1] = Math.min(was + 1, row[j] + 1, before + (ch === other ? 0 : 1));
        before = was;
      });
    });
    return row[b.length];
  }
  function near(word, token) {
    var room = over(token.length, 5) ? 2 : over(token.length, 3) ? 1 : 0;
    if (!room) { return false; }
    return !over(Math.min(apart(word, token), apart(word.slice(0, token.length), token)), room);
  }
  function hit(all, token, loose) {
    return all.some(function (w) { return w.startsWith(token) ? true : loose ? near(w, token) : false; });
  }
  function points(p, token, loose) {
    if (p.words.includes(token)) { return 12; }
    if (hit(p.words, token, loose)) { return 10; }
    if (hit(p.others, token, loose)) { return 5; }
    if (hit(p.places, token, loose)) { return 3; }
    return over(token.length, 2) ? (p.name.toLowerCase().includes(token) ? 2 : 0) : 0;
  }
  function score(tokens, rate) {
    var sum = 0;
    var all = tokens.every(function (token) {
      var best = rate(token);
      if (!best) {
        if (Object.prototype.hasOwnProperty.call(ALSO, token)) {
          var parts = ALSO[token].split(' ').map(rate);
          best = parts.every(Boolean) ? Math.min.apply(null, parts) : 0;
        }
      }
      sum += best;
      return best;
    });
    return all ? sum : 0;
  }
  function find(text) {
    var tokens = words(text), loose = false;
    function products() {
      return list.products.map(function (p, i) {
        return { p: p, at: i, score: score(tokens, function (t) { return points(p, t, loose); }) };
      }).filter(function (r) { return r.score; }).sort(function (a, b) {
        return (b.p.stock - a.p.stock) || (b.score - a.score) || (a.at - b.at);
      }).map(function (r) { return r.p; });
    }
    var found = tokens.length ? products() : [];
    if (!found.length) { loose = true; found = tokens.length ? products() : []; }
    var categories = list.categories.filter(function (c) {
      return c.used ? score(tokens, function (t) { return hit(c.words, t, loose) ? 1 : 0; }) : false;
    });
    return { products: found, categories: categories.slice(0, 4), loose: loose };
  }

  // ---- Drawing ----------------------------------------------------------
  function price(value) {
    return value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' ' + list.currency;
  }
  function tile(p, parent) {
    var a = make('a', 'o_tile', parent);
    a.href = p.url;
    var img = make('img', '', make('span', 'o_pic', a));
    img.src = p.img;
    img.alt = '';
    img.loading = 'lazy';
    // The design on its own line: at the end of a long name it would be cut off
    var cut = p.name.indexOf(' - ');
    make('b', '', a, cut === -1 ? p.name : p.name.slice(0, cut));
    if (cut !== -1) { make('small', '', a, p.name.slice(cut + 3)); }
    var row = make('span', 'o_price', a);
    make('strong', '', row, price(p.price) + (p.unit ? ' / ' + p.unit : ''));
    if (p.old) { make('del', '', row, price(p.old)); }
    if (!p.stock) { make('em', '', row, 'Sold out'); }
  }
  function pills(title, items, draw) {
    if (!items.length) { return; }
    make('h2', '', body, title);
    var row = make('div', 'o_pills', body);
    items.forEach(function (item) { draw(item, row); });
  }
  function category(c, row) { make('a', '', row, c.name).href = c.url; }
  function best() {
    var seen = [];
    var items = list.products.filter(function (p) {
      if (!p.best) { return false; }
      if (!p.stock) { return false; }
      if (seen.includes(p.product)) { return false; }
      seen.push(p.product);
      return true;
    }).slice(0, 10);
    if (!items.length) { return; }
    make('h2', '', body, 'Best sellers');
    var row = make('div', 'o_row', body);
    items.forEach(function (p) { tile(p, row); });
  }
  function start() {
    pills('Popular searches', list.popular.filter(function (word) {
      return find(word).products.some(function (p) { return p.stock; });
    }), function (word, row) {
      button('', row, word, function () { input.value = word; input.blur(); draw(); });
    });
    best();
  }
  function results(text, full) {
    var found = find(text), count = found.products.length;
    if (!count) {
      make('p', 'o_note', body, 'Nothing found for “' + text + '”. Try one of these instead.').setAttribute('role', 'status');
      pills('Categories', list.categories.filter(function (c) { return c.parent ? false : c.used; }), category);
      best();
      return;
    }
    if (found.loose) { make('p', 'o_note', body, 'No exact match for “' + text + '”. These come closest.').setAttribute('role', 'status'); }
    pills('Categories', found.categories, category);
    var head = make('h2', '', body, 'Products');
    make('span', '', head, String(count)).setAttribute('role', 'status');
    var grid = make('div', 'o_tiles', body), limit = window.matchMedia('(min-width: 900px)').matches ? 12 : 8;
    found.products.slice(0, full ? count : limit).forEach(function (p) { tile(p, grid); });
    if (!full) {
      if (over(count, limit)) {
        button('o_all', body, 'See all ' + count + ' results', function () {
          var at = body.scrollTop, next = limit;
          input.blur();
          draw(true);
          body.scrollTop = at;
          body.querySelectorAll('.o_tile')[next].focus({ preventScroll: true });
        });
      }
    }
  }
  function draw(full) {
    var text = input.value.trim();
    clear.hidden = !input.value;
    if (!list) { return; }
    body.textContent = '';
    body.scrollTop = 0;
    if (text) { results(text, full === true); } else { start(); }
  }
  function waiting() {
    body.textContent = '';
    var grid = make('div', 'o_tiles o_wait', body);
    grid.setAttribute('aria-label', 'Loading');
    [1, 2, 3, 4].forEach(function () { make('i', '', grid); });
  }

  // ---- Opening and closing ----------------------------------------------
  // On phones the keyboard covers part of the page: the panel ends above it
  function fit() {
    if (window.visualViewport) { panel.style.maxHeight = window.visualViewport.height + 'px'; }
  }
  function open(from) {
    if (document.body.classList.contains('editor_enable')) { return; }
    clearTimeout(timer);
    opener = from;
    isOpen = true;
    fit();
    document.body.classList.add('o_arafa_search_on');
    opener.setAttribute('aria-expanded', 'true');
    // At once, inside the tap: phones only show the keyboard then
    input.focus({ preventScroll: true });
    wrap.inert = true;
    if (list) { draw(); return; }
    waiting();
    load().then(function () { draw(); }).catch(function () {
      body.textContent = '';
      make('p', 'o_note', body, 'Press Enter to search the shop.');
    });
  }
  function close() {
    if (!isOpen) { return; }
    isOpen = false;
    wrap.inert = false;
    input.blur();
    document.body.classList.remove('o_arafa_search_on');
    opener.setAttribute('aria-expanded', 'false');
    opener.focus({ preventScroll: true });
    timer = setTimeout(function () { input.value = ''; clear.hidden = true; body.textContent = ''; }, DURATION);
  }
  function build() {
    wrap = document.getElementById('wrapwrap');
    shade = make('div', 'o_arafa_search_shade');
    panel = make('div', 'o_arafa_search');
    panel.setAttribute('role', 'dialog');
    panel.setAttribute('aria-modal', 'true');
    panel.setAttribute('aria-label', 'Search');
    var form = make('form', 'o_bar', panel);
    // Used only when the list can't be fetched
    form.action = '/shop';
    make('i', 'fa fa-search', form).setAttribute('aria-hidden', 'true');
    input = make('input', '', form);
    input.type = 'text';
    input.name = 'search';
    input.placeholder = 'What are you looking for?';
    input.autocomplete = 'off';
    input.setAttribute('aria-label', 'Search products');
    input.setAttribute('enterkeyhint', 'search');
    input.setAttribute('autocapitalize', 'off');
    input.spellcheck = false;
    clear = button('o_clear', form, 'Clear', function () { input.value = ''; draw(); input.focus({ preventScroll: true }); });
    clear.hidden = true;
    button('o_close', form, '', close).setAttribute('aria-label', 'Close search');
    body = make('div', 'o_found', panel);
    wrap.parentNode.insertBefore(shade, wrap.nextSibling);
    wrap.parentNode.insertBefore(panel, shade.nextSibling);
    input.addEventListener('input', function () {
      clear.hidden = !input.value;
      clearTimeout(wait);
      wait = setTimeout(draw, 90);
    });
    form.addEventListener('submit', function (ev) {
      if (!list) { return; }
      ev.preventDefault();
      clearTimeout(wait);
      draw();
      input.blur();
    });
    // Scrolling the results puts the keyboard away
    body.addEventListener('touchmove', function () { input.blur(); }, { passive: true });
    shade.addEventListener('click', close);
    document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') { close(); } });
    if (window.visualViewport) { window.visualViewport.addEventListener('resize', function () { if (isOpen) { fit(); } }); }
  }
  window.o_arafa_search = function (btn) {
    if (!panel) { build(); }
    btn.addEventListener('pointerdown', function () { load().catch(function () { return; }); });
    btn.addEventListener('click', function () { open(btn); });
    // The box on the shop pages opens the panel too. It is replaced whenever the products change, so the page listens.
    function box(ev) { return ev.target.closest ? ev.target.closest('.o_arafa_shop_tools input[name=search]') : null; }
    function show(el) { input.value = el.value; open(el); input.select(); }
    document.addEventListener('pointerdown', function (ev) { if (box(ev)) { load().catch(function () { return; }); } });
    document.addEventListener('click', function (ev) { if (box(ev)) { show(box(ev)); } });
    document.addEventListener('keydown', function (ev) {
      if (!box(ev)) { return; }
      if (ev.key === 'Enter' ? true : ev.key === ' ') { ev.preventDefault(); show(box(ev)); }
    });
  };
})();
