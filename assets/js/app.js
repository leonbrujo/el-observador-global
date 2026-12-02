/* El Observador Global — mejoras progresivas. Todo el contenido está en el HTML;
   este script sólo añade: ventana emergente del diccionario, tema claro/oscuro y búsqueda en el archivo. */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };

  // Compatibilidad con enlaces antiguos del tipo ?edicion=AAAA-MM-DD
  var m = /[?&]edicion=(\d{4}-\d{2}-\d{2})/.exec(location.search);
  if (m && !/\/ediciones\//.test(location.pathname)) {
    location.replace(new URL('ediciones/' + m[1] + '/', document.baseURI).href);
    return;
  }

  // Tema
  document.addEventListener('click', function (ev) {
    if (!ev.target.closest('[data-accion="tema"]')) return;
    var raiz = document.documentElement;
    var oscuro = raiz.dataset.theme ? raiz.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    raiz.dataset.theme = oscuro ? 'light' : 'dark';
    try { localStorage.setItem('og_theme', raiz.dataset.theme); } catch (_) {}
  });

  // Diccionario contextual: ventana emergente; el enlace HTML real sigue funcionando
  // con clic central, Ctrl/Cmd+clic, sin JavaScript y en lectores inmersivos.
  var datos = {};
  try { datos = JSON.parse(($('#glosario-datos') || {}).textContent || '{}'); } catch (_) {}
  var caja = $('#definicion');
  var origen = null;

  function cerrar() {
    if (!caja || caja.hidden) return;
    caja.hidden = true;
    if (origen) { origen.setAttribute('aria-expanded', 'false'); origen.focus(); origen = null; }
  }
  function abrir(enlace, info) {
    origen = enlace;
    $('.def-cat', caja).textContent = info.c || 'Contexto';
    $('#def-titulo', caja).textContent = info.t;
    $('.def-texto', caja).textContent = info.d;
    $('.def-mas', caja).href = enlace.href;
    caja.hidden = false;
    enlace.setAttribute('aria-expanded', 'true');
    var r = enlace.getBoundingClientRect();
    var w = caja.offsetWidth, h = caja.offsetHeight;
    var left = Math.min(Math.max(8, r.left), innerWidth - w - 8);
    var top = r.bottom + 8 + h > innerHeight ? Math.max(8, r.top - h - 8) : r.bottom + 8;
    caja.style.left = left + 'px';
    caja.style.top = top + 'px';
    $('.def-cerrar', caja).focus({ preventScroll: true });
  }
  if (caja) {
    document.querySelectorAll('a.term').forEach(function (a) { a.setAttribute('aria-haspopup', 'dialog'); a.setAttribute('aria-expanded', 'false'); });
    document.addEventListener('click', function (ev) {
      var a = ev.target.closest('a.term');
      if (a && ev.button === 0 && !ev.ctrlKey && !ev.metaKey && !ev.shiftKey && !ev.altKey) {
        var info = datos[a.dataset.term];
        if (info) { ev.preventDefault(); if (origen === a && !caja.hidden) { cerrar(); } else { abrir(a, info); } return; }
      }
      if (ev.target.closest('.def-cerrar') || (!caja.hidden && !ev.target.closest('#definicion'))) cerrar();
    });
    document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') cerrar(); });
    addEventListener('scroll', function () { if (!caja.hidden && innerWidth > 620) cerrar(); }, { passive: true });
  }

  // Archivo: ir a fecha y búsqueda por palabras clave en todas las ediciones.
  var inFecha = $('#buscar-fecha'), inTexto = $('#buscar-texto');
  if (inFecha) {
    inFecha.addEventListener('change', function () {
      var f = inFecha.value;
      var li = document.querySelector('.ed[data-fecha="' + f + '"]');
      if (li) { location.href = new URL('../ediciones/' + f + '/', location.href).href; }
      else if (f) { $('#buscar-estado').textContent = 'No hay edición publicada el ' + f + '.'; }
    });
  }
  if (inTexto) {
    var indice = null;
    var norm = function (s) { return String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); };
    var esc = function (s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
    var buscar = function () {
      var q = norm(inTexto.value.trim());
      var lista = $('#lista-ediciones'), res = $('#resultados'), est = $('#buscar-estado');
      if (q.length < 2) { res.hidden = true; lista.hidden = false; est.textContent = lista.children.length + ' ediciones publicadas.'; return; }
      var palabras = q.split(/\s+/), html = [], n = 0;
      indice.forEach(function (ed) {
        ed.items.forEach(function (it) {
          var t = norm(it.t + ' ' + it.x);
          if (palabras.every(function (p) { return t.indexOf(p) >= 0; })) {
            n++;
            html.push('<li><p class="meta">' + esc(ed.l) + ' · Edición N.º ' + esc(ed.n) + '</p><h3><a href="../ediciones/' + ed.f + '/#' + it.a + '">' + esc(it.t) + '</a></h3><p>' + esc(it.x.slice(0, 220)) + '…</p></li>');
          }
        });
      });
      res.innerHTML = html.join(''); res.hidden = false; lista.hidden = true;
      est.textContent = n ? (n === 1 ? '1 noticia encontrada.' : n + ' noticias encontradas.') : 'Ninguna noticia coincide con la búsqueda.';
    };
    inTexto.addEventListener('input', function () {
      if (indice) return buscar();
      fetch('../data/busqueda.json').then(function (r) { return r.json(); }).then(function (j) { indice = j; buscar(); })
        .catch(function () { $('#buscar-estado').textContent = 'No se pudo cargar el índice de búsqueda.'; });
    });
  }
})();
