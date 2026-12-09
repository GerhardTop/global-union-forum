/* Step 1t (A2, docs/design/zoeken-filteren.html): the filter of Have your
   say. A choice of area, country or order works at once (the form is sent);
   the search field on Enter. Show more fetches the next 25 and puts them
   under the list without a new page, and the address follows. Without
   JavaScript the button Search and the link Show more do the same. */
(function () {
  'use strict';
  var form = document.querySelector('[data-issue-filter]');
  if (form) {
    form.addEventListener('change', function (e) {
      var t = e.target;
      // The country combo sends its value in a hidden field (static/js/combo.js).
      if (t.tagName === 'SELECT' || (t.type === 'hidden' && t.name === 'land')) form.submit();
    });
    // Clearing the country field (combo.js clears the hidden value on blur, without an event).
    var hiddenCountry = null;
    var countryInput = form.querySelector('#issueCountry');
    if (countryInput) {
      var start = null;
      countryInput.addEventListener('focus', function () {
        hiddenCountry = form.querySelector('input[type="hidden"][name="land"]');
        start = hiddenCountry ? hiddenCountry.value : null;
      });
      countryInput.addEventListener('blur', function () {
        window.setTimeout(function () {
          if (hiddenCountry && start && hiddenCountry.value === '') form.submit();
        }, 0);
      });
    }
  }

  function more(link) {
    link.addEventListener('click', function (e) {
      e.preventDefault();
      var list = document.querySelector('[data-issue-list]');
      var href = link.getAttribute('href');
      fetch(href, {credentials: 'same-origin'}).then(function (r) { return r.text(); }).then(function (text) {
        var doc = new DOMParser().parseFromString(text, 'text/html');
        var newList = doc.querySelector('[data-issue-list]');
        if (!list || !newList) { window.location.href = href; return; }
        var before = list.children.length;
        var items = Array.prototype.slice.call(newList.children, before);
        items.forEach(function (li) { list.appendChild(document.importNode(li, true)); });
        var box = document.querySelector('[data-issue-more]');
        var newBox = doc.querySelector('[data-issue-more]');
        if (box) {
          if (newBox) {
            box.replaceWith(document.importNode(newBox, true));
            var next = document.querySelector('[data-issue-more-link]');
            if (next) more(next);
          } else {
            box.remove();
          }
        }
        window.history.replaceState(null, '', href);
        var first = items.length ? list.children[before].querySelector('a.gu-issuelist__titlelink') : null;
        if (first) first.focus();
      }).catch(function () { window.location.href = href; });
    });
  }
  var link = document.querySelector('[data-issue-more-link]');
  if (link) more(link);
})();
