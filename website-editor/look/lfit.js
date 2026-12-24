// Product photos come in every shape, the frame of a card is always the same. A photo is shown as large as it goes
// while the whole product stays in view. Where the photo then ends, its own background carries on.
(function () {
  if (window.o_arafa_fit) { return; }
  var SEEN = 72, ROOM = 0.05, MANY = 18;
  function over(a, b) { return Math.sign(a - b) === 1; }
  function between(v, low, high) { return Math.max(low, Math.min(high, v)); }
  function sheet(w, h) {
    var c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    return c;
  }
  // Finds the background and the product in a photo
  function read(img) {
    var iw = img.naturalWidth, ih = img.naturalHeight, k = SEEN / Math.max(iw, ih);
    var w = Math.max(8, Math.round(iw * k)), h = Math.max(8, Math.round(ih * k)), pen = sheet(w, h).getContext('2d', { willReadFrequently: true });
    pen.fillStyle = '#fff';
    pen.fillRect(0, 0, w, h);
    pen.drawImage(img, 0, 0, w, h);
    var data = pen.getImageData(0, 0, w, h).data;
    function at(x, y) { var i = (y * w + x) * 4; return [data[i], data[i + 1], data[i + 2]]; }
    function middle(list) { return [0, 1, 2].map(function (c) { return list.map(function (p) { return p[c]; }).sort(function (a, b) { return a - b; })[list.length >> 1]; }); }
    // The background as seen in the four corners
    function corner(x, y) {
      var list = [];
      [0, 1, 2, 3].forEach(function (a) { [0, 1, 2, 3].forEach(function (b) { list.push(at(x ? w - 1 - a : a, y ? h - 1 - b : b)); }); });
      return middle(list);
    }
    var c = [corner(0, 0), corner(1, 0), corner(0, 1), corner(1, 1)];
    function apart(p, x, y) {
      var u = x / (w - 1), v = y / (h - 1);
      return Math.max.apply(null, [0, 1, 2].map(function (i) {
        return Math.abs(p[i] - ((c[0][i] * (1 - u) + c[1][i] * u) * (1 - v) + (c[2][i] * (1 - u) + c[3][i] * u) * v));
      }));
    }
    var x, y, rows = [], cols = [], ring = 0, plain = 0;
    for (y = 0; y !== h; y++) {
      for (x = 0; x !== w; x++) {
        var off = over(apart(at(x, y), x, y), MANY);
        if (off) { rows[y] = (rows[y] || 0) + 1; cols[x] = (cols[x] || 0) + 1; }
        if ([0, w - 1].includes(x) || [0, h - 1].includes(y)) { ring++; if (!off) { plain++; } }
      }
    }
    function span(list, n) {
      var a = 0, b = n - 1;
      while (a !== n) { if (over(list[a] || 0, 1)) { break; } a++; }
      while (over(b, a)) { if (over(list[b] || 0, 1)) { break; } b--; }
      return a === n ? null : [a / n, (b + 1) / n];
    }
    var across = span(cols, w), down = span(rows, h);
    var ends = [at(0, 0), at(w - 1, 0), at(0, h - 1), at(w - 1, h - 1)];
    function light(p) { return over(Math.min.apply(null, p), 236); }
    // One light colour all round, so any gap can simply have that colour
    var even = c.every(light) ? c.every(function (p) { return over(7, Math.max.apply(null, p.map(function (v, i) { return Math.abs(v - c[0][i]); }))); }) : false;
    // A left and a right half, such as a fabric beside its colour card, are no background
    var halves = [[0, 1], [2, 3]].every(function (e) { return [0, 1, 2].some(function (i) { return over(Math.abs(c[e[0]][i] - c[e[1]][i]), 40); }); });
    return { plain: halves ? 0 : plain / ring, across: across, down: down, cut: ends.every(light), even: even, tone: c[0] };
  }
  function fit(img) {
    // Only the shape of the frame counts, so a photo in a closed tab is right as well
    var frame = img.parentNode, shape = getComputedStyle(frame).aspectRatio.split('/').map(parseFloat);
    var fw = 300, fh = shape[0] ? 300 * (shape[1] || 1) / shape[0] : 0, iw = img.naturalWidth, ih = img.naturalHeight;
    ['left', 'top', 'width', 'height', 'right', 'bottom', 'maxWidth', 'maskImage', 'webkitMaskImage'].forEach(function (n) { img.style[n] = ''; });
    frame.style.backgroundImage = frame.style.backgroundColor = '';
    if (!(fw * fh * iw * ih)) { return null; }
    var see;
    try { see = read(img); } catch (e) { return null; }
    var small = Math.min(fw / iw, fh / ih), large = Math.max(fw / iw, fh / ih), solid = see.even;
    if (!see.across || !see.down) { return see; }
    if (over(0.72, see.plain)) {
      // A product cut out right to its edges is shown whole on white, and so is a photo that would lose a third or more.
      // Other rooms and patterns fill the frame.
      if (!(see.cut ? over(see.plain, 0.4) : false)) { if (!over(0.65, small / large)) { return see; } }
      see.across = see.down = [0, 1];
      see.tone = [255, 255, 255];
      solid = true;
    }
    var bw = (see.across[1] - see.across[0]) * iw, bh = (see.down[1] - see.down[0]) * ih;
    var k = between(Math.min(fw * (1 - 2 * ROOM) / bw, fh * (1 - 2 * ROOM) / bh), solid ? small * (1 - 2 * ROOM) : small, large);
    var w = iw * k, h = ih * k;
    // The product in the middle, but never a gap beside a photo that can fill the frame
    function place(room, size, part) {
      var free = room - size, want = room / 2 - (part[0] + part[1]) / 2 * size;
      return between(want, Math.min(0, free), Math.max(0, free));
    }
    var x = place(fw, w, see.across), y = place(fh, h, see.down);
    img.style.maxWidth = 'none';
    img.style.right = img.style.bottom = 'auto';
    img.style.left = x / fw * 100 + '%';
    img.style.top = y / fh * 100 + '%';
    img.style.width = w / fw * 100 + '%';
    img.style.height = h / fh * 100 + '%';
    var up = over(fh - h, 0.5), side = over(fw - w, 0.5);
    if (solid) {
      frame.style.backgroundColor = 'rgb(' + see.tone.join(', ') + ')';
    } else if (up || side) {
      // The outer rows of the photo, softened, on both sides of it
      var c = sheet(24, 24), pen = c.getContext('2d'), cut, thin = Math.max(1, Math.round((up ? ih : iw) / 80));
      pen.fillStyle = '#fff';
      pen.fillRect(0, 0, 24, 24);
      if (up) {
        cut = Math.round((y + h / 2) / fh * 24);
        var one = sheet(3, 2), p1 = one.getContext('2d');
        p1.drawImage(img, 0, 0, iw, thin, 0, 0, 3, 1);
        p1.drawImage(img, 0, ih - thin, iw, thin, 0, 1, 3, 1);
        pen.drawImage(one, 0, 0, 3, 1, 0, 0, 24, cut);
        pen.drawImage(one, 0, 1, 3, 1, 0, cut, 24, 24 - cut);
      } else {
        cut = Math.round((x + w / 2) / fw * 24);
        var two = sheet(2, 3), p2 = two.getContext('2d');
        p2.drawImage(img, 0, 0, thin, ih, 0, 0, 1, 3);
        p2.drawImage(img, iw - thin, 0, thin, ih, 1, 0, 1, 3);
        pen.drawImage(two, 0, 0, 1, 3, 0, 0, cut, 24);
        pen.drawImage(two, 1, 0, 1, 3, cut, 0, 24 - cut, 24);
      }
      frame.style.backgroundImage = 'url(' + c.toDataURL() + ')';
      frame.style.backgroundSize = '100% 100%';
      var soft = 'linear-gradient(' + (up ? '180deg' : '90deg') + ', transparent, #000 4%, #000 96%, transparent)';
      img.style.webkitMaskImage = soft;
      img.style.maskImage = soft;
    }
    see.zoom = k / large;
    return see;
  }
  window.o_arafa_fit = fit;
  // Every photo of a card or search result, also one that comes later or changes with the colour
  document.addEventListener('load', function (ev) {
    if (ev.target.matches ? ev.target.matches('.o_arafa_card_media img, .o_tile .o_pic img') : false) { fit(ev.target); }
  }, true);
})();
