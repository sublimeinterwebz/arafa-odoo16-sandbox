(function () {
  // Phone header: keep the bag, with its live count, next to the menu button
  function init() {
    var toggler = document.querySelector('#top .navbar-toggler');
    if (!toggler) { return; }
    if (document.querySelector('.o_arafa_bag')) { return; }
    var qty = document.querySelector('#top .my_cart_quantity');
    var bag = document.createElement('a'), icon = document.createElement('i'), n = document.createElement('span');
    function count() { n.textContent = qty ? (qty.textContent.trim() || '0') : '0'; }
    bag.href = '/shop/cart';
    bag.className = 'o_arafa_bag';
    bag.setAttribute('aria-label', 'Shopping bag');
    icon.className = 'fa fa-shopping-bag';
    bag.appendChild(icon);
    bag.appendChild(n);
    count();
    toggler.parentNode.insertBefore(bag, toggler);
    if (qty) { new MutationObserver(count).observe(qty, { childList: true, characterData: true, subtree: true }); }
  }
  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', init); } else { init(); }
})();
