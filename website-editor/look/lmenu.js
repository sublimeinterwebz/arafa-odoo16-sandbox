// Phone and tablet menu: a drawer that lies under the site. Opening it pushes the site aside.
// The links are read from the normal header menu, so menu changes made in Odoo show up here too.
(function () {
  if (window.o_arafa_menu) { return; }
  window.o_arafa_menu = true;
  var DURATION = 380;
  var wrap, toggler, panel, inner, shade, sign, side, width, timer;
  var pinned = [], isOpen = false, shown = 0;
  var small = window.matchMedia('(max-width: 991.98px)');
  var calm = window.matchMedia('(prefers-reduced-motion: reduce)');

  function make(tag, cls, parent, text) {
    var el = document.createElement(tag);
    if (cls) { el.className = cls; }
    if (text) { el.textContent = text; }
    if (parent) { parent.appendChild(el); }
    return el;
  }
  function list(root, sel) { return Array.prototype.slice.call(root.querySelectorAll(sel)); }
  function label(el) { return el.textContent.replace(/[\s\u200b]+/g, ' ').trim(); }

  // ---- Links ------------------------------------------------------------
  function link(from, parent) {
    var el = make('a', '', parent, label(from));
    el.href = from.getAttribute('href');
    if (from.target) { el.target = from.target; }
    if (el.pathname === location.pathname) { el.setAttribute('aria-current', 'page'); }
    return el;
  }
  // A row that opens and closes a list. With a link, only the sign at the end does so.
  function group(name, from, parent, unfolded) {
    var box = make('div', 'o_group', parent), row = make('div', 'o_row', box), btn;
    if (from) {
      link(from, row);
      btn = make('button', 'o_sign', row);
      btn.setAttribute('aria-label', name);
    } else {
      btn = make('button', 'o_name', row, name);
      make('span', 'o_sign', btn);
    }
    btn.type = 'button';
    var fold = make('div', 'o_fold', box), items = make('div', 'o_items', fold);
    function set(value) {
      btn.setAttribute('aria-expanded', value ? 'true' : 'false');
      fold.classList.toggle('o_open', value);
    }
    btn.addEventListener('click', function () { set(!fold.classList.contains('o_open')); });
    set(!!unfolded);
    return { items: items, set: set };
  }
  function shop(mega, items) {
    var titles = list(mega, 'h1 a, h2 a, h3 a, h4 a, h5 a, h6 a');
    if (!titles.length) { list(mega, 'a[href]').forEach(function (a) { if (label(a)) { link(a, items); } }); return; }
    titles.forEach(function (title) {
      var column = title.closest('[class*="col-"]') || title.parentNode;
      var subs = list(column, 'a[href]').filter(function (a) { return !titles.includes(a) ? label(a) : false; });
      if (!subs.length) { make('div', 'o_row', items).appendChild(link(title)); return; }
      var part = group(label(title), title, items);
      subs.forEach(function (a) { link(a, part.items); });
      if (part.items.querySelector('[aria-current]')) { part.set(true); }
    });
  }
  function fill() {
    var nav = panel.querySelector('nav'), foot = panel.querySelector('.o_foot');
    nav.textContent = '';
    foot.textContent = '';
    Array.prototype.forEach.call(document.querySelector('#top_menu').children, function (li) {
      var a = li.querySelector('a[href]');
      if (!a || li.matches('.divider, .d-none, .o_wsale_my_cart')) { return; }
      var name = label(a), mega = li.querySelector('.o_mega_menu'), drop = li.querySelector('.dropdown-menu');
      var account = li.matches('.o_no_autohide_item');
      if (mega) { shop(mega, group(name, null, nav, true).items); return; }
      if (drop) {
        var part = group(name, null, account ? foot : nav);
        list(drop, 'a[href]').forEach(function (b) { if (label(b)) { link(b, part.items); } });
        return;
      }
      if (!name) { return; }
      make('div', 'o_row', account ? foot : nav).appendChild(link(a));
    });
  }

  // ---- Moving the site --------------------------------------------------
  // share: 0 is closed, 1 is open
  function place(share) {
    shown = share;
    var x = 'translateX(' + side * share * width + 'px)';
    wrap.style.transform = x;
    shade.style.transform = x;
    shade.style.opacity = share;
    inner.style.transform = 'translateX(' + side * (share - 1) * 72 + 'px)';
    inner.style.opacity = 0.3 + 0.7 * share;
    // The three lines become the X as the menu comes in, also under a finger
    sign.style.setProperty('--p', share);
  }
  // The sign stays where the header's three lines are, while the site moves away under it
  function seat() {
    var box = toggler.getBoundingClientRect(), icon = toggler.querySelector('.navbar-toggler-icon').getBoundingClientRect();
    sign.style.left = icon.left + (side === 1 ? icon.width - 34 : -10) - side * shown * width + 'px';
    sign.style.top = box.top + box.height / 2 - 22 + 'px';
  }
  // While the site is moved, fixed parts (the header, the toast) would jump to the top of the page
  function pin() {
    var top = wrap.scrollTop;
    list(wrap, '*').forEach(function (el) {
      var style = getComputedStyle(el);
      if (style.position !== 'fixed' || style.display === 'none') { return; }
      pinned.push([el, el.getAttribute('style')]);
      var box = el.getBoundingClientRect();
      el.style.setProperty('height', box.height + 'px', 'important');
      el.style.setProperty('bottom', 'auto', 'important');
      el.style.setProperty('top', top + (style.top === 'auto' ? box.top : parseFloat(style.top)) + 'px', 'important');
    });
  }
  function unpin() {
    pinned.forEach(function (entry) {
      if (entry[1] === null) { entry[0].removeAttribute('style'); } else { entry[0].setAttribute('style', entry[1]); }
    });
    pinned = [];
  }
  function moving(value) { document.body.classList.toggle('o_arafa_menu_move', value ? !calm.matches : false); }
  function open() {
    clearTimeout(timer);
    if (!isOpen) {
      if (!panel.classList.contains('o_ready')) { fill(); panel.classList.add('o_ready'); }
      side = wrap.classList.contains('o_rtl') ? 1 : -1;
      panel.classList.toggle('o_left', side === 1);
      width = panel.offsetWidth;
      if (!pinned.length) { seat(); pin(); }
      document.body.classList.add('o_arafa_menu_on');
      place(shown);
      shade.getBoundingClientRect();
    }
    isOpen = true;
    moving(true);
    place(1);
    wrap.inert = true;
    toggler.setAttribute('aria-expanded', 'true');
    sign.focus({ preventScroll: true });
  }
  function rest() {
    clearTimeout(timer);
    moving(false);
    shown = 0;
    document.body.classList.remove('o_arafa_menu_on');
    [wrap, shade, inner].forEach(function (el) { el.style.transform = ''; el.style.opacity = ''; });
    unpin();
  }
  function close(now) {
    if (!isOpen) { return; }
    isOpen = false;
    wrap.inert = false;
    toggler.setAttribute('aria-expanded', 'false');
    if (now === true) { rest(); return; }
    toggler.focus({ preventScroll: true });
    moving(true);
    place(0);
    timer = setTimeout(rest, calm.matches ? 0 : DURATION);
  }
  // The site follows the finger back
  function drag(el) {
    var x, y, way;
    el.addEventListener('touchstart', function (ev) {
      way = ev.touches.length === 1 ? 'new' : '';
      x = ev.touches[0].clientX;
      y = ev.touches[0].clientY;
    }, { passive: true });
    el.addEventListener('touchmove', function (ev) {
      if (!way || way === 'scroll' || !isOpen) { return; }
      var dx = (ev.touches[0].clientX - x) * -side, dy = ev.touches[0].clientY - y;
      if (way === 'new') {
        if (Math.sign(Math.max(Math.abs(dx), Math.abs(dy)) - 8) !== 1) { return; }
        way = Math.sign(Math.abs(dx) - Math.abs(dy)) === 1 ? 'side' : 'scroll';
        if (way === 'scroll') { return; }
        moving(false);
      }
      ev.preventDefault();
      place(1 - Math.min(1, Math.max(0, dx / width)));
    }, { passive: false });
    function end() {
      if (way === 'side') { if (isOpen) { if (Math.sign(0.8 - shown) === 1) { close(); } else { moving(true); place(1); } } }
      way = '';
    }
    el.addEventListener('touchend', end);
    el.addEventListener('touchcancel', end);
  }

  function init() {
    wrap = document.getElementById('wrapwrap');
    toggler = document.querySelector('#top .navbar-toggler');
    if (!wrap || !toggler || !document.querySelector('#top_menu')) { return; }
    panel = make('aside', 'o_arafa_menu');
    panel.id = 'o_arafa_menu';
    panel.setAttribute('role', 'dialog');
    panel.setAttribute('aria-label', 'Menu');
    inner = make('div', 'o_inner', panel);
    var head = make('div', 'o_head', inner);
    make('span', '', head, 'Menu');
    make('nav', '', inner).setAttribute('aria-label', 'Main');
    make('div', 'o_foot', inner);
    // Before the site in the page, so the site is drawn on top of it
    wrap.parentNode.insertBefore(panel, wrap);
    // One icon: it takes the place of the header's three lines and turns into the X
    sign = make('button', 'o_arafa_menu_sign o_arafa_bars');
    sign.type = 'button';
    sign.setAttribute('aria-label', 'Close menu');
    [0, 1, 2].forEach(function () { make('i', '', sign); });
    wrap.parentNode.insertBefore(sign, panel);
    shade = make('div', 'o_arafa_menu_shade');
    wrap.parentNode.insertBefore(shade, wrap.nextSibling);

    // Caught before Odoo's own fold-out menu sees the tap
    window.addEventListener('click', function (ev) {
      if (!small.matches || document.body.classList.contains('editor_enable')) { return; }
      if (!ev.target.closest || ev.target.closest('.navbar-toggler') !== toggler) { return; }
      ev.preventDefault();
      ev.stopPropagation();
      open();
    }, true);
    [sign, shade].forEach(function (el) { el.addEventListener('click', function () { close(); }); });
    document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') { close(); } });
    drag(shade);
    drag(sign);
    drag(panel);
    small.addEventListener('change', function () { close(true); });
    window.addEventListener('resize', function () {
      if (!isOpen) { return; }
      width = panel.offsetWidth;
      moving(false);
      place(1);
      seat();
    });
    // Coming back with the browser's Back button
    window.addEventListener('pageshow', function (ev) { if (ev.persisted) { close(true); } });
  }
  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', init); } else { init(); }
})();
