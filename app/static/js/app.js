(function(){
"use strict";

const ICONS = {
  home:'<path d="M3 12l9-8 9 8"/><path d="M5 10v10h14V10"/>',
  chat:'<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/><path d="M9 10h6M9 14h4"/>',
  upload:'<path d="M12 16V4"/><path d="M7 9l5-5 5 5"/><path d="M4 20h16"/>',
  doc:'<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>',
  search:'<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
  gear:'<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M19.1 4.9L17 7M7 17l-2.1 2.1"/>',
  check:'<path d="M5 12l5 5 9-10"/>',
  warn:'<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18v.5"/>',
  box:'<rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v10h14V9"/><path d="M10 13h4"/>'
};
const svg = (name, size) => `<svg width="${size||20}" height="${size||20}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]||''}</svg>`;

const NAV = [
  ['home','Inicio','home'], ['ask','Asistente','chat'], ['upload','Subir documentos','upload'],
  ['library','Biblioteca','doc'], ['search','Búsqueda','search'], ['config','Configuración','gear']
];
const CRUMB = {home:'Inicio', ask:'Asistente', upload:'Subir documentos', library:'Biblioteca', search:'Búsqueda', config:'Configuración', review:'Revisión'};
const STATUS = {archivado:'Archivado', clasificar:'Por clasificar', proceso:'En proceso', descartado:'Descartado'};
const SUGGESTIONS = [
  '¿Cuántos días de vacaciones corresponden con 6 años de antigüedad?',
  'Resume el acta de la última reunión directiva',
  '¿Qué facturas están registradas?'
];
const ACCENTS = [
  ['Azul','#2563EB'], ['Violeta','#7C3AED'], ['Turquesa','#0E7490']
];

const state = {
  view: 'home',
  meta: null,
  docs: [],
  lib: { q:'', status:'' },
  sf: { q:'', type:'', ext:'', status:'', by:'', from:'', to:'', sort:'recent' },
  results: null,
  searching: false,
  selected: null,
  showSheet: false,
  reviewDoc: null,
  reviewFolder: '',
  ask: { loading:false, result:null, question:'' },
  upload: { busy:false, file:'', result:null, error:null, confirm:true },
  light: localStorage.getItem('ac-theme') === 'light',
  accent: (ACCENTS.find((a) => a[1].toLowerCase() === (localStorage.getItem('ac-accent') || '').toLowerCase()) || ACCENTS[0])[1]
};

const $ = (sel, root) => (root || document).querySelector(sel);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

async function api(path, opts) {
  const res = await fetch(path, opts || {});
  if (!res.ok) {
    let msg = 'Error ' + res.status;
    try {
      const data = await res.json();
      msg = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail || data);
    } catch (e) {}
    throw new Error(msg);
  }
  return res.status === 204 ? null : res.json();
}

function fmtDate(iso) {
  if (!iso) return '';
  const s = /([zZ]|[+-]\d\d:\d\d)$/.test(iso) ? iso : iso + 'Z';
  const d = new Date(s);
  if (isNaN(d.getTime())) return iso;
  try {
    return d.toLocaleString('es-PY', {day:'2-digit', month:'short', year:'numeric', hour:'2-digit', minute:'2-digit'});
  } catch (e) { return s; }
}
function fmtSize(n) {
  if (n == null) return '';
  if (n < 1024) return n + ' B';
  if (n < 1048576) return (n / 1024).toFixed(0) + ' KB';
  return (n / 1048576).toFixed(1) + ' MB';
}
function statusBadge(status) {
  const cls = status === 'archivado' ? 'badge--ok' : status === 'clasificar' ? 'badge--warn' : 'badge--muted';
  const ico = status === 'archivado' ? ICONS.check : status === 'clasificar' ? ICONS.warn : '';
  return `<span class="badge ${cls}">${ico ? `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">${ico}</svg>` : ''}${STATUS[status] || status}</span>`;
}

function mdHtml(md) {
  let html = esc(md || '');
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  html = html.replace(/\[(\d+)\]/g, (m, n) => `<button class="cite" data-action="ask:cite" data-n="${n}" title="Ver fuente ${n}">${n}</button>`);
  html = html.replace(/\n\s*\n\s*(---)\s*\n\s*\n/g, '\n\n');
  return html.split(/\n{2,}/).map((block) => {
    const t = block.trim();
    if (!t) return '';
    if (/^&gt;\s?/.test(t)) return `<blockquote>${t.replace(/^&gt;\s?/, '')}</blockquote>`;
    if (/^###\s/.test(t)) return `<h3>${t.replace(/^###\s/, '')}</h3>`;
    if (/^##\s/.test(t)) return `<h3>${t.replace(/^##\s/, '')}</h3>`;
    return `<p>${t.replace(/\n/g, '<br>')}</p>`;
  }).join('');
}

let toastTimer;
function toast(msg, kind) {
  const el = $('#toast');
  el.innerHTML = `<div class="toast ${kind === 'err' ? 'err' : ''}" role="status">${esc(msg)}</div>`;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 4200);
}

/* ---------- carga de datos ---------- */
async function refresh() {
  try {
    const [meta, docList] = await Promise.all([
      api('/api/meta'),
      api('/api/documents?limit=200&sort=recent')
    ]);
    state.meta = meta;
    state.docs = docList.items;
  } catch (e) {
    toast('No se pudo conectar con el servidor: ' + e.message, 'err');
  }
}

/* ---------- vistas ---------- */
function viewHome() {
  const m = state.meta || { total: 0, counts: {} };
  const archived = (m.counts && m.counts.archivado) || 0;
  return `
  <section class="hero">
    <div class="eyebrow accent">Archivo Central</div>
    <h1>Encuentra cualquier documento de la empresa</h1>
    <p class="lead">Pregunta al asistente, consulta todo el archivo o sube nuevos documentos.</p>
    <div class="askbox">
      <span class="askbox__ico">${svg('chat')}</span>
      <input id="in-home-ask" data-enter="ask" placeholder="Ej.: ¿Cuántos días de vacaciones corresponden con 6 años de antigüedad?" aria-label="Pregunta al asistente">
      <button class="btn btn--accent" data-action="ask:home">Preguntar</button>
    </div>
    <div class="sugg">
      ${SUGGESTIONS.map((s) => `<button class="sugg-btn" data-action="ask:suggest" data-q="${esc(s)}">${esc(s)}</button>`).join('')}
    </div>
    <div class="row wrap center">
      <button class="btn btn--ghost btn--lg" data-action="nav" data-view="upload">${svg('upload', 18)} Subir documentos</button>
      <button class="btn btn--ghost btn--lg" data-action="nav" data-view="library">Ir a la biblioteca</button>
    </div>
    <div class="trust">
      <span>${svg('box', 16)} ${m.total} documentos en el archivo</span>
      <span>${svg('check', 16)} ${archived} archivados</span>
      <span>${svg('chat', 16)} Respuestas con citas verificables</span>
    </div>
  </section>`;
}

function askInput(id, placeholder) {
  return `<div class="askbox">
    <span class="askbox__ico">${svg('chat')}</span>
    <input id="${id}" data-enter="ask" placeholder="${esc(placeholder)}" aria-label="Escribe tu pregunta">
    <button class="btn btn--accent" data-action="ask:submit">Preguntar</button>
  </div>`;
}

function viewAsk() {
  const a = state.ask;
  if (a.loading) {
    return `<div class="qa"><div class="qa__intro">
      <div class="spinner"></div>
      <div class="lead">Analizando documentos y elaborando la respuesta…</div>
      <div class="muted">Buscando fragmentos relevantes y citando las fuentes.</div>
    </div></div>`;
  }
  if (a.result) {
    const r = a.result;
    const sources = r.sources || [];
    return `<div class="qa">
      <div class="qcard">
        <span class="eyebrow accent">Tu pregunta</span>
        <span class="qcard__txt">${esc(a.question)}</span>
        <button class="btn btn--ghost" data-action="ask:again">Nueva consulta</button>
      </div>
      <article class="answer">
        <div class="answer__head">
          <h2>Respuesta elaborada</h2>
          <span class="badge ${r.mode === 'extractivo' ? 'badge--muted' : 'badge--ok'}">Basada en ${sources.length} fragmento(s) con acceso</span>
        </div>
        <div class="answer__body">${mdHtml(r.answer)}</div>
        ${r.mode === 'extractivo' ? '<div class="warn">Modo extractivo: no hay un modelo de lenguaje configurado, así que se muestra el fragmento más relevante tal cual. Configura LLM_BASE_URL, LLM_API_KEY y LLM_MODEL en el archivo .env para respuestas redactadas.</div>' : ''}
        ${sources.length ? `<div class="eyebrow">Fuentes citadas</div>${sources.map((s) => {
          return `<div class="source" id="src-${s.n}">
            <div class="source__head">
              <span class="source__n">${s.n}</span>
              <span class="source__name">${esc(s.name)}</span>
              <span class="tag tag--outline">${esc(s.ext)}</span>
              <span class="muted">· ${esc(s.section)}</span>
            </div>
            <div class="source__quote">${esc(s.quote)}</div>
            ${s.ocr_warning ? `<div class="warn"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS.warn}</svg><span><strong>Verifica con el original.</strong> Este documento se leyó con OCR (confianza media).</span></div>` : ''}
            <div class="row wrap">
              <a class="btn btn--ghost" href="/api/documents/${s.document_id}/markdown" target="_blank" rel="noopener">Ver MD</a>
              <a class="btn btn--ghost" href="/api/documents/${s.document_id}/download">Abrir original</a>
            </div>
          </div>`;
        }).join('')}` : ''}
      </article>
      ${askInput('in-ask', 'Haz otra pregunta sobre tus documentos…')}
    </div>`;
  }
  return `<div class="qa">
    <div class="qa__intro">
      <div class="eyebrow accent">Asistente</div>
      <h1 class="t-h1">Pregunta sobre tus documentos</h1>
      <p class="lead">Una pregunta, una respuesta elaborada. Solo se consultan los documentos a los que tienes acceso.</p>
      ${askInput('in-ask', 'Ej.: ¿Cuántos días de vacaciones corresponden con 6 años de antigüedad?')}
      <div class="sugg">
        ${SUGGESTIONS.map((s) => `<button class="sugg-btn" data-action="ask:suggest" data-q="${esc(s)}">${esc(s)}</button>`).join('')}
      </div>
    </div>
  </div>`;
}

function viewUpload() {
  const u = state.upload;
  return `
  <div class="g4">
    <h1 class="t-h1">Subir documentos</h1>
    <div class="lead">Se convierten a Markdown, se registran para búsqueda y el original queda archivado.</div>
  </div>
  <section class="card">
    <div class="dropzone" data-dropzone>
      <div class="dropzone__ico">${svg('upload', 26)}</div>
      <div class="t-h2">Arrastra tus documentos aquí</div>
      <div class="muted">PDF, Word, Excel, texto e imágenes escaneadas · hasta 50 MB por archivo</div>
      <button class="btn btn--accent btn--lg" data-action="upload:pick">Seleccionar archivos</button>
      <label class="confirm">
        <input type="checkbox" id="in-confirm" data-bind="upload-confirm" ${u.confirm ? 'checked' : ''}>
        Confirmo que el escaneo se ve completo y legible
      </label>
    </div>
    <div class="divider"></div>
    <div class="eyebrow">Procesando ahora</div>
    ${u.busy ? `<div class="box g8"><div class="row between"><b>${esc(u.file)}</b><span class="muted">Subiendo y procesando…</span></div><div class="progress progress--indet"><div class="progress__fill"></div></div></div>`
      : u.error ? `<div class="box box--error">${esc(u.error)}</div>`
      : u.result ? `<div class="box box--accent g8">
          <div class="eyebrow">Resultado</div>
          <b class="upload-result-name">${esc(u.result.name)}</b>
          <div class="muted">Tipo: <b>${esc(u.result.type)}</b> · Carpeta: <b>${esc(u.result.folder)}</b><br>Confianza: <b>${u.result.confidence}%</b> · Estado: <b>${STATUS[u.result.status]}</b></div>
          <div class="row wrap">${(u.result.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>
          <div class="row wrap">
            <button class="btn btn--accent" data-action="upload:review" data-id="${u.result.id}">Revisar documento</button>
            <button class="btn btn--ghost" data-action="nav" data-view="library">Ir a la biblioteca</button>
            <button class="btn btn--ghost" data-action="upload:clear">Subir otro</button>
          </div>
        </div>`
      : `<div class="box box--dashed">Aún no hay archivos en proceso. Suelta un documento o pulsa «Seleccionar archivos» para ver el flujo completo.</div>`}
  </section>
  <section class="steps">
    <div class="step"><div class="step__n">1</div><b>Subes el documento</b><span>Desde el computador o el celular.</span></div>
    <div class="step"><div class="step__n">2</div><b>Se convierte a MD</b><span>Texto limpio y estructurado en Markdown.</span></div>
    <div class="step"><div class="step__n">3</div><b>Se registra</b><span>Queda indexado para consultarlo cuando quieras.</span></div>
    <div class="step"><div class="step__n">4</div><b>Se archiva el original</b><span>Copia intacta: el archivador sin papel.</span></div>
  </section>`;
}

function libCounts() {
  const counts = (state.meta && state.meta.counts) || {};
  return [['', 'Todos', (state.meta && state.meta.total) || 0], ['archivado', 'Archivado', counts.archivado || 0], ['clasificar', 'Por clasificar', counts.clasificar || 0], ['proceso', 'En proceso', counts.proceso || 0]];
}

function viewLibrary() {
  const q = state.lib.q.trim().toLowerCase();
  const docs = state.docs.filter((d) => {
    if (state.lib.status && d.status !== state.lib.status) return false;
    if (!q) return true;
    return ((d.name || '') + ' ' + (d.preview || '') + ' ' + (d.tags || []).join(' ')).toLowerCase().includes(q);
  });
  const chips = libCounts().map((c) => `<button class="chip ${state.lib.status === c[0] ? 'on' : ''}" data-action="lib:status" data-status="${c[0]}">${c[1]} (${c[2]})</button>`).join('');
  const rows = docs.map((d) => `<tr>
      <td><button class="name-btn" data-action="lib:open" data-id="${d.id}">${esc(d.name)}</button></td>
      <td class="muted">${esc(d.type)}</td>
      <td class="muted">${fmtDate(d.created_at)}</td>
      <td><span class="tag tag--outline">${esc(d.ext)}</span></td>
      <td>${statusBadge(d.status)}</td>
    </tr>`).join('');
  return `
  <header class="lib-head">
    <div class="g4">
      <h1 class="t-h1">Biblioteca</h1>
      <div class="lead">Todos tus documentos registrados, con su original archivado.</div>
    </div>
    <div class="field lib-search">
      ${svg('search', 18)}
      <input id="in-lib-q" data-bind="lib-q" value="${esc(state.lib.q)}" placeholder="Busca por nombre, contenido o etiquetas…" aria-label="Buscar en la biblioteca">
    </div>
  </header>
  ${state.docs.length === 0 ? `<section class="card"><div class="empty">
      <div class="empty__ico">${svg('box', 28)}</div>
      <h3>Aún no hay documentos</h3>
      <div class="lead">Sube el primer documento (contratos, facturas, actas, políticas, manuales…) y quedará convertido, registrado y archivado.</div>
      <button class="btn btn--accent btn--lg" data-action="nav" data-view="upload">Subir documentos</button>
    </div></section>` : `<section class="card">
      <div class="row wrap between">
        <h2 class="t-h2">Documentos registrados</h2>
        <div class="filters-row">${chips}</div>
      </div>
      ${dots(docs.length)}${rows ? `<div class="table-wrap"><table>
        <thead><tr><th>Documento</th><th>Tipo</th><th>Fecha</th><th>Formato</th><th>Estado</th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div>` : `<div class="empty"><h3>Sin resultados</h3><div class="lead">No hay documentos que coincidan con el filtro.</div><button class="btn btn--ghost" data-action="lib:clear">Limpiar filtros</button></div>`}
    </section>`}`;
}

function viewSearch() {
  const m = state.meta || { types: [], exts: [], uploaders: [] };
  const f = state.sf;
  const opt = (value, label, current) => `<option value="${esc(value)}" ${String(current) === String(value) ? 'selected' : ''}>${esc(label)}</option>`;
  const statusObj = {archivado:'Archivado', clasificar:'Por clasificar', proceso:'En proceso'};
  const results = state.results;
  const cards = ((results && results.items) || []).map((d) => `<button class="result" data-action="lib:open" data-id="${d.id}">
      <span class="result__top">
        <span class="result__name">${esc(d.name)}</span>
        <span class="tag tag--outline">${esc(d.ext)}</span>
        ${statusBadge(d.status)}
      </span>
      <span class="muted">${esc(d.type)} · ${fmtDate(d.created_at)} · ${esc(d.uploaded_by)}</span>
      <span class="result__snippet">${esc(d.preview)}</span>
      <span class="row wrap">${(d.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</span>
    </button>`).join('');
  return `
  <div class="g4">
    <h1 class="t-h1">Búsqueda</h1>
    <div class="lead">Combina palabras clave, tipo, formato, fecha, autor y estado para afinar los resultados.</div>
  </div>
  <div class="search-grid">
    <section class="card search-filters">
      <div class="g6">
        <label class="eyebrow" for="in-sf-q">Palabras clave</label>
        <div class="field">${svg('search', 18)}<input id="in-sf-q" data-bind="sf-q" value="${esc(f.q)}" placeholder="Ej.: vacaciones, contrato…"></div>
      </div>
      <div class="g6"><label class="eyebrow">Tipo</label><div class="field"><select data-bind="sf-type">${opt('', 'Todos', f.type)}${(m.types || []).map((t) => opt(t, t, f.type)).join('')}</select></div></div>
      <div class="g6"><label class="eyebrow">Formato original</label><div class="field"><select data-bind="sf-ext">${opt('', 'Todos', f.ext)}${(m.exts || []).map((t) => opt(t, t, f.ext)).join('')}</select></div></div>
      <div class="g6"><label class="eyebrow">Estado</label><div class="field"><select data-bind="sf-status">${opt('', 'Todos', f.status)}${Object.keys(statusObj).map((s) => opt(s, statusObj[s], f.status)).join('')}</select></div></div>
      <div class="g6"><label class="eyebrow">Subido por</label><div class="field"><select data-bind="sf-by">${opt('', 'Todos', f.by)}${(m.uploaders || []).map((t) => opt(t, t, f.by)).join('')}</select></div></div>
      <div class="row wrap">
        <div class="g6 date-field"><label class="eyebrow" for="in-sf-from">Desde</label><input class="bare date-input" id="in-sf-from" type="date" data-bind="sf-from" value="${esc(f.from)}"></div>
        <div class="g6 date-field"><label class="eyebrow" for="in-sf-to">Hasta</label><input class="bare date-input" id="in-sf-to" type="date" data-bind="sf-to" value="${esc(f.to)}"></div>
      </div>
      <div class="g6"><label class="eyebrow">Ordenar por</label><div class="field"><select data-bind="sf-sort">${opt('recent', 'Más recientes', f.sort)}${opt('oldest', 'Más antiguos', f.sort)}${opt('name', 'Nombre', f.sort)}</select></div></div>
      <button class="btn btn--ghost" data-action="search:clear">Limpiar filtros</button>
    </section>
    <section class="search-results">
      <div class="muted search-count">${state.searching ? 'Buscando…' : (results ? results.total + ' resultado' + (results.total === 1 ? '' : 's') : '')}</div>
      ${results && results.total === 0 ? `<div class="card"><div class="empty">
        <div class="empty__ico">${svg('search', 26)}</div>
        <h3>Sin resultados con estos filtros</h3>
        <div class="lead">Prueba quitando algún filtro o con otras palabras clave.</div>
        <button class="btn btn--accent" data-action="search:clear">Limpiar filtros</button>
      </div></div>` : cards}
    </section>
  </div>`;
}

function viewReview() {
  const d = state.reviewDoc;
  if (!d) return `<div class="empty"><h3>No hay documento en revisión</h3><button class="btn btn--accent" data-action="nav" data-view="library">Ir a la biblioteca</button></div>`;
  const folders = ((state.meta && state.meta.folders) || []).filter((f) => !f.includes('_por-clasificar'));
  if (d.folder && !folders.includes(d.folder) && !d.folder.includes('_por-clasificar')) folders.push(d.folder);
  const folderChips = folders.map((f) => `<button class="chip ${state.reviewFolder === f ? 'on' : ''}" data-action="review:folder" data-folder="${esc(f)}">${esc(f)}</button>`).join('');
  return `<div class="review">
    <div class="review__head">
      <div class="g4">
        <button class="btn btn--link" data-action="nav" data-view="library">← Volver a la Biblioteca</button>
        <h1 class="t-h1">${esc(d.name)}</h1>
        <div class="muted">${esc(d.type)} · ${fmtDate(d.created_at)} · cargado por ${esc(d.uploaded_by)}</div>
      </div>
      <div class="row wrap">${statusBadge(d.status)}<span class="badge badge--muted">Confianza ${d.confidence}%</span></div>
    </div>
    <div class="review__grid">
      <section class="card review__pane">
        <div class="row between wrap">
          <b>Texto convertido (MD)</b>
          <span class="tag tag--mono">${esc(d.ext)}</span>
        </div>
        <div class="progress"><div class="progress__fill" style="width:${d.confidence}%"></div></div>
        <pre class="md">${esc(markdownFor(d))}</pre>
        <div class="row wrap">
          <a class="btn btn--ghost" href="/api/documents/${d.id}/download">Descargar original</a>
          <a class="btn btn--ghost" href="/api/documents/${d.id}/markdown" target="_blank" rel="noopener">Abrir MD</a>
        </div>
      </section>
      <section class="card review__pane">
        <b>Clasificación</b>
        <div class="info">
          <div class="info__row"><span>Ruta en el archivador</span><span>${esc(d.folder)}</span></div>
          <div class="info__row"><span>Integridad</span><span class="mono">sha256:${esc((d.sha256 || '').slice(0, 16))}…</span></div>
          <div class="info__row"><span>Páginas</span><span>${d.pages}${d.ocr_pages ? ` (${d.ocr_pages} con OCR)` : ''}</span></div>
          <div class="info__row"><span>Tamaño original</span><span>${fmtSize(d.size_bytes)}</span></div>
        </div>
        <div class="row wrap">${(d.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>
        <div class="divider"></div>
        <div class="eyebrow">Carpeta destino</div>
        <div class="folder-chips">${folderChips || '<span class="muted">No hay carpetas todavía.</span>'}</div>
        <div class="row wrap review-actions">
          <button class="btn btn--ghost" data-action="review:discard">Descartar</button>
          <button class="btn btn--ghost" data-action="review:rescan">Volver a escanear</button>
          <button class="btn btn--accent" data-action="review:accept" ${state.reviewFolder ? '' : 'disabled'}>Aceptar y guardar</button>
        </div>
      </section>
    </div>
  </div>`;
}

function markdownFor(d) {
  if (state.reviewMarkdown && state.reviewMarkdownId === d.id) return state.reviewMarkdown;
  return d.preview || '';
}

function viewConfig() {
  const accentOn = (hex) => state.accent.toLowerCase() === hex.toLowerCase();
  return `<div class="config">
    <div class="g4">
      <h1 class="t-h1">Configuración</h1>
      <div class="lead">Ajusta cómo se ve tu archivo central. Los cambios se aplican al instante.</div>
    </div>
    <section class="card">
      <h2 class="t-h2">Apariencia</h2>
      <div class="row wrap between">
        <div class="g4"><b>Modo</b><span class="muted">Elige entre fondo claro u oscuro.</span></div>
        <div class="seg" role="group" aria-label="Modo de color">
          <button class="seg__btn ${state.light ? '' : 'on'}" data-action="config:theme" data-theme="dark">Oscuro</button>
          <button class="seg__btn ${state.light ? 'on' : ''}" data-action="config:theme" data-theme="light">Claro</button>
        </div>
      </div>
      <div class="divider"></div>
      <div class="row wrap between">
        <div class="g4"><b>Color principal</b><span class="muted">Elige uno de los tres colores recomendados; están pensados para verse bien en ambos modos.</span></div>
        <div class="swatches">
          ${ACCENTS.map((a) => `<button class="swatch ${accentOn(a[1]) ? 'on' : ''}" data-action="config:accent" data-hex="${a[1]}" aria-pressed="${accentOn(a[1])}" title="${a[0]}" aria-label="Color ${a[0]}"><span class="swatch__dot" style="background:${a[1]}"></span><span class="swatch__name">${a[0]}</span></button>`).join('')}
        </div>
      </div>
      <div class="divider"></div>
      <div class="g8">
        <div class="eyebrow">Vista previa</div>
        <div class="box row wrap preview-box">
          <button class="btn btn--accent">Seleccionar archivos</button>
          <span class="tag tag--mono">.md</span>
          <span class="badge badge--ok">${svg('check', 14)} Archivado</span>
          <div class="progress progress--preview"><div class="progress__fill preview-fill"></div></div>
        </div>
      </div>
    </section>
  </div>`;
}

function dots(n) { return n ? '' : ''; }
function drawer() {
  const d = state.selected;
  if (!d) return '';
  return `
  <div class="overlay" data-action="lib:close"></div>
  <aside class="drawer">
    <div class="drawer__head">
      <div class="eyebrow">Detalle del documento</div>
      <button class="btn btn--icon" data-action="lib:close" aria-label="Cerrar">✕</button>
    </div>
    <div class="g8">
      <div class="drawer-name">${esc(d.name)}</div>
      <div class="row wrap"><span class="tag tag--mono">.md</span><span class="tag tag--outline">${esc(d.ext)}</span>${statusBadge(d.status)}</div>
    </div>
    <div class="g8">
      <div class="eyebrow">Vista previa (MD)</div>
      <pre class="md md--short">${esc(d.preview)}</pre>
    </div>
    <div class="g8">
      <div class="eyebrow">Información</div>
      <div class="info">
        <div class="info__row"><span>Tipo</span><span>${esc(d.type)}</span></div>
        <div class="info__row"><span>Carpeta</span><span>${esc(d.folder)}</span></div>
        <div class="info__row"><span>Fecha de ingreso</span><span>${fmtDate(d.created_at)}</span></div>
        <div class="info__row"><span>Cargado por</span><span>${esc(d.uploaded_by)}</span></div>
        <div class="info__row"><span>Confianza</span><span>${d.confidence}%</span></div>
        <div class="info__row"><span>Tamaño original</span><span>${fmtSize(d.size_bytes)}</span></div>
        <div class="info__row"><span>Integridad</span><span class="mono">sha256:${esc((d.sha256 || '').slice(0, 12))}…</span></div>
      </div>
      <div class="row wrap">${(d.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>
    </div>
    <div class="g8">
      <div class="eyebrow">Original archivado</div>
      <div class="box row orig-row">
        <span class="orig-ico">${svg('doc', 22)}</span>
        <div class="g4 grow"><b class="orig-name">${esc(d.original_filename)}</b><span class="muted">${fmtSize(d.size_bytes)}</span></div>
      </div>
      <div class="row wrap">
        <a class="btn btn--accent" href="/api/documents/${d.id}/download">Descargar original</a>
        <a class="btn btn--ghost" href="/api/documents/${d.id}/markdown" target="_blank" rel="noopener">Ver MD</a>
        <button class="btn btn--ghost" data-action="lib:review" data-id="${d.id}">Revisar</button>
      </div>
    </div>
    <div class="g8">
      <div class="eyebrow">Historial</div>
      <div class="history">
        ${(d.history || []).slice().reverse().map((h) => `<div class="history__item"><span class="dot"></span><span>${esc(h.text)}${h.at ? ` · ${fmtDate(h.at)}` : ''}</span></div>`).join('') || '<span class="muted">Sin eventos.</span>'}
      </div>
    </div>
  </aside>`;
}

function viewHtml() {
  switch (state.view) {
    case 'ask': return viewAsk();
    case 'upload': return viewUpload();
    case 'library': return viewLibrary();
    case 'search': return viewSearch();
    case 'review': return viewReview();
    case 'config': return viewConfig();
    default: return viewHome();
  }
}

function render() {
  const active = document.activeElement;
  const keepId = active && (active.tagName === 'INPUT' && ['text','search',''].includes(active.type)) ? active.id : null;

  $('#nav').innerHTML = NAV.map((n) => `<button class="navlink ${state.view === n[0] ? 'on' : ''}" data-action="nav" data-view="${n[0]}">${svg(n[2], 20)}${n[1]}</button>`).join('');
  $('#bnav').innerHTML = NAV.filter((n) => n[0] !== 'config').map((n) => `<button class="bnav ${state.view === n[0] ? 'on' : ''}" data-action="nav" data-view="${n[0]}">${svg(n[2], 21)}${n[1].split(' ')[0]}</button>`).join('');
  $('#crumb').innerHTML = `<span>Empresa S.A.</span><span>/</span><b>${CRUMB[state.view] || ''}</b>`;
  $('#view').innerHTML = viewHtml() + drawer();
  const v = $('#view'); v.classList.remove('anim'); void v.offsetWidth; v.classList.add('anim');

  if (keepId) {
    const el = document.getElementById(keepId);
    if (el) {
      el.focus();
      try { const n = el.value.length; el.setSelectionRange(n, n); } catch (e) {}
    }
  }
}

async function setView(view) {
  if (view !== 'library') { state.showSheet = false; state.selected = null; }
  state.view = view;
  render();
  if (view === 'library') { await refresh(); render(); }
  if (view === 'search' && state.results === null) await runSearch();
}

/* ---------- búsqueda ---------- */
function sfParams() {
  const f = state.sf, p = new URLSearchParams();
  p.set('limit', '100');
  p.set('sort', f.sort || 'recent');
  if (f.q.trim()) p.set('q', f.q.trim());
  if (f.type) p.set('type', f.type);
  if (f.ext) p.set('ext', f.ext);
  if (f.status) p.set('status', f.status);
  if (f.by) p.set('by', f.by);
  if (f.from) p.set('date_from', f.from);
  if (f.to) p.set('date_to', f.to);
  return p;
}

async function runSearch() {
  state.searching = true;
  if (state.view === 'search') render();
  try {
    state.results = await api('/api/documents?' + sfParams().toString());
  } catch (e) {
    state.results = { total: 0, items: [] };
    toast('Error al buscar: ' + e.message, 'err');
  }
  state.searching = false;
  if (state.view === 'search') render();
}

/* ---------- asistente ---------- */
async function doAsk(question) {
  const q = String(question || '').trim();
  if (!q) { toast('Escribe una pregunta.', 'err'); return; }
  state.ask = { loading: true, result: null, question: q };
  state.selected = null; state.showSheet = false;
  state.view = 'ask';
  render();
  try {
    const res = await api('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q })
    });
    state.ask = { loading: false, result: res, question: q };
  } catch (e) {
    state.ask = { loading: false, result: null, question: q };
    toast('No se pudo responder: ' + e.message, 'err');
  }
  render();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

/* ---------- subida ---------- */
async function uploadFiles(files) {
  const list = Array.from(files || []);
  if (!list.length) return;
  if (!state.upload.confirm) {
    toast('Marca la confirmación: el escaneo debe verse completo y legible.', 'err');
    return;
  }
  let last = null;
  for (const file of list) {
    state.upload = { busy: true, file: file.name, result: null, error: null, confirm: true };
    state.view = 'upload';
    render();
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('uploaded_by', 'Ana Gómez');
      last = await api('/api/documents', { method: 'POST', body: fd });
    } catch (e) {
      state.upload = { busy: false, file: '', result: null, error: file.name + ': ' + e.message, confirm: true };
      render();
      return;
    }
  }
  state.upload = { busy: false, file: '', result: last, error: null, confirm: true };
  await refresh();
  render();
  toast('Documento procesado y clasificado.', 'ok');
}

/* ---------- detalle / revisión ---------- */
async function openDoc(id) {
  try {
    state.selected = await api('/api/documents/' + id);
    state.showSheet = true;
    render();
  } catch (e) { toast(e.message, 'err'); }
}

async function openReview(id) {
  try {
    const doc = await api('/api/documents/' + id);
    state.reviewDoc = doc;
    state.reviewFolder = doc.folder && !doc.folder.includes('_por-clasificar') ? doc.folder : '';
    state.reviewMarkdown = null;
    state.reviewMarkdownId = doc.id;
    try {
      const res = await fetch('/api/documents/' + id + '/markdown');
      if (res.ok) state.reviewMarkdown = await res.text();
    } catch (e) {}
    state.selected = null; state.showSheet = false;
    state.view = 'review';
    render();
    window.scrollTo(0, 0);
  } catch (e) { toast(e.message, 'err'); }
}

async function patchDoc(id, payload) {
  return api('/api/documents/' + id + '/classify', {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
}

async function acceptReview() {
  const d = state.reviewDoc;
  if (!d) return;
  if (!state.reviewFolder) { toast('Elige una carpeta destino.', 'err'); return; }
  try {
    await patchDoc(d.id, { action: 'aceptar', folder: state.reviewFolder });
    await refresh();
    toast('Documento archivado en ' + state.reviewFolder, 'ok');
    state.reviewDoc = null;
    state.view = 'library';
    render();
  } catch (e) { toast(e.message, 'err'); }
}

async function discardReview() {
  const d = state.reviewDoc;
  if (!d) return;
  if (!window.confirm('¿Descartar «' + d.name + '»? Podrá volver a subirse más adelante.')) return;
  try {
    await patchDoc(d.id, { action: 'descartar' });
    await refresh();
    toast('Documento descartado.', 'ok');
    state.reviewDoc = null;
    state.view = 'library';
    render();
  } catch (e) { toast(e.message, 'err'); }
}

async function rescanReview() {
  const d = state.reviewDoc;
  if (!d) return;
  if (!window.confirm('¿Volver a extraer el texto y reclasificar «' + d.name + '»?')) return;
  try {
    const doc = await patchDoc(d.id, { action: 'reescanear' });
    state.reviewDoc = doc;
    state.reviewFolder = doc.folder && !doc.folder.includes('_por-clasificar') ? doc.folder : '';
    state.reviewMarkdown = null;
    try {
      const res = await fetch('/api/documents/' + doc.id + '/markdown');
      if (res.ok) state.reviewMarkdown = await res.text();
    } catch (e) {}
    await refresh();
    render();
    toast('Documento reescaneado.', 'ok');
  } catch (e) { toast(e.message, 'err'); }
}

/* ---------- tema ---------- */
function applyTheme() {
  document.documentElement.style.setProperty('--accent', state.accent);
  document.documentElement.classList.toggle('light', state.light);
  try {
    localStorage.setItem('ac-theme', state.light ? 'light' : 'dark');
    localStorage.setItem('ac-accent', state.accent);
  } catch (e) {}
}

/* ---------- eventos ---------- */
document.addEventListener('click', async (e) => {
  const el = e.target.closest('[data-action]');
  if (!el) return;
  const action = el.dataset.action;

  if (action === 'nav') { await setView(el.dataset.view); window.scrollTo(0, 0); return; }
  if (action === 'ask:home') {
    const i = document.getElementById('in-home-ask');
    doAsk(i ? i.value : '');
    return;
  }
  if (action === 'ask:submit') {
    const i = document.getElementById('in-ask') || document.getElementById('in-home-ask');
    doAsk(i ? i.value : '');
    return;
  }
  if (action === 'ask:suggest') { doAsk(el.dataset.q); return; }
  if (action === 'ask:again') { state.ask = { loading: false, result: null, question: '' }; render(); return; }
  if (action === 'ask:cite') {
    const target = document.getElementById('src-' + el.dataset.n);
    if (target) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
    return;
  }
  if (action === 'lib:open') { await openDoc(Number(el.dataset.id)); return; }
  if (action === 'lib:close') { state.selected = null; state.showSheet = false; render(); return; }
  if (action === 'lib:review') { await openReview(Number(el.dataset.id)); return; }
  if (action === 'lib:status') { state.lib.status = el.dataset.status; render(); return; }
  if (action === 'lib:clear') { state.lib = { q: '', status: '' }; render(); return; }
  if (action === 'upload:pick') { document.getElementById('file-input').click(); return; }
  if (action === 'upload:review') { await openReview(Number(el.dataset.id)); return; }
  if (action === 'upload:clear') {
    state.upload = { busy: false, file: '', result: null, error: null, confirm: state.upload.confirm };
    render();
    return;
  }
  if (action === 'search:clear') {
    state.sf = { q: '', type: '', ext: '', status: '', by: '', from: '', to: '', sort: 'recent' };
    state.results = null;
    await runSearch();
    return;
  }
  if (action === 'config:theme') { state.light = el.dataset.theme === 'light'; applyTheme(); render(); return; }
  if (action === 'config:accent') { state.accent = el.dataset.hex; applyTheme(); render(); return; }
  if (action === 'review:folder') { state.reviewFolder = el.dataset.folder; render(); return; }
  if (action === 'review:accept') { await acceptReview(); return; }
  if (action === 'review:discard') { await discardReview(); return; }
  if (action === 'review:rescan') { await rescanReview(); return; }
});

let libTimer = null, searchTimer = null;
const SEARCH_BINDS = ['sf-type', 'sf-ext', 'sf-status', 'sf-by', 'sf-sort', 'sf-from', 'sf-to'];

document.addEventListener('input', (e) => {
  const t = e.target;
  const bind = t.dataset && t.dataset.bind;
  if (!bind) return;
  if (bind === 'lib-q') {
    state.lib.q = t.value;
    clearTimeout(libTimer);
    libTimer = setTimeout(render, 140);
    return;
  }
  if (bind === 'sf-q') {
    state.sf.q = t.value;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(runSearch, 280);
    return;
  }
});

document.addEventListener('change', (e) => {
  const t = e.target;
  const bind = t.dataset && t.dataset.bind;
  if (!bind) return;
  if (bind === 'upload-confirm') { state.upload.confirm = t.checked; return; }
  if (SEARCH_BINDS.includes(bind)) {
    state.sf[bind.slice(3)] = t.value;
    runSearch();
  }
});

document.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && e.target && e.target.dataset && e.target.dataset.enter === 'ask') {
    e.preventDefault();
    doAsk(e.target.value);
    return;
  }
  if (e.key === 'Escape' && state.selected) {
    state.selected = null;
    state.showSheet = false;
    render();
  }
});

document.getElementById('file-input').addEventListener('change', (e) => {
  const files = Array.from(e.target.files || []);
  e.target.value = '';
  if (files.length) uploadFiles(files);
});

document.addEventListener('dragover', (e) => {
  const dz = e.target.closest && e.target.closest('[data-dropzone]');
  if (!dz) return;
  e.preventDefault();
  dz.classList.add('over');
});
document.addEventListener('dragleave', (e) => {
  const dz = e.target.closest && e.target.closest('[data-dropzone]');
  if (dz) dz.classList.remove('over');
});
document.addEventListener('drop', (e) => {
  const dz = e.target.closest && e.target.closest('[data-dropzone]');
  if (!dz) return;
  e.preventDefault();
  dz.classList.remove('over');
  if (e.dataTransfer && e.dataTransfer.files.length) uploadFiles(e.dataTransfer.files);
});

/* ---------- inicio ---------- */
applyTheme();
render();
refresh().then(() => {
  if (state.view === 'home' || state.view === 'library') render();
});
})();
