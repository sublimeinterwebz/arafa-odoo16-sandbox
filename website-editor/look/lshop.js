(function () {
  // The pills of a collection, filters, sorting and page numbers change the products in place
  var shop = document.querySelector('.o_arafa_shop');
  if (!shop) { return; }
  var find = function (sel, box) { return Array.prototype.slice.call((box ? box : shop).querySelectorAll(sel)); };
  var chips = shop.querySelector('.o_arafa_chips');
  var links = chips ? find('a', chips) : [];
  var move = chips ? window.o_arafa_glide(chips, links, 'aria-pressed', false) : null;
  // On /shop the pills open the pages of the collections, so there they stay ordinary links
  var inside = shop.dataset.collection !== '0';
  var panel = document.getElementById('o_arafa_panel'), filters = document.getElementById('o_arafa_filters');
  var sort = document.getElementById('o_arafa_sort'), sorts = document.getElementById('o_arafa_sorts');
  var pages = {}, turn = 0, here = path(location.href);

  function path(href) { return href.split('#')[0]; }
  function load(url) {
    url = path(url);
    if (!pages[url]) {
      pages[url] = fetch(url, { credentials: 'same-origin' }).then(function (r) {
        if (!r.ok) { throw new Error('shop'); }
        return r.text();
      }).then(function (html) {
        var doc = new DOMParser().parseFromString(html, 'text/html');
        if (!doc.querySelector('.o_arafa_shop')) { throw new Error('shop'); }
        return doc;
      });
      pages[url].catch(function () { delete pages[url]; });
    }
    return pages[url];
  }
  function on(el) { return el.getAttribute('aria-pressed') === 'true'; }
  function press(el, yes) { el.setAttribute('aria-pressed', yes ? 'true' : 'false'); }
  // The pills, tools and panel stay in place (so they can move). They only take over what changed.
  function copy(from, to, names) {
    names.forEach(function (n) {
      if (from.hasAttribute(n)) { to.setAttribute(n, from.getAttribute(n)); } else { to.removeAttribute(n); }
    });
  }
  function swap(doc) {
    var fresh = doc.querySelector('.o_arafa_shop'), bar = shop.querySelector('.o_arafa_shop_bar');
    shop.dataset.url = fresh.dataset.url;
    find('.o_arafa_chips a', fresh).forEach(function (a, i) { if (links[i]) { copy(a, links[i], ['href', 'aria-pressed']); } });
    var now = links.filter(on)[0];
    if (now) { move(now); }
    find('.o_arafa_opts button', fresh).forEach(function (b) {
      var mine = panel.querySelector('[data-group="' + b.closest('section').dataset.group + '"] [data-value="' + b.dataset.value + '"]');
      if (mine) { copy(b, mine, ['aria-pressed', 'disabled']); }
    });
    find('#o_arafa_sorts li', fresh).forEach(function (li, i) { copy(li, sorts.children[i], ['aria-selected']); });
    filters.children[1].innerHTML = fresh.querySelector('#o_arafa_filters').children[1].innerHTML;
    sort.children[0].innerHTML = fresh.querySelector('#o_arafa_sort').children[0].innerHTML;
    shop.querySelector('.o_arafa_shop_head span').textContent = fresh.querySelector('.o_arafa_shop_head span').textContent;
    while (bar.nextElementSibling) { bar.nextElementSibling.remove(); }
    var next = fresh.querySelector('.o_arafa_shop_bar').nextElementSibling;
    while (next) { shop.appendChild(document.importNode(next, true)); next = next.nextElementSibling; }
    document.title = doc.title;
    var grid = shop.querySelector('.o_arafa_grid');
    if (grid) { grid.classList.add('o_new'); }
    pager();
  }
  function go(url, push, top) {
    var mine = ++turn;
    shop.classList.add('o_busy');
    if (top) {
      var y = shop.getBoundingClientRect().top;
      if (Math.sign(y) === -1) { shop.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
    }
    load(url).then(function (doc) {
      if (mine !== turn) { return; }
      if (push) { history.pushState({}, '', url); }
      here = path(url);
      swap(doc);
      shop.classList.remove('o_busy');
    }).catch(function () { if (mine === turn) { window.location.href = url; } });
  }
  function pager() {
    var row = shop.querySelector('.o_arafa_pages');
    if (!row) { return; }
    row.o_move = window.o_arafa_glide(row, find('.o_arafa_num', row), 'aria-current', false);
  }
  pager();

  // ---- Filters and sorting --------------------------------------------------
  // The address of what is chosen right now
  function chosen() {
    var query = [], term = new URLSearchParams(location.search).get('search');
    if (term) { query.push('search=' + encodeURIComponent(term)); }
    find('section', panel).forEach(function (s) {
      var values = find('.o_arafa_opts button', s).filter(on).map(function (b) { return b.dataset.value; }).filter(Boolean);
      if (values.length) { query.push(s.dataset.group + '=' + values.join(',')); }
    });
    var by = sorts.querySelector('[aria-selected="true"]');
    if (by) { if (by.dataset.value) { query.push('order=' + encodeURIComponent(by.dataset.value)); } }
    return shop.dataset.url + (query.length ? '?' + query.join(String.fromCharCode(38)) : '');
  }
  function choose(b) {
    var row = find('button', b.closest('.o_arafa_opts'));
    if (b.dataset.value) { press(b, !on(b)); } else { row.forEach(function (x) { press(x, false); }); }
    press(row[0], !row.slice(1).some(on));
    go(chosen(), true, false);
  }
  function clear() {
    find('.o_arafa_opts button', panel).forEach(function (b) { press(b, !b.dataset.value); });
    go(chosen(), true, false);
  }
  function open(button, box, yes) {
    button.setAttribute('aria-expanded', yes ? 'true' : 'false');
    box.hidden = !yes;
  }
  function isOpen(button) { return button.getAttribute('aria-expanded') === 'true'; }
  function pick(li) {
    find('li', sorts).forEach(function (x) { x.setAttribute('aria-selected', x === li ? 'true' : 'false'); });
    sort.children[0].lastChild.textContent = li.textContent;
    open(sort, sorts, false);
    sort.focus({ preventScroll: true });
    go(chosen(), true, false);
  }
  filters.addEventListener('click', function () { open(sort, sorts, false); open(filters, panel, !isOpen(filters)); });
  sort.addEventListener('click', function () { open(sort, sorts, !isOpen(sort)); });
  sort.addEventListener('keydown', function (ev) {
    if (['ArrowDown', 'ArrowUp'].indexOf(ev.key) === -1) { return; }
    ev.preventDefault();
    open(sort, sorts, true);
    sorts.querySelector('[aria-selected="true"]').focus();
  });
  sorts.addEventListener('keydown', function (ev) {
    var all = find('li', sorts), at = all.indexOf(document.activeElement);
    var to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1 }[ev.key];
    if (to !== undefined) { ev.preventDefault(); if (all[to]) { all[to].focus(); } }
    if (['Enter', ' '].indexOf(ev.key) !== -1) { ev.preventDefault(); if (all[at]) { pick(all[at]); } }
    if (ev.key === 'Tab') { open(sort, sorts, false); }
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.key !== 'Escape') { return; }
    if (isOpen(sort)) { open(sort, sorts, false); sort.focus(); return; }
    if (panel.contains(document.activeElement)) { open(filters, panel, false); filters.focus(); }
  });
  document.addEventListener('click', function (ev) {
    if (isOpen(sort)) { if (!ev.target.closest('.o_arafa_sort')) { open(sort, sorts, false); } }
  });

  shop.addEventListener('click', function (ev) {
    if (document.body.classList.contains('editor_enable')) { return; }
    var hit = function (sel) { return ev.target.closest(sel); };
    if (hit('.o_arafa_opts button')) { choose(hit('.o_arafa_opts button')); return; }
    if (hit('.o_arafa_sort li')) { pick(hit('.o_arafa_sort li')); return; }
    if (hit('.o_arafa_clear')) { clear(); return; }
    if (hit('.o_arafa_fold')) {
      var fold = hit('.o_arafa_fold');
      open(fold, document.getElementById(fold.getAttribute('aria-controls')), !isOpen(fold));
      return;
    }
    if (hit('.o_arafa_done')) {
      open(filters, panel, false);
      if (Math.sign(shop.getBoundingClientRect().top) === -1) { shop.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
      filters.focus({ preventScroll: true });
      return;
    }
    if ([ev.metaKey, ev.ctrlKey, ev.shiftKey].some(Boolean)) { return; }
    var a = hit('.o_arafa_chips a, .o_arafa_pager a');
    if (!a) { return; }
    var paging = a.closest('.o_arafa_pager');
    if (!inside) { if (!paging) { return; } }
    ev.preventDefault();
    if (paging) {
      // The highlight glides to the new number before the products change
      var row = shop.querySelector('.o_arafa_pages');
      var num = row.querySelector('.o_arafa_num[data-page="' + a.dataset.page + '"]');
      if (num) {
        find('.o_arafa_num', row).forEach(function (n) { n.removeAttribute('aria-current'); });
        num.setAttribute('aria-current', 'page');
        row.o_move(num);
      }
    } else {
      links.forEach(function (l) { press(l, l === a); });
      move(a);
    }
    go(a.href, true, true);
  });
  // Get the next products ready as soon as a finger or pointer reaches a link
  function ready(a) { return a ? (inside ? true : Boolean(a.closest('.o_arafa_pager'))) : false; }
  ['pointerover', 'pointerdown', 'focusin'].forEach(function (name) {
    shop.addEventListener(name, function (ev) {
      var a = ev.target.closest('.o_arafa_chips a, .o_arafa_pager a');
      if (ready(a)) { load(a.href); }
    }, { passive: true });
  });
  // Someone looking through the pills will likely tap one: fetch them one by one
  var warm = false;
  function warmUp() {
    if (warm) { return; }
    warm = true;
    links.reduce(function (before, a) {
      return before.then(function () { return load(a.href); }).catch(function () { return null; });
    }, Promise.resolve());
  }
  if (chips) {
    if (inside) {
      chips.addEventListener('pointerover', warmUp, { passive: true });
      chips.addEventListener('touchstart', warmUp, { passive: true });
    }
  }
  window.addEventListener('popstate', function () { if (path(location.href) !== here) { go(location.href, false, false); } });
})();
