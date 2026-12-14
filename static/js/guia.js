// Guía de campo: topics are collapsed; a link to one (or to a term inside one) opens it.
// The search box filters topics and terms as you type, opens what matches and marks it.
(function () {
  function openTarget() {
    var id = decodeURIComponent(location.hash.slice(1));
    var target = id && document.getElementById(id);
    if (!target) return;
    var opened = false;
    for (var el = target; el; el = el.parentElement) {
      if (el.tagName === 'DETAILS' && !el.open) { el.open = true; opened = true; }
    }
    if (opened) target.scrollIntoView();
  }

  // Lowercase and without accents, one character in for one character out, so a match
  // found in the folded text sits at the same place in the original.
  function foldChar(ch) {
    var f = ch.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
    return f.length === 1 ? f : ch.toLowerCase().charAt(0) || ch;
  }
  function fold(text) {
    var out = '';
    for (var i = 0; i < text.length; i++) out += foldChar(text[i]);
    return out;
  }
  function has(el, q) { return fold(el.textContent).indexOf(q) !== -1; }

  function unmark(root) {
    root.querySelectorAll('mark.guia-hit').forEach(function (m) {
      var parent = m.parentNode;
      parent.replaceChild(document.createTextNode(m.textContent), m);
      parent.normalize();
    });
  }
  function mark(root, q) {
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        if (!n.nodeValue.trim() || n.parentElement.closest('[hidden], script, style, svg, mark')) return NodeFilter.FILTER_REJECT;
        return fold(n.nodeValue).indexOf(q) !== -1 ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
      },
    });
    var nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(function (node) {
      var text = node.nodeValue, folded = fold(text), frag = document.createDocumentFragment(), from = 0, at;
      while ((at = folded.indexOf(q, from)) !== -1) {
        frag.appendChild(document.createTextNode(text.slice(from, at)));
        var m = document.createElement('mark');
        m.className = 'guia-hit';
        m.textContent = text.slice(at, at + q.length);
        frag.appendChild(m);
        from = at + q.length;
      }
      frag.appendChild(document.createTextNode(text.slice(from)));
      node.parentNode.replaceChild(frag, node);
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    openTarget();
    window.addEventListener('hashchange', openTarget);
    var items = Array.prototype.slice.call(document.querySelectorAll('details.guia-item'));
    document.querySelectorAll('[data-guia-all]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var open = btn.dataset.guiaAll === 'open';
        items.forEach(function (d) { if (!d.hidden) d.open = open; });
      });
    });

    var input = document.getElementById('guia-q');
    var status = document.getElementById('guia-status');
    if (!input) return;
    var main = document.getElementById('main');
    var sections = Array.prototype.slice.call(main.querySelectorAll('section'));
    var listItems = Array.prototype.slice.call(main.querySelectorAll('#plantillas li, #documentos li'));
    var wasOpen = null; // open state before searching, restored when the box is cleared

    function reset() {
      unmark(main);
      items.forEach(function (d, i) {
        d.hidden = false;
        d.querySelectorAll('dt, dd').forEach(function (e) { e.hidden = false; });
        if (wasOpen) d.open = wasOpen[i];
      });
      listItems.forEach(function (li) { li.hidden = false; });
      sections.forEach(function (s) { s.hidden = false; });
      wasOpen = null;
      status.hidden = true;
    }

    function search() {
      var raw = input.value.trim();
      var q = fold(raw);
      if (q.length < 2) { reset(); return; }
      if (!wasOpen) wasOpen = items.map(function (d) { return d.open; });
      unmark(main);
      var hits = 0;
      items.forEach(function (d) {
        var title = d.querySelector('summary');
        var titleHit = has(title, q);
        var terms = d.querySelectorAll('dl.guia-defs > dt');
        var visible;
        if (terms.length) {
          // Catalogs, scales and glossary: show only the matching terms (or all, if the title matches).
          var any = false;
          terms.forEach(function (dt) {
            var dd = dt.nextElementSibling;
            var ok = titleHit || has(dt, q) || (dd && has(dd, q));
            dt.hidden = !ok;
            if (dd) dd.hidden = !ok;
            if (ok && !titleHit) { any = true; hits++; }
          });
          visible = titleHit || any || has(d, q);
          if (titleHit) hits++;
        } else {
          visible = has(d, q);
          if (visible) hits++;
        }
        d.hidden = !visible;
        d.open = visible;
      });
      listItems.forEach(function (li) {
        var ok = has(li, q);
        li.hidden = !ok;
        if (ok) hits++;
      });
      sections.forEach(function (s) {
        s.hidden = !s.querySelector('details.guia-item:not([hidden]), li:not([hidden])');
      });
      mark(main, q);
      status.hidden = false;
      status.textContent = hits
        ? (hits === 1 ? '1 resultado' : hits + ' resultados') + ' para «' + raw + '».'
        : 'Sin resultados para «' + raw + '». Prueba con otra palabra o pregúntale a la guía.';
    }

    var timer;
    input.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(search, 120); });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && input.value) { input.value = ''; reset(); e.stopPropagation(); }
    });
    // "/" jumps to the search box, as in many sites
    document.addEventListener('keydown', function (e) {
      if (e.key === '/' && !e.target.closest('input, textarea, select, [contenteditable]')) { e.preventDefault(); input.focus(); }
    });
  });
})();
