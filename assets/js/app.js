(function () {
  let indiceEdiciones = null;
  let edicionActual = null;

  const $ = (id) => document.getElementById(id);

  function escaparRegex(texto) {
    return texto.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }

  function esc(x) { return String(x ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
  function safeUrl(x) { try { const u = new URL(x); return u.protocol === 'https:' ? esc(u.href) : ''; } catch { return ''; } }
  function enriquecerTextoConDiccionario(texto, diccionario) {
    const terms = Object.keys(diccionario || {}).filter(Boolean).sort((a,b)=>b.length-a.length);
    if (!terms.length) return esc(texto);
    const re = new RegExp(terms.map(escaparRegex).join('|'), 'giu');
    let out = '', last = 0; const str = String(texto || '');
    for (const m of str.matchAll(re)) {
      const term = terms.find(t=>t.toLowerCase()===m[0].toLowerCase());
      const fecha = edicionActual?.fecha || "";
      const anchor = "t-" + Array.from(term, ch => ch.codePointAt(0).toString(16)).join("-");
      const href = new URL(`data/glosarios/${encodeURIComponent(fecha)}.html#${anchor}`, document.baseURI).href;
      out += esc(str.slice(last,m.index)) + `<a class="ctx-term" href="${esc(href)}" data-term="${esc(term)}">${esc(m[0])}</a>`;
      last = m.index + m[0].length;
    }
    return out + esc(str.slice(last));
  }

  function mostrarTarjetaContextual(termino) {
    if (!edicionActual || !edicionActual.diccionario_contextual) return;
    const info = edicionActual.diccionario_contextual[termino];
    if (!info) return;

    $('ctx-category').textContent = info.categoria || 'Contexto';
    $('ctx-title').textContent = termino;
    $('ctx-body').textContent = info.definicion || '';
    $('ctx-popover').classList.add('visible');
  }

  function renderizarEdicion(data, filtroTexto = '') {
    edicionActual = data;
    const lectura = $('lectura-completa');
    if (lectura && /^\d{4}-\d{2}-\d{2}$/.test(data.fecha)) {
      lectura.href = new URL(`data/lectura/${data.fecha}.html`, document.baseURI).href;
    }
    const dicc = data.diccionario_contextual || {};
    const q = filtroTexto.trim().toLowerCase();

    $('meta-fecha').textContent = data.fecha_legible || data.fecha;
    $('meta-edicion').textContent = `Edición N.º ${data.numero_edicion || 1} · Lectura aprox. ${data.tiempo_lectura_min || 8} min`;
    $('meta-publicacion').textContent = `Publicado: ${data.hora_publicacion || '08:00 America/New_York'}`;

    // A. El mundo hoy
    const mundoHoy = data.el_mundo_hoy || {};
    $('mundo-hoy-resumen').innerHTML = enriquecerTextoConDiccionario(mundoHoy.resumen_ejecutivo || '', dicc);
    const ulPuntos = $('mundo-hoy-puntos');
    ulPuntos.innerHTML = '';
    (mundoHoy.puntos_clave || []).forEach((p) => {
      const li = document.createElement('li');
      li.innerHTML = enriquecerTextoConDiccionario(p, dicc);
      ulPuntos.appendChild(li);
    });

    // B. Las tres grandes noticias
    const grandes = (data.tres_grandes_noticias || []).filter((n) =>
      !q || JSON.stringify(n).toLowerCase().includes(q)
    );
    const leadCont = $('tres-grandes-container');
    leadCont.innerHTML = '';
    if (grandes.length > 0) {
      const principal = grandes[0];
      const sec = grandes.slice(1);
      leadCont.innerHTML = `
        <article class="lead-card">
          <div class="kicker sans">${principal.antetitulo || principal.categoria || ''}</div>
          <h3>${esc(principal.titular)}</h3>
          <p class="dek">${esc(principal.bajada || '')}</p>
          ${principal.imagen && principal.imagen.url ? `
            <figure class="article-figure">
              <img src="${safeUrl(principal.imagen.url)}" alt="${esc(principal.titular)}" loading="lazy" onerror="this.parentElement.style.display='none'">
              <figcaption class="sans">${esc(principal.imagen.pie || '')} ${principal.imagen.es_ilustracion ? '[Ilustración editorial]' : ''}</figcaption>
            </figure>
          ` : ''}
          <div class="article-body">
            ${(principal.cuerpo || []).map((p) => `<p>${enriquecerTextoConDiccionario(p, dicc)}</p>`).join('')}
          </div>
          ${principal.fuente && principal.fuente.url ? `<a class="source-link sans" href="${safeUrl(principal.fuente.url)}" target="_blank" rel="noopener noreferrer">Fuente original: ${esc(principal.fuente.nombre)} →</a>` : ''}
        </article>
        <div class="secondary-leads">
          ${sec.map((item) => `
            <article class="lead-card">
              <div class="kicker sans">${item.antetitulo || item.categoria || ''}</div>
              <h3>${esc(item.titular)}</h3>
              <p class="dek">${esc(item.bajada || '')}</p>
              ${item.imagen && item.imagen.url ? `
                <figure class="article-figure">
                  <img src="${safeUrl(item.imagen.url)}" alt="${esc(item.titular)}" loading="lazy" onerror="this.parentElement.style.display='none'">
                  <figcaption class="sans">${esc(item.imagen.pie || '')}</figcaption>
                </figure>
              ` : ''}
              <div class="article-body">
                ${(item.cuerpo || []).map((p) => `<p>${enriquecerTextoConDiccionario(p, dicc)}</p>`).join('')}
              </div>
              ${item.fuente && item.fuente.url ? `<a class="source-link sans" href="${safeUrl(item.fuente.url)}" target="_blank" rel="noopener noreferrer">Fuente original: ${esc(item.fuente.nombre)} →</a>` : ''}
            </article>
          `).join('')}
        </div>
      `;
    } else {
      leadCont.innerHTML = '<p class="sans">No hay coincidencias en Las tres grandes noticias para ese término.</p>';
    }

    // C. Otras noticias importantes
    const otras = (data.otras_noticias || []).filter((n) =>
      !q || JSON.stringify(n).toLowerCase().includes(q)
    );
    $('otras-noticias-container').innerHTML = otras.map((n) => `
      <article class="news-card">
        <div class="kicker sans">${esc(n.categoria || 'Actualidad')}</div>
        <h3>${esc(n.titular)}</h3>
        <p>${enriquecerTextoConDiccionario(n.explicacion || '', dicc)}</p>
        ${n.fuente && n.fuente.url ? `<a class="source-link sans" href="${safeUrl(n.fuente.url)}" target="_blank" rel="noopener noreferrer">Fuente: ${esc(n.fuente.nombre)} →</a>` : ''}
      </article>
    `).join('');

    // D. El mundo conectado
    const conectado = data.el_mundo_conectado || {};
    $('mundo-conectado-titulo').textContent = conectado.titulo || '';
    $('mundo-conectado-texto').innerHTML = enriquecerTextoConDiccionario(conectado.analisis || '', dicc);

    // E. Qué hay que seguir
    const seguir = data.que_hay_que_seguir || [];
    $('seguir-container').innerHTML = seguir.map((s) => `
      <div class="news-card">
        <div class="kicker sans">${esc(s.fecha || 'Próximamente')}</div>
        <h3>${esc(s.evento)}</h3>
        <p>${enriquecerTextoConDiccionario(s.relevancia || '', dicc)}</p>
      </div>
    `).join('');

    // F. Washington y alrededores
    const dmv = data.washington_y_alrededores || {};
    $('dmv-container').innerHTML = (dmv.noticias_dmv || []).map((item) => `
      <div class="panel-item">
        <div class="kicker sans">${esc(item.tema || 'DMV')}</div>
        <h4>${esc(item.titular)}</h4>
        <p>${enriquecerTextoConDiccionario(item.resumen || '', dicc)}</p>
        ${item.fuente && item.fuente.url ? `<a class="source-link sans" href="${safeUrl(item.fuente.url)}" target="_blank" rel="noopener noreferrer">${esc(item.fuente.nombre)} →</a>` : ''}
      </div>
    `).join('') + (dmv.en_el_barrio && dmv.en_el_barrio.length ? `
      <div class="neighborhood-box">
        <div class="kicker sans">En el barrio · Friendship Heights, Tenleytown, Chevy Chase & NW</div>
        ${dmv.en_el_barrio.map((b) => `<p style="margin-top:0.4rem;"><strong>${esc(b.zona)}:</strong> ${enriquecerTextoConDiccionario(b.detalle, dicc)}</p>`).join('')}
      </div>
    ` : '');

    // G. Rincón Millonario
    const river = data.rincon_millonario || {};
    $('river-resumen').textContent = river.resumen || '';
    $('river-container').innerHTML = (river.items || []).map((r) => `
      <div class="panel-item">
        <span class="badge-status sans">${esc(r.protagonista)} · ${esc(r.estado)}</span>
        <h4>${esc(r.titular)}</h4>
        <p>${enriquecerTextoConDiccionario(r.detalle || '', dicc)}</p>
      </div>
    `).join('');

    // Estado del sistema
    const est = data.estado_sistema || {};
    $('estado-sistema').textContent = `Estado editorial: ${est.modo || 'Operativo'} · ${est.notas_incidencias || ''}`;
    const glossaryLink = document.createElement('a');
    glossaryLink.href = new URL(`data/glosarios/${encodeURIComponent(data.fecha)}.html`, document.baseURI).href;
    glossaryLink.textContent = 'Consultar diccionario completo';
    $('estado-sistema').append(' · ', glossaryLink);
  }

  async function cargarEdicionPorArchivo(rutaArchivo) {
    const resp = await fetch(rutaArchivo, { cache: 'no-store' });
    if (!resp.ok) throw new Error(`No se pudo cargar ${rutaArchivo}`);
    const data = await resp.json();
    renderizarEdicion(data, $('buscador-input').value);
  }

  async function inicializar() {
    // Tema oscuro persistente
    const temaGuardado = localStorage.getItem('og_theme');
    if (temaGuardado === 'dark') {
      document.documentElement.setAttribute('data-theme', 'dark');
    }

    $('btn-tema').addEventListener('click', () => {
      const actual = document.documentElement.getAttribute('data-theme');
      const siguiente = actual === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', siguiente);
      localStorage.setItem('og_theme', siguiente);
    });

    $('ctx-close').addEventListener('click', () => {
      $('ctx-popover').classList.remove('visible');
    });

    document.addEventListener('click', (e) => {
      const termEl = e.target.closest('.ctx-term');
      if (termEl && !e.defaultPrevented && e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
        const term = termEl.getAttribute('data-term');
        if (edicionActual?.diccionario_contextual?.[term]) {
          e.preventDefault();
          mostrarTarjetaContextual(term);
        }
      }
    });

    $('buscador-input').addEventListener('input', () => {
      if (edicionActual) {
        renderizarEdicion(edicionActual, $('buscador-input').value);
      }
    });

    try {
      const resIdx = await fetch('data/indice_ediciones.json', { cache: 'no-store' });
      indiceEdiciones = await resIdx.json();
      const selector = $('selector-ediciones');
      selector.innerHTML = '';
      (indiceEdiciones.ediciones || []).forEach((ed) => {
        const opt = document.createElement('option');
        opt.value = ed.archivo;
        opt.textContent = `${ed.fecha} — Edición #${ed.numero_edicion}`;
        selector.appendChild(opt);
      });

      const params = new URLSearchParams(window.location.search);
      const fechaParam = params.get('edicion');
      if (!indiceEdiciones.ultima_edicion) { $('mundo-hoy-resumen').textContent = 'Aún no hay una edición verificada. Primera publicación pendiente.'; return; }
      let archivoInicial = `data/ediciones/${indiceEdiciones.ultima_edicion}.json`;

      if (fechaParam) {
        const encontrada = (indiceEdiciones.ediciones || []).find((e) => e.fecha === fechaParam);
        if (encontrada) {
          archivoInicial = encontrada.archivo;
          selector.value = encontrada.archivo;
        }
      }

      selector.addEventListener('change', async (e) => {
        const ruta = e.target.value;
        const fechaSel = ruta.split('/').pop().replace('.json', '');
        const nuevaUrl = `${window.location.pathname}?edicion=${fechaSel}`;
        window.history.replaceState({}, '', nuevaUrl);
        await cargarEdicionPorArchivo(ruta);
      });

      await cargarEdicionPorArchivo(archivoInicial);
    } catch (err) {
      console.error('Error cargando índice o edición:', err);
      $('mundo-hoy-resumen').textContent = 'No se pudo cargar el archivo JSON de la edición. Si abres el archivo localmente sin servidor HTTP, ejecuta `python -m http.server 8000` o ábrelo desde tu URL de GitHub Pages.';
    }
  }

  document.addEventListener('DOMContentLoaded', inicializar);
})();
