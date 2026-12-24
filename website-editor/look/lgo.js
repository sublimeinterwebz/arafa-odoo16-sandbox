// Going to a product or a category. Things shrink a little under the finger and spring back, and the
// tapped photo grows from its place into the next page, while the shop is still preparing that page.
(function () {
  if (window.o_arafa_go) { return; }
  window.o_arafa_go = true;
  var KEPT = 'o_arafa_going', BACK = 'o_arafa_back', FROM = 'o_arafa_from', GROW = 620, STEPS = 48;
  var wrap, going = null, origin = null;

  function over(a, b) { return Math.sign(a - b) === 1; }
  function calm() { return window.matchMedia('(prefers-reduced-motion: reduce)').matches ? true : !document.documentElement.animate; }
  function editing() { return document.body.classList.contains('editor_enable'); }
  function make(tag, cls, parent, text) {
    var el = document.createElement(tag);
    if (cls) { el.className = cls; }
    if (text) { el.textContent = text; }
    if (parent) { parent.appendChild(el); }
    return el;
  }

  function read(key) { try { return JSON.parse(sessionStorage.getItem(key)); } catch (e) { return null; } }
  function keep(key, value) { try { sessionStorage.setItem(key, JSON.stringify(value)); } catch (e) { return; } }
  function drop(key) { try { sessionStorage.removeItem(key); } catch (e) { return; } }
  // A good part of it is on the screen
  function visible(el) {
    var r = el.getBoundingClientRect();
    return over(Math.min(r.bottom, window.innerHeight) - Math.max(r.top, 0), r.height * 0.4) ? over(Math.min(r.right, window.innerWidth) - Math.max(r.left, 0), r.width * 0.4) : false;
  }

  // ---- The press --------------------------------------------------------
  var BIG = '.o_arafa_card, .o_arafa_ccard, .o_arafa_search .o_tile, .o_arafa_slide_caption .container';
  var SMALL = '.btn, .o_arafa_chip, .o_arafa_tone, .o_arafa_plus, .o_arafa_lbox_add, .o_arafa_lbox_pic, .o_arafa_search .o_pills a, .o_arafa_search .o_pills button, .o_arafa_search .o_all';
  var held = null, soon = null;
  function press(el, small) {
    held = { el: el, move: el.animate({ scale: ['1', small ? '.94' : '.965'] }, { duration: 130, easing: 'cubic-bezier(.2, 0, .2, 1)', fill: 'forwards' }) };
  }
  function release() {
    if (soon) { clearTimeout(soon.timer); soon = null; }
    if (!held) { return; }
    var h = held, now = getComputedStyle(h.el).scale;
    held = null;
    h.move.cancel();
    h.el.animate({ scale: [now === 'none' ? '1' : now, '1'] }, { duration: 420, easing: 'cubic-bezier(.3, 2.4, .5, 1)' });
  }
  document.addEventListener('pointerdown', function (ev) {
    release();
    if (ev.button) { return; }
    if (!ev.target.closest) { return; }
    var small = ev.target.closest(SMALL), el = small;
    // A colour square on a card is not a press on the card
    if (!el) { if (!ev.target.closest('button, input, select')) { el = ev.target.closest(BIG) || pressable(ev.target); } }
    if (!el || calm() || editing() || el.disabled) { return; }
    if (ev.pointerType === 'mouse') { press(el, small); return; }
    // A finger may be about to scroll
    soon = { el: el, small: small, timer: setTimeout(function () { soon = null; press(el, small); }, 60) };
  }, { passive: true });
  // Bag, logo and the rows of the phone menu turn reddish brown while pressed (Hussain, 2026-12-24).
  // A link keeps the colour until the next page is there; a row that only unfolds lets go of it.
  var TINT = '.o_arafa_bag, #top .navbar-brand, .o_arafa_menu .o_inner a, .o_arafa_menu .o_name, .o_arafa_menu button.o_sign';
  var tint = null;
  function untint() { if (tint) { clearTimeout(tint.timer); tint.el.classList.remove('o_arafa_tap'); tint = null; } }
  function dye() { if (tint) { if (!tint.at) { tint.at = Date.now(); tint.el.classList.add('o_arafa_tap'); } } }
  document.addEventListener('pointerdown', function (ev) {
    untint();
    var el = ev.target.closest ? ev.target.closest(TINT) : null;
    if (!el || ev.button || editing()) { return; }
    tint = { el: el };
    if (ev.pointerType === 'mouse') { dye(); } else { tint.timer = setTimeout(dye, 60); }
  }, { passive: true });
  document.addEventListener('pointerup', function () {
    if (!tint) { return; }
    clearTimeout(tint.timer);
    dye();
    tint.timer = setTimeout(untint, tint.el.matches('a[href]') ? 5000 : Math.max(0, 220 - (Date.now() - tint.at)));
  }, { passive: true });
  document.addEventListener('pointercancel', untint, { passive: true });
  document.addEventListener('dragstart', untint, { passive: true });
  window.addEventListener('pageshow', untint);
  // The words of a banner photo, wherever the photo is tapped
  function pressable(target) {
    var slide = target.closest('.o_arafa_slide');
    return slide ? slide.querySelector('.o_arafa_slide_caption .container') : null;
  }
  document.addEventListener('pointerup', function () {
    // A quick tap: still shown, then let go
    if (soon) { clearTimeout(soon.timer); press(soon.el, soon.small); soon = null; setTimeout(release, 110); return; }
    release();
  }, { passive: true });
  document.addEventListener('pointercancel', release, { passive: true });
  document.addEventListener('dragstart', release, { passive: true });

  // ---- The growing photo ------------------------------------------------
  function ease(t) {
    // Quick to leave, long and soft to arrive: 1 - (1 - t)^4, with a gentle start
    var s = t * t * (3 - 2 * t), q = 1 - Math.pow(1 - t, 4);
    return s + (q - s) * (0.35 + 0.65 * t);
  }
  function mix(a, b, p) { return { x: a.x + (b.x - a.x) * p, y: a.y + (b.y - a.y) * p, w: a.w + (b.w - a.w) * p, h: a.h + (b.h - a.h) * p }; }
  function rect(el) { var r = el.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; }
  // Where the whole picture lies when it fills (cover) or fits (contain) a box
  function lay(box, img, fill, down) {
    var ratio = img.naturalWidth / img.naturalHeight, wide = over(ratio, box.w / box.h);
    var w = wide === fill ? box.h * ratio : box.w, h = w / ratio;
    return { x: box.x + (box.w - w) / 2, y: box.y + (box.h - h) * down, w: w, h: h };
  }
  function headerEnd() {
    var top = document.getElementById('top');
    return top ? Math.max(0, top.getBoundingClientRect().bottom) : 0;
  }
  // Where the product page shows its photo and name (lprod.scss)
  function productPlace(fabric) {
    var probe = make('div', 'container', wrap), box = rect(probe), header = document.getElementById('top');
    // The next page opens with the header in view, also when it is scrolled away here
    var top = header ? header.offsetHeight : 0;
    probe.remove();
    var desktop = window.matchMedia('(min-width: 992px)').matches, tablet = window.matchMedia('(min-width: 768px)').matches;
    var inner = box.w - 30, w = desktop ? (inner - 30) / 2 : inner, x = box.x + 15, y = top + (desktop ? 54 : 44);
    var h = (w - 2) / (fabric ? 1.5 : 1) + 2;
    return {
      photo: { x: x, y: y, w: w, h: h },
      name: desktop ? { x: x + w + 51, y: top + 78, w: inner - w - 51 } : { x: x, y: y + h + (tablet ? 56 : 44), w: w }
    };
  }
  function leave(kind, img, frame, words, href, fabric) {
    var top = headerEnd(), from = rect(frame);
    var layer = make('div', 'o_arafa_go o_' + kind, document.body);
    layer.style.top = top + 'px';
    layer.setAttribute('aria-hidden', 'true');
    var veil = make('div', 'o_veil', layer), box = make('div', 'o_frame', layer), pic = make('div', 'o_photo', box), src = img.currentSrc || img.src;
    // What carries on around a photo that doesn't fill its frame (lfit.js) fades into the white of the product page
    if (frame.style.backgroundImage || frame.style.backgroundColor) {
      var rest = make('div', 'o_rest', box);
      rest.style.cssText = 'position: absolute; inset: 0; background: ' + frame.style.backgroundColor + ' ' + frame.style.backgroundImage + ' 0 0 / 100% 100%';
      box.insertBefore(rest, pic);
      rest.animate({ opacity: [1, 0] }, { duration: GROW * 0.7, easing: 'ease-in', fill: 'both' });
    }
    // In a box of its own: the theme forbids transforms on pictures on phones
    make('img', '', pic).src = src;
    var product = kind === 'product', place = product ? productPlace(fabric) : null;
    var to = product ? place.photo : { x: 0, y: top, w: window.innerWidth, h: window.innerHeight - top };
    var style = getComputedStyle(img), down = (parseFloat(style.objectPosition.split(' ')[1]) || 0) / 100;
    var picFrom = lay(rect(img), img, style.objectFit !== 'contain', style.objectPosition ? down : 0.5);
    var inside = product ? { x: to.x + 1, y: to.y + 1, w: to.w - 2, h: to.h - 2 } : to;
    var picTo = lay(inside, img, !product, product ? 0.5 : down);
    // All in the coordinates of the layer
    [from, to, picFrom, picTo].forEach(function (r) { r.y -= top; });
    box.style.width = to.w + 'px';
    box.style.height = to.h + 'px';
    box.style.left = to.x + 'px';
    box.style.top = to.y + 'px';
    pic.style.width = picTo.w + 'px';
    pic.style.height = picTo.h + 'px';
    // Only transforms, so the movement stays smooth while the browser is busy with the next page
    var frames = [], pics = [];
    Array.from({ length: STEPS + 1 }, function (none, i) {
      var p = ease(i / STEPS), r = mix(from, to, p), q = mix(picFrom, picTo, p), sx = r.w / to.w, sy = r.h / to.h;
      frames.push({ transform: 'translate(' + (r.x - to.x) + 'px, ' + (r.y - to.y) + 'px) scale(' + sx + ', ' + sy + ')' });
      pics.push({ transform: 'translate(' + (q.x - r.x) / sx + 'px, ' + (q.y - r.y) / sy + 'px) scale(' + q.w / sx / picTo.w + ', ' + q.h / sy / picTo.h + ')' });
    });
    box.animate(frames, { duration: GROW, fill: 'both' });
    pic.animate(pics, { duration: GROW, fill: 'both' });
    veil.animate({ opacity: [0, 1] }, { duration: product ? 380 : 460, easing: 'ease-out', fill: 'both' });
    // The words and the shadow of a banner photo fade instead of vanishing
    if (frame.matches('.o_arafa_slide')) {
      var dark = make('div', 'o_was', layer);
      dark.style.cssText = 'left: ' + from.x + 'px; top: ' + from.y + 'px; width: ' + from.w + 'px; height: ' + from.h + 'px; background: ' + getComputedStyle(frame, '::after').backgroundImage;
      dark.animate({ opacity: [1, 0] }, { duration: 420, easing: 'ease-out', fill: 'both' });
      Array.from(frame.querySelectorAll('.o_arafa_slide_label, .o_arafa_slide_title')).forEach(function (el) {
        var s = getComputedStyle(el), r = rect(el), copy = make('div', 'o_was', layer, el.textContent);
        copy.style.cssText = 'left: ' + r.x + 'px; top: ' + (r.y - top) + 'px; width: ' + Math.ceil(r.w + 1) + 'px';
        ['fontFamily', 'fontSize', 'fontWeight', 'lineHeight', 'letterSpacing', 'textTransform', 'color', 'textWrap'].forEach(function (name) { copy.style[name] = s[name]; });
        copy.animate({ opacity: [1, 0], transform: ['none', 'translateY(-10px)'] }, { duration: 260, easing: 'ease-in', fill: 'both' });
      });
    }
    var title = make('div', 'o_name', layer, words.text);
    if (product) {
      title.style.cssText = 'left: ' + place.name.x + 'px; top: ' + (place.name.y - top) + 'px; width: ' + place.name.w + 'px';
      title.animate([{ opacity: 0, transform: 'translateY(14px)' }, { opacity: 1, transform: 'none' }], { duration: 420, delay: 240, easing: 'cubic-bezier(.2, 0, 0, 1)', fill: 'both' });
    } else {
      var start = words.el ? rect(words.el) : null, small = start ? parseFloat(getComputedStyle(words.el).fontSize) / parseFloat(getComputedStyle(title).fontSize) : 1;
      // The same line breaks as in the box
      if (start) { title.style.width = Math.ceil((start.w - 2 * parseFloat(getComputedStyle(words.el).paddingLeft)) / small + 1) + 'px'; }
      var end = rect(title);
      var shift = start ? 'translate(' + (start.x + start.w / 2 - end.x - end.w / 2) + 'px, ' + (start.y + start.h / 2 - end.y - end.h / 2) + 'px) scale(' + small + ')' : 'translateY(20px)';
      title.animate([{ opacity: start ? 1 : 0, transform: shift }, { opacity: 1, transform: 'none' }], { duration: start ? GROW : 420, delay: start ? 0 : 200, easing: 'cubic-bezier(.3, .1, .1, 1)', fill: 'both' });
      // A slow drift, so a long wait never looks frozen
      pic.animate({ scale: ['1', '1.07'] }, { duration: 7000, delay: GROW, easing: 'ease-out', fill: 'forwards' });
    }
    document.body.classList.add('o_arafa_going');
    going = { layer: layer, timer: setTimeout(function () { back(true); }, 15000) };
    var path = new URL(href).pathname, all = read(FROM) || {};
    keep(KEPT, { at: Date.now(), kind: kind, path: path, img: new URL(src, window.location.href).href, down: down, text: words.text });
    // For the way back
    origin = { el: frame, path: path };
    var what = ['.o_arafa_ccard', '.o_arafa_slide'].filter(function (s) { return frame.matches(s); })[0] || '.o_arafa_card_media';
    all[path] = { path: window.location.pathname, what: what, href: href };
    keep(FROM, all);
  }
  // The next page never came, or this page is shown again
  function back(slowly) {
    if (!going) { return; }
    var layer = going.layer;
    clearTimeout(going.timer);
    going = null;
    document.body.classList.remove('o_arafa_going');
    if (!slowly) { layer.remove(); return; }
    layer.animate({ opacity: [1, 0] }, { duration: 250, fill: 'forwards' }).onfinish = function () { layer.remove(); };
  }
  document.addEventListener('click', function (ev) {
    if (ev.defaultPrevented || ev.button || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) { return; }
    var link = ev.target.closest ? ev.target.closest('a[href]') : null;
    if (!link || going || calm() || editing()) { return; }
    if (link.target ? link.target !== '_self' : false) { return; }
    if (link.origin !== window.location.origin) { return; }
    if (link.pathname + link.search === window.location.pathname + window.location.search) { return; }
    wrap = document.getElementById('wrapwrap');
    var img, spot, name;
    if (link.matches('.o_arafa_ccard, .o_arafa_slide')) {
      img = link.querySelector('img');
      if (!img) { return; }
      if (!img.naturalWidth) { return; }
      name = link.querySelector('.o_arafa_ccard_name');
      leave('category', img, link, { text: (name || link.querySelector('.o_arafa_slide_label') || link).textContent.trim(), el: name }, link.href);
      return;
    }
    spot = link.closest('.o_arafa_card, .o_tile, .o_arafa_lbox');
    if (!spot) { return; }
    img = spot.querySelector('.o_arafa_card_media img, .o_pic img, .o_arafa_lbox_pic img');
    if (!img) { return; }
    if (!img.naturalWidth) { return; }
    name = spot.querySelector('h3, b, .o_arafa_lbox_name');
    var price = spot.querySelector('.o_arafa_price b, .o_price strong, .o_arafa_lbox_price:not([hidden])');
    leave('product', img, img.parentNode, { text: name ? name.textContent.trim() : '' }, link.href, price ? /\/\s*m\s*$/.test(price.textContent.trim()) : false);
    if (link.matches('.o_arafa_search *')) { if (window.o_arafa_search_close) { window.o_arafa_search_close(); } }
  });
  window.addEventListener('pageshow', function (ev) { if (ev.persisted) { back(); } });

  // ---- Arriving ---------------------------------------------------------
  // Browsers with page transitions carry the photo over by themselves, but only for our own movement
  // A transition the browser gives up on is no error: the page simply opens
  function quiet(t) { [t.ready, t.finished].forEach(function (p) { p.catch(function () { return; }); }); }
  window.addEventListener('pageswap', function (ev) {
    if (!ev.viewTransition) { return; }
    quiet(ev.viewTransition);
    if (going) { return; }
    if (!returning(ev.activation)) { ev.viewTransition.skipTransition(); }
  });

  // ---- Going back: the page shrinks into the photo it came from ---------
  // A swipe from the edge of the screen already has the phone's own movement
  var edge = 0;
  document.addEventListener('touchstart', function (ev) {
    var x = ev.touches[0].clientX;
    edge = over(Math.min(x, window.innerWidth - x), 36) ? 0 : Date.now();
  }, { passive: true, capture: true });
  function returning(act) {
    if (!act || calm() || editing()) { return false; }
    if (act.navigationType !== 'traverse' || !act.entry) { return false; }
    if (over(2500, Date.now() - edge)) { return false; }
    var from = (read(FROM) || {})[window.location.pathname];
    if (!from) { return false; }
    if (new URL(act.entry.url).pathname !== from.path) { return false; }
    var photo = document.querySelector('#o-carousel-product .o_carousel_product_outer');
    // The photo when it is in view, otherwise the whole page
    if (!(photo ? visible(photo) : false)) {
      document.documentElement.classList.add('o_arafa_shrink');
      setTimeout(function () { document.documentElement.classList.remove('o_arafa_shrink'); }, 1000);
    }
    keep(BACK, { path: window.location.pathname, what: from.what, href: from.href });
    return true;
  }
  // The photo on this page that led there
  function source(info) {
    var el = origin ? (origin.path === info.path ? origin.el : null) : null;
    if (el ? el.isConnected : false) { return el; }
    var links = Array.from(document.querySelectorAll(info.what)).filter(function (a) { return a.pathname === info.path; });
    var same = links.filter(function (a) { return a.href === info.href; });
    return (same.length ? same : links).filter(visible)[0] || null;
  }
  window.addEventListener('pagereveal', function (ev) {
    var info = read(BACK), t = ev.viewTransition;
    drop(BACK);
    // This page may have been kept as it was left, with the photo still open
    back();
    if (!t) { return; }
    quiet(t);
    if (!info) { return; }
    var el = source(info), root = document.documentElement;
    if (!(el ? visible(el) : false)) { t.skipTransition(); return; }
    root.classList.add('o_arafa_return');
    document.body.classList.add('o_arafa_going');
    el.style.viewTransitionName = 'arafa-photo';
    // The name of a category box waits in its place, instead of shrinking along in huge letters
    var label = el.querySelector('.o_arafa_ccard_name');
    if (label) { label.style.viewTransitionName = 'arafa-label'; }
    function tidy() {
      el.style.viewTransitionName = '';
      if (label) { label.style.viewTransitionName = ''; }
      root.classList.remove('o_arafa_return');
      document.body.classList.remove('o_arafa_going');
    }
    t.finished.then(tidy, tidy);
  });
  var came = read(KEPT);
  drop(KEPT);
  if (!came) { return; }
  if (came.path !== window.location.pathname || over(Date.now() - came.at, 30000)) { return; }
  if (came.kind === 'product') {
    // The small photo stands in until the large one is there. Odoo draws the photos a second time once the
    // page runs, so it stays until another colour or size is chosen.
    var style = make('style', '', document.head, '#wrapwrap #o-carousel-product .carousel-item:first-child { background: #fff url("' + came.img + '") center / contain no-repeat !important; }');
    document.addEventListener('change', function (ev) { if (ev.target.closest('#product_detail')) { style.remove(); } });
    return;
  }
  function uncover() {
    var layer = make('div', 'o_arafa_go o_category', document.body), box = make('div', 'o_frame', layer), pic = make('img', 'o_photo', box);
    layer.setAttribute('aria-hidden', 'true');
    layer.style.top = (window.matchMedia('(min-width: 992px)').matches ? 71 : 65) + 'px';
    pic.src = came.img;
    pic.style.cssText = 'width: 100%; height: 100%; object-fit: cover; object-position: 50% ' + came.down * 100 + '%';
    make('div', 'o_name', layer, came.text);
    layer.style.pointerEvents = 'none';
    layer.animate({ opacity: [1, 0] }, { duration: 420, easing: 'ease-in-out', fill: 'forwards' }).onfinish = function () { layer.remove(); };
  }
  // Only the first time: the page is revealed again when somebody comes back to it
  if ('onpagereveal' in window) {
    window.addEventListener('pagereveal', function (ev) { if (!ev.viewTransition) { uncover(); } }, { once: true });
  } else { uncover(); }
})();
