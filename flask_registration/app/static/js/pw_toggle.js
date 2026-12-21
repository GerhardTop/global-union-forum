// The eye button in a password field (templates/_pw_toggle.html): shows or
// hides the password; aria-pressed and the label follow the state
// ("Show password", after a click "Hide password").
(function () {
  document.addEventListener('click', function (e) {
    var btn = e.target.closest && e.target.closest('.gu-pw-toggle');
    if (!btn) return;
    var input = btn.closest('.gu-pw-wrap').querySelector('input');
    var show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    btn.classList.toggle('is-visible', show);
    btn.setAttribute('aria-pressed', show ? 'true' : 'false');
    var label = show ? btn.dataset.labelHide : btn.dataset.labelShow;
    if (label) btn.setAttribute('aria-label', label);
  });
})();
