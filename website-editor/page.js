(function () {
  function all(root, sel) { return Array.prototype.slice.call(root.querySelectorAll(sel)); }
  // A highlight that slides to the chosen item of a row. Returns its move function.
  function glide(row, items, chosen, line) {
    var pill = document.createElement('span');
    pill.className = 'o_arafa_glide';
    pill.setAttribute('aria-hidden', 'true');
    row.appendChild(pill);
    row.classList.add('o_arafa_glides');
    function place() {
      var el = items.filter(function (i) { return i.getAttribute(chosen) === 'true'; })[0];
      if (!el) { return; }
      var h = line ? 2 : el.offsetHeight;
      pill.style.width = el.offsetWidth + 'px';
      pill.style.height = h + 'px';
      pill.style.transform = 'translate(' + el.offsetLeft + 'px,' + (el.offsetTop + el.offsetHeight - h) + 'px)';
    }
    function settle() {
      // Resizing or late fonts: follow at once, without sliding
      pill.classList.remove('o_arafa_glide_on');
      place();
    }
    settle();
    if (window.ResizeObserver) {
      var sizes = new ResizeObserver(settle);
      items.forEach(function (i) { sizes.observe(i); });
    }
    return function (el) {
      pill.classList.add('o_arafa_glide_on');
      place();
      // Bring a half-hidden item fully into view on phones
      row.scrollTo({ left: el.offsetLeft - (row.clientWidth - el.offsetWidth) / 2, behavior: 'smooth' });
    };
  }
  function init() {
    // Hero: dots follow the swipe and choose a slide
    all(document, '.o_arafa_hero').forEach(function (hero) {
      var track = hero.querySelector('.o_arafa_slides');
      var box = hero.querySelector('.o_arafa_dots');
      if (!track) { return; }
      if (!box) { return; }
      box.innerHTML = '';
      var dots = all(track, '.o_arafa_slide').map(function (slide, i) {
        var dot = document.createElement('button');
        var label = slide.querySelector('.o_arafa_slide_label');
        dot.type = 'button';
        dot.className = 'o_arafa_dot';
        dot.setAttribute('role', 'tab');
        dot.setAttribute('aria-label', 'Slide ' + (i + 1) + (label ? ': ' + label.textContent.trim() : ''));
        dot.setAttribute('aria-selected', i === 0 ? 'true' : 'false');
        dot.addEventListener('click', function () {
          track.scrollTo({ left: i * track.clientWidth, behavior: 'smooth' });
        });
        box.appendChild(dot);
        return dot;
      });
      track.addEventListener('scroll', function () {
        var index = Math.round(track.scrollLeft / Math.max(1, track.clientWidth));
        dots.forEach(function (dot, i) { dot.setAttribute('aria-selected', i === index ? 'true' : 'false'); });
      }, { passive: true });
    });
    // Category carousel arrows
    all(document, '.o_arafa_cbtn').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var track = btn.closest('.o_arafa_categories').querySelector('.o_arafa_ccar');
        var card = track.querySelector('.o_arafa_ccard');
        if (!card) { return; }
        track.scrollBy({ left: Number(btn.dataset.dir) * (card.getBoundingClientRect().width + 16), behavior: 'smooth' });
      });
    });
    // Discover Our Collections: tabs and category chips
    all(document, '.o_arafa_collections').forEach(function (sec) {
      var tabs = all(sec, '.o_arafa_tab'), chips = all(sec, '.o_arafa_chip');
      var tab = tabs[0].dataset.tab, categ = 'all';
      function has(card, id) { return (card.dataset.categs || '').split(' ').indexOf(id) !== -1; }
      function render() {
        var visible = 0;
        all(sec, '.o_arafa_grid').forEach(function (panel) {
          var active = panel.dataset.panel === tab;
          var count = 0;
          panel.hidden = !active;
          all(panel, '.o_arafa_card').forEach(function (card) {
            var show = categ === 'all' ? true : has(card, categ);
            // At most 8 cards at a time, in shop order
            if (show ? count === 8 : false) { show = false; }
            if (show) { count += 1; }
            card.hidden = !show;
            if (active ? show : false) { visible += 1; }
          });
        });
        sec.querySelector('.o_arafa_empty').classList.toggle('d-none', visible !== 0);
      }
      tabs.forEach(function (el) {
        el.addEventListener('click', function () {
          tab = el.dataset.tab;
          tabs.forEach(function (t) { t.setAttribute('aria-selected', t === el ? 'true' : 'false'); });
          moveTab(el);
          render();
        });
      });
      chips.forEach(function (el) {
        var id = el.dataset.categ;
        if (id !== 'all') {
          el.classList.toggle('d-none', !all(sec, '.o_arafa_card').some(function (c) { return has(c, id); }));
        }
        el.addEventListener('click', function () {
          categ = id;
          chips.forEach(function (c) { c.setAttribute('aria-pressed', c === el ? 'true' : 'false'); });
          moveChip(el);
          render();
        });
      });
      var moveTab = glide(sec.querySelector('.o_arafa_tabs'), tabs, 'aria-selected', true);
      var moveChip = glide(sec.querySelector('.o_arafa_chips'), chips, 'aria-pressed', false);
      render();
    });
    // Shop The Look: hotspot and list item highlight each other
    all(document, '.o_arafa_look').forEach(function (sec) {
      function select(index) {
        all(sec, '[data-index]').forEach(function (el) { el.classList.toggle('o_active', el.dataset.index === index); });
      }
      all(sec, '.o_arafa_hot').forEach(function (el) { el.addEventListener('click', function () { select(el.dataset.index); }); });
      all(sec, '.o_arafa_look_item').forEach(function (el) { el.addEventListener('mouseenter', function () { select(el.dataset.index); }); });
      select('0');
    });
    // Phone header: keep the bag next to the menu button
    var toggler = document.querySelector('#top .navbar-toggler');
    if (toggler ? !document.querySelector('.o_arafa_bag') : false) {
      var qty = document.querySelector('#top .my_cart_quantity');
      var bag = document.createElement('a');
      bag.href = '/shop/cart';
      bag.className = 'o_arafa_bag';
      bag.setAttribute('aria-label', 'Shopping bag');
      bag.innerHTML = '';
      var icon = document.createElement('i');
      icon.className = 'fa fa-shopping-bag';
      bag.appendChild(icon);
      var n = document.createElement('span');
      n.textContent = qty ? (qty.textContent.trim() || '0') : '0';
      bag.appendChild(n);
      toggler.parentNode.insertBefore(bag, toggler);
    }
  }
  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', init); } else { init(); }
})();
