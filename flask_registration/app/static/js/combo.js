/* Step 1r (D, docs/design/familietest-2.html A): a country field to type in.
   Every <select data-combo> becomes an ARIA 1.2 combobox with a listbox,
   without a library. Typing filters to the choices with a word that starts
   with the typed text (case and accents do not matter); the arrow keys move,
   Enter or a click chooses, Escape closes. "Prefer not to say" stays a
   choice. The form sends the value of the chosen option (the ISO2 code) in a
   hidden field with the name of the select. Without JavaScript the plain
   select stays. */
(function () {
  'use strict';

  function plain(text) {
    return text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  }

  // The start of every word: after the start, a space, a hyphen, a bracket or a slash.
  function wordStart(name, query) {
    if (!query) return 0;
    var at = name.indexOf(query);
    while (at !== -1) {
      if (at === 0 || /[\s\-(\/'’.,]/.test(name.charAt(at - 1))) return at;
      at = name.indexOf(query, at + 1);
    }
    return -1;
  }

  function enhance(select, index) {
    // Once per select, also when a page loads this script twice (two forms with a country).
    if (select.dataset.comboReady) return;
    select.dataset.comboReady = '1';
    var label = select.id ? document.querySelector('label[for="' + select.id + '"]') : null;
    var options = Array.prototype.filter.call(select.options, function (o) { return o.value !== ''; })
      .map(function (o) { return {value: o.value, text: o.textContent.trim(), plain: plain(o.textContent.trim())}; });
    var chosen = select.value;

    var wrap = document.createElement('div');
    wrap.className = 'gu-combo';
    var input = document.createElement('input');
    var listId = (select.id || 'gu-combo-' + index) + '-list';
    input.type = 'text';
    input.className = select.dataset.comboClass || 'gu-input';
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-expanded', 'false');
    input.setAttribute('aria-controls', listId);
    input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('autocomplete', 'off');
    input.spellcheck = false;
    // Only with data-combo-placeholder (the country filter of Have your say): the text of
    // the empty choice ("All") as placeholder, visible while nothing is chosen.
    if (select.hasAttribute('data-combo-placeholder')) {
      for (var e = 0; e < select.options.length; e++) {
        if (select.options[e].value === '') { input.placeholder = select.options[e].textContent.trim(); break; }
      }
    }
    var list = document.createElement('ul');
    list.className = 'gu-combo__list';
    list.id = listId;
    list.setAttribute('role', 'listbox');
    if (label) list.setAttribute('aria-label', label.textContent.trim());
    list.hidden = true;
    var hidden = document.createElement('input');
    hidden.type = 'hidden';
    hidden.name = select.name;
    hidden.value = chosen;

    // The label points to the combobox now; the select leaves the form.
    if (select.id) {
      input.id = select.id;
      select.id = select.id + '-select';
    }
    select.removeAttribute('name');
    select.hidden = true;
    select.disabled = true;
    wrap.appendChild(input);
    wrap.appendChild(list);
    select.parentNode.insertBefore(wrap, select);
    wrap.appendChild(hidden);

    function textOf(value) {
      for (var i = 0; i < options.length; i++) if (options[i].value === value) return options[i].text;
      return '';
    }
    input.value = textOf(chosen);

    var shown = [], active = -1;

    function close() {
      list.hidden = true;
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
      active = -1;
    }

    function setActive(i) {
      var items = list.children;
      if (active >= 0 && items[active]) {
        items[active].classList.remove('is-active');
        items[active].setAttribute('aria-selected', 'false');
      }
      active = i;
      if (active >= 0 && items[active]) {
        items[active].classList.add('is-active');
        items[active].setAttribute('aria-selected', 'true');
        input.setAttribute('aria-activedescendant', items[active].id);
        items[active].scrollIntoView({block: 'nearest'});
      } else {
        input.removeAttribute('aria-activedescendant');
      }
    }

    function render(query) {
      var q = plain(query.trim());
      list.textContent = '';
      shown = [];
      options.forEach(function (o) {
        var at = wordStart(o.plain, q);
        if (q && at === -1) return;
        shown.push(o);
        var li = document.createElement('li');
        li.className = 'gu-combo__opt';
        li.id = listId + '-' + shown.length;
        li.setAttribute('role', 'option');
        li.setAttribute('aria-selected', 'false');
        if (q) {
          // The same characters as in the name, so the mark sits on the typed part.
          li.appendChild(document.createTextNode(o.text.slice(0, at)));
          var mark = document.createElement('mark');
          mark.textContent = o.text.slice(at, at + q.length);
          li.appendChild(mark);
          li.appendChild(document.createTextNode(o.text.slice(at + q.length)));
        } else {
          li.textContent = o.text;
        }
        li.addEventListener('mousedown', function (e) { e.preventDefault(); });
        li.addEventListener('click', function () { choose(o); });
        list.appendChild(li);
      });
      list.hidden = !shown.length;
      input.setAttribute('aria-expanded', shown.length ? 'true' : 'false');
      active = -1;
      if (q && shown.length) setActive(0);
    }

    function choose(o) {
      chosen = o.value;
      hidden.value = o.value;
      input.value = o.text;
      close();
      hidden.dispatchEvent(new Event('change', {bubbles: true}));
    }

    input.addEventListener('input', function () { render(input.value); });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (list.hidden) { render(input.value === textOf(chosen) ? '' : input.value); }
        if (!shown.length) return;
        var next = e.key === 'ArrowDown' ? active + 1 : active - 1;
        setActive(Math.max(0, Math.min(shown.length - 1, next < 0 && active === -1 ? shown.length - 1 : next)));
      } else if (e.key === 'Enter') {
        if (!list.hidden && active >= 0) {
          e.preventDefault();
          choose(shown[active]);
        }
      } else if (e.key === 'Escape') {
        if (!list.hidden) {
          e.preventDefault();
          input.value = textOf(chosen);
          close();
        }
      }
    });
    input.addEventListener('blur', function () {
      var typed = plain(input.value.trim());
      if (!typed) {
        chosen = '';
        hidden.value = '';
      } else {
        var exact = options.filter(function (o) { return o.plain === typed; })[0];
        if (exact) { chosen = exact.value; hidden.value = exact.value; }
        input.value = textOf(chosen);
      }
      close();
    });
  }

  Array.prototype.forEach.call(document.querySelectorAll('select[data-combo]'), enhance);
})();
