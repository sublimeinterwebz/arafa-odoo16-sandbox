(function () {
  // The description starts open; shoppers can still fold it
  var body = document.getElementById('collapseEcommDesc');
  var head = document.querySelector('#headingEcommDesc .accordion-button');
  if (body) { body.classList.add('show'); }
  if (head) { head.classList.remove('collapsed'); head.setAttribute('aria-expanded', 'true'); }
  // Colour photos on options that only have a code
  document.querySelectorAll('[data-ar-swatch]').forEach(function (el) {
    var input = document.querySelector('#product_detail input[data-value_id="' + el.dataset.arSwatch + '"]');
    if (!input) { return; }
    var img = document.createElement('img');
    img.src = el.dataset.src;
    img.alt = '';
    input.parentNode.querySelector('.radio_input_value').prepend(img);
  });
  // Colour squares: name the chosen one next to the heading
  document.querySelectorAll('#product_detail .variant_attribute').forEach(function (li) {
    if (!li.querySelector('.css_attribute_color')) { return; }
    var name = document.createElement('span');
    name.className = 'o_arafa_chosen';
    function show() {
      var input = li.querySelector('input:checked');
      name.textContent = input ? input.dataset.value_name : '';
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
