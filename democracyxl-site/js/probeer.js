/* "Probeer het" (design D2, class Component): three examples, phases that can be
   switched off and renamed, column names, themes and areas, and a preview of
   what a participant sees. The HTML holds the state "Standaard", so without
   JavaScript the block shows that. */
(function () {
  'use strict';
  var root = document.querySelector('[data-probeer]');
  if (!root) return;

  var VOORBEELDEN = {
    std: { fn: ['Voorstellen maken', 'Voorstellen aanpassen', 'Stemmen', 'Samenvattend voorstel', 'Vervolg'], fa: [true, true, true, true, true], k: ['Feiten en achtergrond', 'Discussie', 'Voorstellen'], th: [true, true, true, true, false, false], ge: [true, true, false, false] },
    wp: { fn: ['Aanbevelingen maken', 'Aanbevelingen aanpassen', 'Stemmen', 'Samenvattende aanbeveling', 'Vervolg'], fa: [true, true, true, true, true], k: ['Feiten en achtergrond', 'Dialoog', 'Aanbevelingen'], th: [true, true, true, true, true, true], ge: [true, true, true, true] },
    kort: { fn: ['Ideeën verzamelen', 'Ideeën aanpassen', 'Kiezen', 'Eindvoorstel', 'Wat doen we ermee?'], fa: [true, false, true, false, true], k: ['Achtergrond', 'Gesprek', 'Ideeën'], th: [true, false, false, true, false, false], ge: [true, false, false, false] }
  };
  var KLEUR = ['bg-d', 'bg-b', 'bg-c', 'bg-d', 'bg-b'];
  var TH = ['Wonen', 'Onderwijs', 'Zorg', 'Klimaat', 'Internationale samenwerking', 'Iets heel anders ...'];
  var GE = ['Stad of gemeente', 'Regio', 'Land', 'Wereld'];
  var PAD = ['M9 18h6M10 21h4M8.5 15A6 6 0 1 1 15.5 15c-.8.7-1 1.5-1 3h-5c0-1.5-.2-2.3-1-3z', 'M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4', 'M7 4h10a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V7a3 3 0 0 1 3-3zM8 12.5l3 3 5-6', 'M5 6h14M5 11h14M5 16h7M15 16.5l2 2 3.5-4', 'M5 21V4M5 4h12l-2.5 4L17 12H5'];
  var SVG = 'http://www.w3.org/2000/svg';
  var ZONDER = 'Zonder naam';

  function kopie(v) {
    return { v: v, fn: VOORBEELDEN[v].fn.slice(), fa: VOORBEELDEN[v].fa.slice(), k: VOORBEELDEN[v].k.slice(), th: VOORBEELDEN[v].th.slice(), ge: VOORBEELDEN[v].ge.slice() };
  }
  var s = kopie('std');

  function alle(sel) { return Array.prototype.slice.call(root.querySelectorAll(sel)); }
  function aantalAan() { return s.fa.filter(Boolean).length; }

  function fasePunt(naam, i) {
    var li = document.createElement('li');
    var rond = document.createElement('span');
    rond.className = 'rond r48 ' + KLEUR[i];
    var svg = document.createElementNS(SVG, 'svg');
    svg.setAttribute('class', 'i');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('width', '23');
    svg.setAttribute('height', '23');
    svg.setAttribute('aria-hidden', 'true');
    var pad = document.createElementNS(SVG, 'path');
    pad.setAttribute('d', PAD[i]);
    svg.appendChild(pad);
    rond.appendChild(svg);
    var tekst = document.createElement('span');
    tekst.className = 'zicht__naam';
    tekst.textContent = naam || ZONDER;
    li.appendChild(rond);
    li.appendChild(tekst);
    return li;
  }

  // vanVoorbeeld: also put the names of the example in the fields.
  function toon(vanVoorbeeld) {
    var aan = aantalAan();
    alle('[data-voorbeeld]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-voorbeeld') === s.v)); });
    alle('[data-fase]').forEach(function (b) {
      var i = +b.getAttribute('data-fase');
      b.setAttribute('aria-checked', String(s.fa[i]));
      b.setAttribute('aria-label', 'Fase ' + s.fn[i] + ' gebruiken');
      // The last phase that is on cannot be switched off.
      if (s.fa[i] && aan === 1) b.setAttribute('aria-disabled', 'true'); else b.removeAttribute('aria-disabled');
    });
    alle('[data-fasenaam]').forEach(function (veld) {
      var i = +veld.getAttribute('data-fasenaam');
      if (vanVoorbeeld) veld.value = s.fn[i];
      veld.classList.toggle('is-uit', !s.fa[i]);
    });
    alle('[data-kolom]').forEach(function (veld) { if (vanVoorbeeld) veld.value = s.k[+veld.getAttribute('data-kolom')]; });
    alle('[data-thema]').forEach(function (b) { b.setAttribute('aria-pressed', String(s.th[+b.getAttribute('data-thema')])); });
    alle('[data-gebied]').forEach(function (b) { b.setAttribute('aria-pressed', String(s.ge[+b.getAttribute('data-gebied')])); });

    var zicht = root.querySelector('[data-zicht]');
    zicht.textContent = '';
    s.fn.forEach(function (naam, i) { if (s.fa[i]) zicht.appendChild(fasePunt(naam, i)); });
    alle('[data-kolomnaam]').forEach(function (h) { h.textContent = s.k[+h.getAttribute('data-kolomnaam')] || ZONDER; });

    var th = TH.filter(function (x, i) { return s.th[i]; });
    var ge = GE.filter(function (x, i) { return s.ge[i]; });
    root.querySelector('[data-label]').textContent = [th[0], ge[0], aan === 1 ? '1 fase' : aan + ' fases'].filter(Boolean).join(' · ');
    var filters = root.querySelector('[data-filters]');
    filters.textContent = '';
    th.concat(ge).forEach(function (x) { var span = document.createElement('span'); span.textContent = x; filters.appendChild(span); });
  }

  root.addEventListener('click', function (e) {
    var b = e.target.closest('button');
    if (!b || !root.contains(b)) return;
    if (b.hasAttribute('data-voorbeeld')) { s = kopie(b.getAttribute('data-voorbeeld')); toon(true); return; }
    if (b.hasAttribute('data-fase')) {
      var i = +b.getAttribute('data-fase');
      if (s.fa[i] && aantalAan() === 1) return;
      s.fa[i] = !s.fa[i];
    } else if (b.hasAttribute('data-thema')) {
      s.th[+b.getAttribute('data-thema')] = !s.th[+b.getAttribute('data-thema')];
    } else if (b.hasAttribute('data-gebied')) {
      s.ge[+b.getAttribute('data-gebied')] = !s.ge[+b.getAttribute('data-gebied')];
    } else {
      return;
    }
    s.v = '';
    toon(false);
  });

  root.addEventListener('input', function (e) {
    var veld = e.target;
    if (veld.hasAttribute('data-fasenaam')) s.fn[+veld.getAttribute('data-fasenaam')] = veld.value;
    else if (veld.hasAttribute('data-kolom')) s.k[+veld.getAttribute('data-kolom')] = veld.value;
    else return;
    s.v = '';
    toon(false);
  });
})();
