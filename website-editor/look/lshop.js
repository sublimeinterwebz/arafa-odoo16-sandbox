(function () {
  // Category pills, sorting, search and page numbers change the products in place
  var shop = document.querySelector('.o_arafa_shop');
  if (!shop) { return; }
  var chips = shop.querySelector('.o_arafa_chips');
  var links = Array.prototype.slice.call(chips.querySelectorAll('a'));
  var move = window.o_arafa_glide(chips, links, 'aria-pressed', false);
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
  // Replace everything around one element that stays, so the pills keep their place and glide
  function around(box, keep, fresh, freshKeep) {
    Array.prototype.slice.call(box.children).forEach(function (el) { if (el !== keep) { el.remove(); } });
    var after = false;
    Array.prototype.slice.call(fresh.children).forEach(function (el) {
      if (el === freshKeep) { after = true; return; }
      var copy = document.importNode(el, true);
      if (after) { box.appendChild(copy); } else { box.insertBefore(copy, keep); }
    });
  }
  function press(href) {
    var hit = links.filter(function (a) { return path(a.href) === path(href); })[0];
    if (!hit) { return; }
    links.forEach(function (a) { a.setAttribute('aria-pressed', a === hit ? 'true' : 'false'); });
    move(hit);
  }
  function swap(doc) {
    var fresh = doc.querySelector('.o_arafa_shop');
    var bar = shop.querySelector('.o_arafa_shop_bar'), freshBar = fresh.querySelector('.o_arafa_shop_bar');
    var pressed = freshBar.querySelector('.o_arafa_chip[aria-pressed="true"]');
    around(bar, chips, freshBar, freshBar.querySelector('.o_arafa_chips'));
    around(shop, bar, fresh, freshBar);
    if (pressed) {
      links.forEach(function (a) { a.setAttribute('aria-pressed', a.getAttribute('href') === pressed.getAttribute('href') ? 'true' : 'false'); });
      var on = chips.querySelector('[aria-pressed="true"]');
      if (on) { move(on); }
    }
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
    var nums = Array.prototype.slice.call(row.querySelectorAll('.o_arafa_num'));
    row.o_move = window.o_arafa_glide(row, nums, 'aria-current', false);
  }
  pager();

  shop.addEventListener('click', function (ev) {
    if (document.body.classList.contains('editor_enable')) { return; }
    if ([ev.metaKey, ev.ctrlKey, ev.shiftKey].some(Boolean)) { return; }
    var a = ev.target.closest('.o_arafa_shop_bar a, .o_arafa_pager a, .o_arafa_crumb a, .o_arafa_empty a');
    if (!a) { return; }
    if (!/\/shop([/?]|$)/.test(a.href)) { return; }
    ev.preventDefault();
    if (a.closest('.o_arafa_pager')) {
      // The highlight glides to the new number before the products change
      var row = shop.querySelector('.o_arafa_pages');
      var num = row.querySelector('.o_arafa_num[data-page="' + a.dataset.page + '"]');
      if (num) {
        row.querySelectorAll('.o_arafa_num').forEach(function (n) { n.removeAttribute('aria-current'); });
        num.setAttribute('aria-current', 'page');
        row.o_move(num);
      }
    } else { press(a.href); }
    go(a.href, true, true);
  });
  // Get the next products ready as soon as a finger or pointer reaches a link
  ['pointerover', 'pointerdown', 'focusin'].forEach(function (name) {
    shop.addEventListener(name, function (ev) {
      var a = ev.target.closest('.o_arafa_shop_bar a, .o_arafa_pager a');
      if (a) { load(a.href); }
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
  chips.addEventListener('pointerover', warmUp, { passive: true });
  chips.addEventListener('touchstart', warmUp, { passive: true });

  function submit(form) {
    var query = new URLSearchParams(new FormData(form));
    ['search', 'order'].forEach(function (k) { if (!query.get(k)) { query.delete(k); } });
    var text = query.toString();
    go(form.action.split('?')[0] + (text ? '?' + text : ''), true, false);
  }
  shop.addEventListener('change', function (ev) { if (ev.target.matches('select[name="order"]')) { submit(ev.target.form); } });
  shop.addEventListener('submit', function (ev) {
    if (ev.target.matches('.o_arafa_shop_tools')) { ev.preventDefault(); submit(ev.target); }
  });
  window.addEventListener('popstate', function () { if (path(location.href) !== here) { go(location.href, false, false); } });
})();
