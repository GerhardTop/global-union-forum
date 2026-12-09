/* Step 1t (D, docs/design/discussie-sorteren.html): the order of a
   discussion works at once on a choice; the i button opens and closes its
   explanation on a click (also where cockpit.js is not loaded), Escape
   closes it. Without JavaScript the button Sort and the tooltip on focus. */
(function () {
  'use strict';
  document.querySelectorAll('form[data-discsort]').forEach(function (form) {
    var select = form.querySelector('select');
    if (select) select.addEventListener('change', function () { form.submit(); });
    var wrap = form.querySelector('.gu-discsort__info');
    if (!wrap || window.__guAiTip) return;   // cockpit.js handles [data-ai-tip] on the issue pages
    var btn = wrap.querySelector('button');
    btn.addEventListener('click', function () {
      var open = !wrap.classList.contains('is-open');
      wrap.classList.toggle('is-open', open);
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && wrap.classList.contains('is-open')) {
        wrap.classList.remove('is-open');
        btn.setAttribute('aria-expanded', 'false');
      }
    });
  });
})();
