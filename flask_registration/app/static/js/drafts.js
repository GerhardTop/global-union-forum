/*
  Drafts in the browser (sessions, decision Gerhard 17 December 2026; docs in
  CLAUDE.md, "Sessies"). What someone types in a field with data-draft="<name>"
  is kept in localStorage while typing, per member, per page and per field, and
  is back in the field after a reload or after signing in again. No text on the
  screen says so (T4).

  Gone:
  - after posting: a submit notes the keys; the next page for the same member
    removes them, unless that page is the login page (the session ran out and
    the post did not happen; app/sessions.py);
  - after Cancel: an element with data-draft-cancel removes the drafts of its form;
  - after signing out, also automatically: every page for a visitor removes all
    drafts, except the login page and the page in which the session just ran
    out (<body data-draft-keep>), so the same member gets them back after
    signing in; another member never sees them (the key holds the member id).

  <body data-draft-user="<id or empty>" data-draft-keep> comes from base.html,
  which loads this file right after <body> (not deferred).
  issues/new.html keeps its whole form with GuDrafts.key/get/set/remove/sent.
  Every use of localStorage is in try/catch (private windows, full storage).
*/
(function () {
  var PREFIX = 'guf.draft.';
  var SENT = 'guf.draft-sent';
  var body = document.body;
  var user = body ? (body.getAttribute('data-draft-user') || '') : '';
  var keep = body ? body.hasAttribute('data-draft-keep') : false;

  function store() {
    try { return window.localStorage; } catch (e) { return null; }
  }
  function keys() {
    var s = store(), out = [];
    if (!s) return out;
    try { for (var i = 0; i < s.length; i++) out.push(s.key(i)); } catch (e) {}
    return out;
  }
  function get(key) {
    var s = store();
    try { return s ? s.getItem(key) : null; } catch (e) { return null; }
  }
  function set(key, value) {
    var s = store();
    try { if (s) s.setItem(key, value); } catch (e) {}
  }
  function remove(key) {
    var s = store();
    try { if (s) s.removeItem(key); } catch (e) {}
  }
  function key(name) {
    return PREFIX + user + '.' + location.pathname + '.' + name;
  }
  function sent(k) {
    var list;
    try { list = JSON.parse(get(SENT) || '[]'); } catch (e) { list = []; }
    if (list.indexOf(k) < 0) list.push(k);
    set(SENT, JSON.stringify(list));
  }

  // Clean up first. The whole-form draft of issues/new.html used to be kept
  // under its own key, outside these rules: gone.
  keys().forEach(function (k) { if (k && k.indexOf('guf-new-issue-') === 0) remove(k); });
  if (!user) {
    if (!keep) {
      keys().forEach(function (k) { if (k && k.indexOf(PREFIX) === 0) remove(k); });
    }
    // On the login page the post did not happen: the drafts stay, the note of
    // what was sent goes, so signing in does not remove them.
    remove(SENT);
  } else {
    var mine = PREFIX + user + '.';
    keys().forEach(function (k) { if (k && k.indexOf(PREFIX) === 0 && k.indexOf(mine) !== 0) remove(k); });
    if (!keep) {
      var done;
      try { done = JSON.parse(get(SENT) || '[]'); } catch (e) { done = []; }
      done.forEach(function (k) { if (k && k.indexOf(mine) === 0) remove(k); });
      remove(SENT);
    }
  }

  window.GuDrafts = { key: key, get: get, set: set, remove: remove, sent: sent, user: user };
  if (!user) return;

  function fieldKey(el) { return key(el.getAttribute('data-draft')); }

  // Back in the field, once the page and its own scripts are there (this file
  // is loaded at the top of <body>, so issues/new.html can use GuDrafts): only
  // where the field still holds what the page brought (empty, or the current
  // text when revising), so a value the server sent back after an error wins.
  function restore() {
    document.querySelectorAll('[data-draft]').forEach(function (el) {
      var text = get(fieldKey(el));
      if (text === null || text === el.value || el.value !== el.defaultValue) return;
      el.value = text;
      var hidden = el.closest('[hidden][data-draft-reveal]');
      if (hidden) hidden.hidden = false;
      var details = el.closest('details');
      if (details && !details.open) details.open = true;
      el.dispatchEvent(new Event('input', { bubbles: true }));
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', restore);
  else restore();

  document.addEventListener('input', function (e) {
    var el = e.target;
    if (!el || !el.hasAttribute || !el.hasAttribute('data-draft')) return;
    if (el.value === el.defaultValue || !el.value.trim()) remove(fieldKey(el));
    else set(fieldKey(el), el.value);
  });
  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (!form.querySelectorAll) return;
    form.querySelectorAll('[data-draft]').forEach(function (el) { sent(fieldKey(el)); });
  });
  document.addEventListener('click', function (e) {
    var cancel = e.target.closest && e.target.closest('[data-draft-cancel]');
    if (!cancel) return;
    var form = cancel.closest('form') || document;
    form.querySelectorAll('[data-draft]').forEach(function (el) { remove(fieldKey(el)); });
    if (form.getAttribute && form.getAttribute('data-draft-key')) remove(key(form.getAttribute('data-draft-key')));
  });
})();
