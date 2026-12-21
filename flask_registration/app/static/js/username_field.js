/*
  The username on the sign-up form and after signing up with Google
  (templates/_username_field.html). One text under the field at a time:
  the grey hint, or the red error in its place. guUsername.check(input)
  checks an empty field and the format (the sign-up form calls it in its
  own check before sending); on a form with data-username-submit it runs
  before sending too. On leaving the field the server says whether the
  name is free; an answer about a name no longer in the field is ignored.
  The server stays the safety net.
*/
(function () {
  var FORMAT = /^[A-Za-z0-9_-]{3,20}$/;

  function parts(input) {
    return { hint: document.getElementById(input.id + 'Hint'), error: document.getElementById(input.id + 'Error') };
  }

  function show(input, text) {
    var p = parts(input);
    var bad = Boolean(text);
    if (bad) p.error.textContent = text;
    p.error.style.display = bad ? '' : 'none';
    if (p.hint) p.hint.style.display = bad ? 'none' : '';
    input.classList.toggle('gu-input--error', bad);
  }

  // True when the field is fine; otherwise shows the error and returns false.
  function check(input) {
    var value = input.value.trim();
    var text = !value ? input.dataset.msgEmpty : (!FORMAT.test(value) ? input.dataset.msgFormat : '');
    show(input, text);
    return !text;
  }

  window.guUsername = { check: check, show: show };

  document.querySelectorAll('input[data-username-field]').forEach(function (input) {
    input.addEventListener('blur', function () {
      var value = input.value.trim();
      if (!value) { show(input, ''); return; }
      fetch(input.dataset.checkUrl, { method: 'POST', body: new URLSearchParams({ username: value }) })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (input.value.trim() !== value) return;   // typed on since: an old answer
          var key = { format: 'msgFormat', blacklisted: 'msgBlacklisted', taken: 'msgTaken' }[data.reason] || 'msgFormat';
          show(input, data.ok ? '' : input.dataset[key]);
        })
        .catch(function () { /* the server checks again when sending */ });
    });
    input.addEventListener('input', function () {
      if (parts(input).error.style.display !== 'none') show(input, '');
    });
    var form = input.form;
    if (form && form.hasAttribute('data-username-submit')) {
      form.addEventListener('submit', function (e) {
        if (!check(input)) {
          e.preventDefault();
          input.scrollIntoView({ block: 'center' });
          input.focus({ preventScroll: true });
        }
      });
    }
  });
})();
