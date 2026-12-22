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
})();
