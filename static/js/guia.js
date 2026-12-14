// Guía de campo: topics are collapsed; a link to one (or to a term inside one) opens it.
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

  document.addEventListener('DOMContentLoaded', function () {
    openTarget();
    window.addEventListener('hashchange', openTarget);
    document.querySelectorAll('[data-guia-all]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var open = btn.dataset.guiaAll === 'open';
        document.querySelectorAll('details.guia-item').forEach(function (d) { d.open = open; });
      });
    });
  });
})();
