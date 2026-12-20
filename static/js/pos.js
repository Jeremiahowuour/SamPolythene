document.addEventListener('DOMContentLoaded', function () {
  var search = document.getElementById('pos-search');
  var products = document.querySelectorAll('[data-pos-product]');
  var count = document.getElementById('pos-search-count');
  var empty = document.getElementById('pos-no-results');

  if (!search || !count) {
    return;
  }

  function filterProducts() {
    var query = search.value.trim().toLocaleLowerCase();
    var visibleCount = 0;

    products.forEach(function (product) {
      var searchableText = (product.getAttribute('data-search') || '').toLocaleLowerCase();
      var matches = searchableText.indexOf(query) !== -1;
      product.hidden = !matches;
      if (matches) {
        visibleCount += 1;
      }
    });

    count.textContent = visibleCount + (visibleCount === 1 ? ' product found' : ' products found');
    if (empty) {
      empty.hidden = visibleCount > 0;
    }
  }

  search.addEventListener('input', filterProducts);
});
