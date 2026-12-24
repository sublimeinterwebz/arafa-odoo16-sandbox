// Search: the header bar grows into a panel, with a small bounce. It opens with popular searches and best sellers,
// and shows categories and products while typing. Everything comes from one list, /search-list
// (view look_search), fetched when the search is first opened, so typing is never waiting for the server.
(function () {
  if (window.o_arafa_search) { return; }
  var KEPT = 'o_arafa_search_list', MINUTES = 10, GROW = 760, SHRINK = 320;
  // Words customers use for things the shop calls something else
  var ALSO = {
    tablecloth: 'table cloth', rug: 'carpet', quilt: 'duvet', comforter: 'duvet', blanket: 'throw', bedding: 'bed', bedsheet: 'bed',
    sheet: 'bed', towel: 'bath', bathroom: 'bath', bedroom: 'bed', kitchen: 'cook', cup: 'mug', flask: 'thermos', curtain: 'fabric',
    drape: 'fabric', sofa: 'fabric', cushion: 'fabric', upholstery: 'fabric', grey: 'gray', gray: 'grey'
  };
  var panel, input, clear, cross, glass, body, shade, moves = [], growing = null, opener, wrap, list = null, asked = null, isOpen = false, timer, wait;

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
    // The placeholder stays until the photo is there
    img.parentNode.classList.add('o_load');
    ['load', 'error'].forEach(function (name) { img.addEventListener(name, function () { img.parentNode.classList.remove('o_load'); }); });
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
  function draw(full, spring) {
    var before = spring ? height() : growing ? height() : 0;
    var text = input.value.trim();
    clear.hidden = !input.value;
    if (!list) { return; }
    body.textContent = '';
    body.scrollTop = 0;
    if (text) { results(text, full === true); } else { start(); }
    if (before) { grow(before); }
    if (spring) { if (!still()) { move(body, { opacity: [0.3, 1] }, { duration: 260, easing: 'ease-out' }); } }
  }
  function waiting() {
    body.textContent = '';
    // The same layout as what is coming, so nothing jumps when it arrives
    var box = make('div', 'o_wait', body), typed = input.value.trim();
    function tiles(cls, count) {
      var row = make('div', cls, box);
      Array.from({ length: count }, function () {
        var t = make('span', 'o_tile', row);
        make('i', 'o_pic', t);
        make('i', 'o_line', t);
        make('i', 'o_line o_short', t);
      });
    }
    make('p', 'o_said', box, 'Loading').setAttribute('role', 'status');
    if (typed) { make('h2', '', box, 'Products'); tiles('o_tiles', 6); return; }
    make('h2', '', box, 'Popular searches');
    var row = make('div', 'o_pills', box);
    [84, 82, 118, 72, 110, 94].forEach(function (width) { make('i', '', row).style.width = width + 'px'; });
    make('h2', '', box, 'Best sellers');
    tiles('o_row', 6);
  }

  // ---- The movement -----------------------------------------------------
  function still() { return window.matchMedia('(prefers-reduced-motion: reduce)').matches ? true : !panel.animate; }
  // A soft spring from 0 to 1: it goes about 8% too far once, then settles
  function spring(t) {
    var damp = 0.63, speed = 11 * t, turn = Math.sqrt(1 - damp * damp);
    return 1 - Math.exp(-damp * speed) * (Math.cos(turn * speed) + damp / turn * Math.sin(turn * speed));
  }
  // The panel's lower edge at a moment of the movement; the bounce stays under 26px
  function edge(g, t) {
    var part = spring(t), way = g.to - g.from;
    return over(part, 1) ? g.to + Math.sign(way) * Math.min(26, Math.abs(way) * (part - 1)) : g.from + way * part;
  }
  function height() {
    return growing ? edge(growing, Math.min(1, (performance.now() - growing.at) / GROW)) : panel.offsetHeight;
  }
  function clip(px, round) { return 'inset(0 0 calc(100% - ' + px.toFixed(1) + 'px) 0 round 0 0 ' + round + 'px ' + round + 'px)'; }
  function move(el, frames, options) {
    var m = el.animate(frames, options);
    moves.push(m);
    return m;
  }
  function stop() {
    moves.forEach(function (m) { m.cancel(); });
    moves = [];
    growing = null;
  }
  function grow(from) {
    if (still()) { return; }
    if (growing) { growing.moves.forEach(function (m) { m.cancel(); }); }
    var g = { from: from, to: panel.offsetHeight, at: performance.now(), moves: [] }, edges = [], inside = [];
    Array.from({ length: 41 }, function (x, i) {
      var at = i === 40 ? g.to : edge(g, i / 40);
      edges.push({ clipPath: clip(at, 16) });
      // What is inside follows the edge a little
      inside.push({ transform: 'translateY(' + ((at - g.to) * 0.12).toFixed(2) + 'px)' });
    });
    g.moves = [move(panel, edges, { duration: GROW }), move(body, inside, { duration: GROW })];
    g.moves[0].onfinish = function () { if (growing === g) { growing = null; } };
    growing = g;
  }
  // The search and menu signs of the header become the ones of the panel
  function signs() {
    function from(el, sign) {
      if (!sign) { return null; }
      var a = sign.getBoundingClientRect(), b = el.getBoundingClientRect();
      if (!a.width) { return null; }
      var x = a.left + a.width / 2 - b.left - b.width / 2, y = a.top + a.height / 2 - b.top - b.height / 2;
      // Too far apart on a computer, where the search sign is on the other side
      return over(Math.abs(x), 120) ? null : 'translate(' + x.toFixed(1) + 'px, ' + y.toFixed(1) + 'px)';
    }
    return [[glass, from(glass, wrap.querySelector('.o_arafa_find .fa'))], [cross, from(cross, wrap.querySelector('#top .navbar-toggler'))]];
  }
  function bar() {
    var header = document.getElementById('top');
    return header ? Math.max(0, header.getBoundingClientRect().bottom) : 0;
  }
  function appear() {
    if (still()) { return; }
    var spots = signs();
    move(panel, { opacity: [0, 1] }, { duration: 80, easing: 'ease-out' });
    move(body, { opacity: [0, 1] }, { duration: 300, delay: 90, fill: 'backwards', easing: 'ease-out' });
    move(input, [{ opacity: 0, transform: 'translateY(10px)' }, { opacity: 1, transform: 'none' }], { duration: 320, delay: 60, fill: 'backwards', easing: 'cubic-bezier(.3, 1.4, .6, 1)' });
    spots.forEach(function (s) {
      if (s[1]) { move(s[0], [{ transform: s[1] }, { transform: 'none' }], { duration: 420, easing: 'cubic-bezier(.3, 1.4, .6, 1)' }); }
    });
    grow(bar());
  }
  function leave() {
    if (still()) { return; }
    var now = height(), end = bar(), spots = signs(), ease = 'cubic-bezier(.4, 0, .2, 1)';
    stop();
    function away(el, frames, options) { move(el, frames, Object.assign({ duration: SHRINK, fill: 'forwards', easing: ease }, options)); }
    away(panel, { clipPath: [clip(now, 16), clip(end, 0)] });
    away(panel, { opacity: [1, 0] }, { duration: 120, delay: SHRINK - 120 });
    away(body, { opacity: [1, 0] }, { duration: 180 });
    away(input, { opacity: [1, 0] }, { duration: 180 });
    spots.forEach(function (s) { if (s[1]) { away(s[0], { transform: ['none', s[1]] }); } });
  }

  // ---- Opening and closing ----------------------------------------------
  // On phones the keyboard covers part of the page: the panel ends above it
  function fit() {
    if (window.visualViewport) { panel.style.maxHeight = window.visualViewport.height + 'px'; }
  }
  function open(from) {
    if (document.body.classList.contains('editor_enable')) { return; }
    clearTimeout(timer);
    stop();
    opener = from;
    isOpen = true;
    fit();
    panel.classList.add('o_shown');
    document.body.classList.add('o_arafa_search_on');
    opener.setAttribute('aria-expanded', 'true');
    // At once, inside the tap: phones only show the keyboard then
    input.focus({ preventScroll: true });
    wrap.inert = true;
    if (list) { draw(); appear(); return; }
    waiting();
    appear();
    load().then(function () { if (isOpen) { draw(false, true); } }).catch(function () {
      body.textContent = '';
      make('p', 'o_note', body, 'Press Enter to search the shop.');
    });
  }
  function close() {
    if (!isOpen) { return; }
    isOpen = false;
    wrap.inert = false;
    input.blur();
    leave();
    document.body.classList.remove('o_arafa_search_on');
    opener.setAttribute('aria-expanded', 'false');
    opener.focus({ preventScroll: true });
    timer = setTimeout(function () {
      panel.classList.remove('o_shown');
      stop();
      input.value = '';
      clear.hidden = true;
      body.textContent = '';
    }, still() ? 0 : SHRINK);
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
    glass = make('i', 'fa fa-search', form);
    glass.setAttribute('aria-hidden', 'true');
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
    cross = button('o_close o_arafa_bars', form, '', close);
    [0, 1, 2].forEach(function () { cross.appendChild(document.createElement('i')); });
    cross.setAttribute('aria-label', 'Close search');
    body = make('div', 'o_found', panel);
    wrap.parentNode.insertBefore(shade, wrap.nextSibling);
    wrap.parentNode.insertBefore(panel, shade.nextSibling);
    input.addEventListener('input', function () {
      clear.hidden = !input.value;
      clearTimeout(wait);
      wait = setTimeout(draw, 90);
    });
    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      clearTimeout(wait);
      input.blur();
      if (list) { draw(); return; }
      // Pressed before the list has arrived: it is drawn here when it does. Only without it, the shop page searches.
      load().catch(function () { form.submit(); });
    });
    // Scrolling the results puts the keyboard away
    body.addEventListener('touchmove', function () { input.blur(); }, { passive: true });
    shade.addEventListener('click', close);
    document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') { close(); } });
    if (window.visualViewport) { window.visualViewport.addEventListener('resize', function () { if (isOpen) { var before = growing ? height() : 0; fit(); if (before) { grow(before); } } }); }
  }
  // A product was tapped: its photo is already on the way (lgo.js)
  window.o_arafa_search_close = close;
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
