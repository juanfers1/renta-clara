import {
  DEMO,
  items,
  money,
  dateLabel,
  freshState,
  normalizeState,
  getCase,
  isPrepared,
  preparedCount,
  pendingCount,
  availableDocuments,
  availableDocument,
  progress,
  scenarioResult,
  updateCase,
  reviewPackage,
} from "./model.mjs?v=7";
import {
  filterReviewItems,
  queueNavigation,
  detailHref,
  reviewHref,
  finishHref,
  disclosureSourceHref,
} from "./journey.mjs?v=7";
import {
  brandMark,
  artNames,
  pictogram,
  documentArtwork,
  itemArtwork,
  compactNavIcon,
} from "./identity-art.mjs?v=7";
import {
  overviewNextAction,
  readinessMessage,
} from "./review-presentation.mjs?v=7";

const app = document.querySelector("#app");
const dialog = document.querySelector("#workspace-dialog");
const isolatedQA =
  new URLSearchParams(location.search).get("prueba") === "refinamiento";
const storageKey = isolatedQA
  ? "renta-clara-refinement-qa-v2"
  : "renta-clara-review-v2";
let state = freshState();
let storageAvailable = true;
try {
  state = normalizeState(JSON.parse(localStorage.getItem(storageKey)));
} catch {
  storageAvailable = false;
}
let lastRoute = "";
let dialogContext = null;
let returnFocus = null;
let toastTimer;
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const valueLabel = (value) =>
  typeof value === "number" ? money(value) : value;
const paths = {
  home: '<path d="m3 10 9-7 9 7M5 9v12h14V9M9 21v-8h6v8"/>',
  review:
    '<rect x="5" y="3" width="15" height="18" rx="3"/><path d="m8 8 1 1 2-2m-3 8 1 1 2-2m3-6h3m-3 7h3"/>',
  file: '<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6"/>',
  result: '<path d="M4 20h17M6 16v-4m6 4V4m6 12V9"/>',
  arrow: '<path d="M5 12h14m-5-5 5 5-5 5"/>',
  back: '<path d="M19 12H5m5-5-5 5 5 5"/>',
  chevron: '<path d="m9 5 7 7-7 7"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  search: '<circle cx="10" cy="10" r="6"/><path d="m15 15 5 5"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.1"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  spark:
    '<path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5z"/>',
  download: '<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  reset: '<path d="M3 10a9 9 0 1 1 1 7M3 4v6h6"/>',
  compare: '<path d="M4 7h16l-4-4M20 17H4l4 4"/>',
  note: '<path d="M4 3h16v15l-4 3H4zM8 8h8m-8 4h6"/>',
};
const icon = (name) =>
  artNames.includes(name)
    ? pictogram(name)
    : `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${paths[name] ?? paths.file}</svg>`;
const mark = brandMark;
const illustration = `<svg class="review-illustration" viewBox="0 0 350 230" fill="none" aria-hidden="true">
  <ellipse cx="180" cy="211" rx="127" ry="9" fill="#102e2d" opacity=".45"/>
  <path d="M25 138c34-76 61-65 88-10 24 48 63 31 91-20s63-57 112-23" stroke="#7bbca0" stroke-width="2" stroke-dasharray="5 7"/>
  <g transform="rotate(-9 105 113)"><rect x="51" y="33" width="117" height="154" rx="14" fill="#d2ebd7" stroke="#102e2d" stroke-width="3"/><path d="M145 38v22h22" stroke="#173f3d" stroke-width="3"/><path d="M74 70h49M74 88h68M74 106h49" stroke="#173f3d" stroke-width="4" stroke-linecap="round"/><rect x="73" y="129" width="73" height="32" rx="6" fill="#9de66f" stroke="#173f3d" stroke-width="2"/><path d="M85 145h48" stroke="#173f3d" stroke-width="3" stroke-linecap="round"/></g>
  <g transform="rotate(7 215 139)"><rect x="165" y="58" width="104" height="137" rx="12" fill="#f7f8ef" stroke="#102e2d" stroke-width="3"/><path d="M188 87h53M188 105h45M188 123h53" stroke="#173f3d" stroke-width="3" stroke-linecap="round"/><rect x="187" y="142" width="58" height="28" rx="5" fill="#e3eebb" stroke="#173f3d" stroke-width="2"/></g>
  <circle cx="211" cy="147" r="35" fill="#c4f49e" fill-opacity=".55" stroke="#173f3d" stroke-width="5"/><path d="m237 174 24 25" stroke="#102e2d" stroke-width="10" stroke-linecap="round"/>
  <circle cx="291" cy="48" r="27" fill="#9de66f" stroke="#102e2d" stroke-width="3"/><path d="M291 33v30m8-23c-5-6-16-4-16 2 0 7 17 3 17 11 0 7-12 9-18 3" stroke="#173f3d" stroke-width="2.5" stroke-linecap="round"/>
  <path d="m38 42 3 8 8 3-8 3-3 8-3-8-8-3 8-3Zm275 108 2 6 6 2-6 2-2 6-2-6-6-2 6-2Z" fill="#9de66f"/>
</svg>`;

function save(next) {
  state = normalizeState(next);
  try {
    localStorage.setItem(storageKey, JSON.stringify(state));
    storageAvailable = true;
  } catch {
    storageAvailable = false;
  }
}
function toast(message) {
  const live = document.querySelector("#status-message");
  live.textContent = "";
  requestAnimationFrame(() => {
    live.textContent = message;
    live.classList.add("visible");
  });
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => live.classList.remove("visible"), 6500);
}
function route() {
  const [path, query = ""] = (
    location.hash.replace(/^#\/?/, "") || "inicio"
  ).split("?");
  const [page, id] = path.split("/");
  return { page, id, path, query: new URLSearchParams(query) };
}
function setQuery(updates) {
  const current = route();
  Object.entries(updates).forEach(([key, value]) =>
    value ? current.query.set(key, value) : current.query.delete(key),
  );
  history.replaceState(
    null,
    "",
    `#/${current.path}${current.query.size ? `?${current.query}` : ""}`,
  );
}
function sourceURL(doc, field = "", page = 1, path = route().path) {
  const query = new URLSearchParams(route().query);
  query.set("documento", doc);
  query.set("pagina", page);
  if (field) query.set("campo", field);
  else query.delete("campo");
  return `#/${path}?${query}`;
}
const badge = (text, tone = "neutral") =>
  `<span class="badge ${tone}">${esc(text)}</span>`;
const displayItem = (item) =>
  item.id === "medicina-prepagada" && state.healthAttached
    ? {
        ...item,
        tag: "Lectura pendiente",
        short:
          "Recibimos el soporte de ejemplo. Su lectura y el cruce con tu respuesta siguen pendientes.",
        explanation:
          "El soporte de ejemplo está disponible, pero no se han extraído ni cruzado sus datos. Los $2.400.000 del cuestionario siguen siendo un valor informado: recibir un documento no valida una deducción.",
        next: "Prepara el contexto para que se lean y contrasten los datos del soporte antes de evaluar su posible tratamiento.",
      }
    : item;
const caseStatus = (item) =>
  isPrepared(state, item.id)
    ? badge("Preparado para revisión", "blue")
    : getCase(state, item.id).request
      ? badge("Solicitud sin enviar")
      : badge(
          displayItem(item).tag,
          item.kind === "difference" ? "coral" : "amber",
        );
function nav(page, label, name, current, mobile = false) {
  const selected =
    page === current || (page === "revisar" && current === "detalle");
  return `<a class="${mobile ? "mobile-link" : "nav-link"} ${selected ? "selected" : ""}" href="#/${page}" ${selected ? 'aria-current="page"' : ""}>${mobile ? compactNavIcon(name) : icon(name)}<span>${label}</span>${page === "revisar" && !mobile ? `<span class="nav-number" title="Asuntos aún sin revisión profesional">${items.length}</span>` : ""}</a>`;
}
function shell(content, current) {
  const names = {
    inicio: "Resumen",
    revisar: "Por revisar",
    detalle: "Por revisar",
    documentos: "Soportes",
    resumen: "Resultado",
  };
  return `<div class="app-shell"><aside class="sidebar">
    <a class="brand" href="#/inicio" aria-label="Renta Clara, ir al resumen">${mark}<span translate="no">Renta Clara<span class="brand-caption">Tu renta, con contexto</span></span></a>
    <div class="workspace-label">Tu declaración <span>2025</span></div><nav class="side-nav" aria-label="Navegación principal">${nav("inicio", "Resumen", "home", current)}${nav("revisar", "Por revisar", "review", current)}${nav("documentos", "Soportes", "file", current)}${nav("resumen", "Resultado", "result", current)}</nav>
    <div class="sidebar-bottom"><div class="human-mini">${icon("reviewer")}<span>Revisión profesional<strong>No iniciada</strong></span></div><button class="quiet-button" data-action="reset">${icon("reset")}Reiniciar demo</button><div class="sidebar-person"><span class="avatar">LG</span><span>Laura Gómez<small>Perfil de demostración</small></span></div></div>
  </aside><div class="main-wrap"><header class="topbar"><a class="mobile-brand" href="#/inicio" aria-label="Renta Clara, ir al resumen">${mark}<span translate="no">Renta Clara</span></a><div class="breadcrumb">Mi declaración <span>/</span> ${names[current]}</div><div class="topbar-right">${badge(isolatedQA ? "Prueba aislada" : "Demo", "demo")}<span class="year-label">Año gravable 2025</span><span class="avatar small" aria-label="Laura Gómez, perfil ficticio">LG</span></div></header>
  <main id="main-content" tabindex="-1">${content}<footer class="product-footer"><span>${icon(storageAvailable ? "check" : "info")}${storageAvailable ? "Cambios guardados en este navegador" : "Guardado temporal: este navegador no permite conservar cambios"}</span><span>Datos ficticios. No se envía información a la DIAN.</span><button class="quiet-button mobile-reset" data-action="reset">${icon("reset")}Reiniciar demo</button></footer></main></div>
  <nav class="mobile-nav" aria-label="Navegación móvil">${nav("inicio", "Resumen", "home", current, true)}${nav("revisar", "Revisar", "review", current, true)}${nav("documentos", "Soportes", "file", current, true)}${nav("resumen", "Resultado", "result", current, true)}</nav></div>`;
}
function heading(title, description, extra = "") {
  return `<div class="page-heading"><div><h1 tabindex="-1">${title}</h1>${description ? `<p>${description}</p>` : ""}</div>${extra}</div>`;
}
function documentRow(doc) {
  return `<li><a class="document-row" href="${sourceURL(doc.id, doc.fields[0].key, doc.fields[0].page)}"><span class="file-tile">${documentArtwork(doc.id)}</span><span class="document-copy"><strong>${doc.title}</strong><small>${doc.pages} ${doc.pages === 1 ? "página" : "páginas"} de ejemplo · ${doc.extracted ? "Datos extraídos" : "Lectura pendiente"}</small></span>${icon("chevron")}</a></li>`;
}
function stageStrip() {
  const extractedFields = availableDocuments(state)
    .filter((doc) => doc.extracted)
    .reduce((total, doc) => total + doc.fields.length, 0);
  return `<section class="stage-strip" aria-label="Cuatro estados de la evidencia"><div>${icon("file")}<span>Documento recibido<strong>${availableDocuments(state).length} soportes de ejemplo</strong></span></div><div>${icon("scan")}<span>Datos extraídos<strong>${extractedFields} campos del demo</strong></span></div><div>${icon("compare")}<span>Cruce completado<strong>2 comparaciones, con diferencias</strong></span></div><div>${icon("reviewer")}<span>Revisión humana<strong>No iniciada</strong></span></div></section>`;
}
function overview() {
  const prep = progress(state);
  const heroAction = overviewNextAction(state);
  const candidate = items.find((item) => !isPrepared(state, item.id));
  const next = candidate ? displayItem(candidate) : null;
  return `<section class="page overview-page">${heading("Tu renta, más clara.", "Hola, Laura. Estos son tus soportes, tus pendientes y el siguiente paso.", badge("No presentada"))}
    <section class="overview-hero" aria-labelledby="hero-title"><div class="hero-copy"><div class="hero-label">Tu borrador de 2025</div><h2 id="hero-title">Vamos paso a paso.</h2><p>${next ? `Hay ${pendingCount(state)} ${pendingCount(state) === 1 ? "asunto por preparar" : "asuntos por preparar"} para una revisión profesional. Cada cifra tiene una historia: empecemos por su soporte.` : "Preparaste los 4 asuntos del demo. Reúne el paquete sin confundir preparación con aprobación profesional."}</p><a class="button primary hero-next-action" href="${heroAction.href}">${heroAction.label}${icon("arrow")}</a><div class="progress-heading"><span>Preparación del expediente</span><strong>${prep.complete} de ${prep.total} controles · ${prep.percent} %</strong></div><progress value="${prep.complete}" max="${prep.total}" aria-label="Controles de preparación completados">${prep.percent} %</progress><details class="progress-details"><summary>Qué cuenta este progreso ${icon("down")}</summary><ul>${prep.checks.map((check) => `<li>${icon(check.complete ? "check" : "clock")}<span>${check.label}</span><span>${check.complete ? "Listo en el demo" : "Pendiente"}</span></li>`).join("")}</ul><p>No mide exactitud tributaria ni revisión profesional.</p></details></div>${illustration}</section>
    ${stageStrip()}
    <div class="overview-grid"><section class="next-panel"><div class="section-header"><h2>Qué revisar ahora</h2><a class="text-link" href="#/revisar">Ver los 4 asuntos ${icon("arrow")}</a></div>${next ? `<div class="next-issue"><div class="issue-meta">${badge(`Prioridad ${next.priority}`, next.priority === "alta" ? "coral" : "amber")}<span>${next.category}</span></div><h3>${next.title}</h3><p>${next.short}</p><div class="next-amount"><strong>${money(next.amount)}</strong><span>${next.amountLabel}</span></div><a class="button primary" href="#/detalle/${next.id}">Revisar este asunto ${icon("arrow")}</a></div>` : `<div class="ready-panel">${icon("file")}<h3>Tu contexto ya está preparado.</h3><p>Los 4 asuntos siguen necesitando revisión profesional. Ahora puedes preparar su paquete.</p><a class="button primary" href="#/resumen">Ver resultado y paquete ${icon("arrow")}</a></div>`}<div class="next-foot">${icon("info")}Prioridad no significa error confirmado. Abrir un asunto no lo resuelve.</div></section>
    <section class="documents-panel"><div class="section-header"><h2>Tus soportes</h2><span>${availableDocuments(state).length} disponibles</span></div><ul class="document-list">${availableDocuments(state).slice(0, 3).map(documentRow).join("")}</ul><a class="text-link all-documents" href="#/documentos">Ver todos los soportes ${icon("arrow")}</a><div class="missing-note">${icon(state.healthAttached ? "file" : "info")}<span>${state.healthAttached ? "Certificado de salud de ejemplo añadido. Su lectura sigue pendiente." : "Falta el certificado de medicina prepagada."}<a href="#/detalle/medicina-prepagada">${state.healthAttached ? "Ver su estado" : "Ver qué necesitas"}</a></span></div></section></div>
    <div class="demo-note">${icon("info")}<p>Estás explorando una demostración con datos ficticios. No valida documentos, no calcula una obligación tributaria real y no presenta declaraciones.</p></div></section>`;
}
function filteredItems(query) {
  return filterReviewItems(state, query, items.map(displayItem));
}
function reviewRow(item) {
  const href = detailHref(
    item.id,
    route().query,
    filteredItems(route().query).map((entry) => entry.id),
  );
  return `<li><a class="review-row" href="${href}"><span class="issue-glyph ${item.priority}">${itemArtwork(item.id)}</span><span class="review-main"><span class="review-top"><span class="priority-label ${item.priority}">Prioridad ${item.priority}</span><span class="category-label">${item.category}</span></span><strong>${item.title}</strong><span class="review-description">${item.short}</span><span class="review-status">${caseStatus(item)}</span></span><span class="review-value"><strong>${money(item.amount)}</strong><small>${item.amountLabel}</small></span><span class="row-arrow">${icon("arrow")}</span></a></li>`;
}
const emptyResults = () =>
  `<li class="empty-state">${icon("search")}<h2>No encontramos asuntos con esos filtros.</h2><p>Prueba otra palabra o vuelve a mostrar todos.</p><button class="button secondary" data-action="clear-filters">Quitar filtros</button></li>`;
function reviewList(query) {
  const visible = filteredItems(query);
  return `<section class="page">${heading("Por revisar", "Una fuente clara, una explicación y un paso concreto para cada asunto.", `<span class="heading-count">${pendingCount(state)} por preparar <span>· ${preparedCount(state)} preparados</span></span>`)}
    <div class="review-tools"><div class="filter-buttons" role="group" aria-label="Filtrar por prioridad">${[
      ["", "Todos"],
      ["alta", "Alta"],
      ["media", "Media"],
      ["baja", "Baja"],
    ]
      .map(
        ([value, label]) =>
          `<button data-filter="${value}" aria-pressed="${(query.get("prioridad") ?? "") === value}" class="filter-button ${(query.get("prioridad") ?? "") === value ? "active" : ""}">${label}</button>`,
      )
      .join(
        "",
      )}</div><label class="search-control">${icon("search")}<span class="sr-only">Buscar asuntos</span><input type="search" name="q" id="search-issues" autocomplete="off" placeholder="Buscar por asunto o fuente…" value="${esc(query.get("q") ?? "")}"></label></div>
    <div class="list-meta"><span id="result-count" role="status" aria-live="polite">${visible.length} de 4 asuntos</span><label>Mostrar <select id="case-state" name="estado"><option value="" ${!query.get("estado") ? "selected" : ""}>Todos los estados</option><option value="pendientes" ${query.get("estado") === "pendientes" ? "selected" : ""}>Por preparar</option><option value="preparados" ${query.get("estado") === "preparados" ? "selected" : ""}>Preparados para revisión</option></select></label></div>
    <ul class="review-list" id="issue-results">${visible.length ? visible.map(reviewRow).join("") : emptyResults()}</ul><div class="review-guidance">${icon("reviewer")}<div><h2>Preparado no significa aprobado.</h2><p>Una propuesta o una nota ayuda a una persona experta a revisar. Los 4 asuntos siguen sin validación profesional.</p></div><a class="text-link" href="#/resumen">Ver el resultado ${icon("arrow")}</a></div></section>`;
}
function refreshResults() {
  const current = route();
  const visible = filteredItems(current.query);
  document.querySelector("#issue-results").innerHTML = visible.length
    ? visible.map(reviewRow).join("")
    : emptyResults();
  document.querySelector("#result-count").textContent =
    `${visible.length} de 4 asuntos`;
  document.querySelectorAll("[data-filter]").forEach((button) => {
    const active =
      (current.query.get("prioridad") ?? "") === button.dataset.filter;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
}
function sourceCard(source, index) {
  const available = !source.doc || availableDocument(state, source.doc);
  return `<div class="source-card ${!available ? "absent" : ""}"><div class="source-card-label">${icon(source.doc ? "file" : "note")}<span>${source.label}</span></div><strong class="source-value">${available ? valueLabel(source.value) : "Sin documento"}</strong><span class="source-location">${source.doc && available ? `Página ${source.page} · ${source.doc === "health" ? "Valor del ejemplo, sin extraer" : "Campo extraído en el demo"}` : source.doc ? "Pendiente de recibir" : "Respuesta informada, no verificada"}</span>${source.doc && available ? `<a class="text-link source-link" href="${sourceURL(source.doc, source.field, source.page)}">Ver origen ${icon("arrow")}</a>` : `<span class="source-manual">${index === 0 ? "Dato conservado del cuestionario" : "No es una fuente confirmada"}</span>`}</div>`;
}
function evidenceSteps(item) {
  const received = item.id !== "medicina-prepagada" || state.healthAttached;
  const extracted = item.id !== "medicina-prepagada";
  return `<dl class="evidence-steps"><div><dt>Documento recibido</dt><dd>${received ? "Disponible en el demo" : "Pendiente"}</dd></div><div><dt>Datos extraídos</dt><dd>${extracted ? "Lectura simulada" : "Pendiente"}</dd></div><div><dt>Cruce completado</dt><dd>${item.crossed ? "Sí, con diferencia" : "Pendiente"}</dd></div><div><dt>Revisión humana</dt><dd class="human-pending">No iniciada</dd></div></dl>`;
}
function paper(doc, field = "", page = 1, large = false) {
  const visible = doc.fields.filter((value) => value.page === Number(page));
  return `<div class="document-paper ${large ? "large" : ""}"><div class="paper-demo">Reproducción de demostración</div><div class="paper-brand">${icon("file")}<span>${doc.issuer}</span></div><h3>${doc.title}</h3><p class="paper-period">Año gravable 2025 · Titular: Laura Gómez (ficticia)</p><div class="paper-divider"></div>${visible.map((value) => `<div class="document-field ${value.key === field ? "highlight" : ""}"><span>${value.label}</span><strong>${valueLabel(value.value)}</strong>${value.key === field ? "<small>Este es el campo que estás contrastando</small>" : ""}</div>`).join("")}<div class="paper-bottom">No es un certificado auténtico. Todos los nombres y valores son ficticios.<span>Página ${page} de ${doc.pages}</span></div></div>`;
}
function detail(item) {
  item = displayItem(item);
  const record = getCase(state, item.id);
  const primary = availableDocument(state, item.sources[0].doc ?? "health");
  const context = route().query;
  const navigation = queueNavigation(
    item.id,
    context.has("cola")
      ? context.get("cola").split(",")
      : filteredItems(context).map((entry) => entry.id),
  );
  if (!context.has("cola")) setQuery({ cola: navigation.ids.join(",") });
  const next = items.find((candidate) => candidate.id === navigation.nextId);
  const cue = {
    "saldo-bancolombia": "Pide al banco el detalle del saldo reportado.",
    "retencion-laboral": "Pregunta a nómina si hay un certificado corregido.",
    "medicina-prepagada": state.healthAttached
      ? "Pide revisar el soporte recibido antes de evaluar el pago."
      : "Consigue el certificado anual de medicina prepagada.",
    "intereses-vivienda": "Describe tu participación y quién pagó las cuotas.",
  }[item.id];
  return `<section class="page detail-page"><div class="detail-nav-top"><a class="back-link" href="${reviewHref(context)}">${icon("back")}Volver a la lista</a><span class="queue-position">Asunto ${navigation.index + 1} de ${navigation.total}</span></div><div class="detail-meta">${badge(`Prioridad ${item.priority}`, item.priority === "alta" ? "coral" : "amber")}<span>${item.category}</span>${caseStatus(item)}</div>${heading(item.title, "")}
    <div class="detail-grid"><div class="detail-main"><section class="comparison-panel" aria-labelledby="comparison-title"><div class="section-header"><h2 id="comparison-title">Lo que muestran las fuentes</h2>${icon("compare")}</div><div class="source-comparison">${item.sources.map(sourceCard).join("")}</div><div class="difference-band"><span>${item.kind === "difference" ? "Diferencia por aclarar" : item.kind === "missing" ? "Valor informado, sin cruce completo" : "Intereses antes de evaluar participación"}</span><strong>${money(item.amount)}</strong></div></section>
    <section class="next-step-cue" aria-label="Siguiente paso recomendado">${icon("arrow")}<div><strong>Tu siguiente paso</strong><p>${cue}</p></div></section>
    <details class="explanation-details" ${context.get("explicacion") === "abierta" ? "open" : ""}><summary><h2>Por qué necesita tu atención</h2>${icon("down")}</summary><p>${item.explanation}</p><details class="context-help"><summary>${icon("spark")}Ayuda para entenderlo ${icon("down")}</summary><p>${item.crossed ? "El comparador solo contrasta valores de las dos fuentes. Una diferencia identifica una pregunta, no un error tributario confirmado." : "El documento y la respuesta del cuestionario cumplen papeles distintos. Hace falta contexto antes de escoger un tratamiento."}</p><small>Explicación predefinida del demo. No consulta una IA ni reemplaza criterio profesional.</small></details></details>
    <section class="action-panel preparation-workflow" aria-labelledby="workflow-title"><h2 id="workflow-title">Prepara el contexto de este asunto</h2><p>Los pasos 1 y 2 ayudan si falta información. Solo guardar la propuesta del paso 3 cambia el estado a “Preparado”.</p><ol class="preparation-steps">
      <li><span class="step-number" aria-hidden="true">1</span><div><h3>Solicita información, si hace falta</h3><p>${item.next}</p><button class="button secondary" data-action="request" data-id="${item.id}">${icon("note")}${record.request ? "Editar borrador de solicitud" : "Redactar solicitud de información"}</button>${item.id === "medicina-prepagada" && !state.healthAttached ? '<button class="text-link" data-action="health">Añadir soporte de ejemplo</button>' : ""}<small>Solo guarda un borrador. No lo envía ni prepara el asunto.</small></div></li>
      <li><span class="step-number" aria-hidden="true">2</span><div><h3>Añade contexto, si lo necesitas</h3><p>Deja una nota sobre lo que no aparece en el documento.</p><button class="button secondary" data-action="note" data-id="${item.id}">${icon("plus")}${record.notes.length ? "Añadir otra nota de contexto" : "Añadir nota de contexto"}</button><small>La nota se guarda; no cambia el estado de preparación.</small></div></li>
      <li class="completion-step"><span class="step-number" aria-hidden="true">3</span><div><div class="completion-heading"><h3>Deja una propuesta para el profesional</h3>${badge(record.proposal ? "Preparado, no aprobado" : "Cuenta como preparación", record.proposal ? "blue" : "neutral")}</div><p>Al guardar la propuesta, este asunto pasa a “Preparado para revisión”. El control del expediente se completa cuando los 4 tienen una propuesta.</p>${record.proposal ? `<details class="saved-proposal"><summary>Ver propuesta guardada ${icon("down")}</summary><p>${esc(record.proposal.text)}</p></details>` : ""}<button class="button primary" data-action="proposal" data-id="${item.id}">${record.proposal ? "Editar propuesta de revisión" : "Definir propuesta para revisión"}${icon("arrow")}</button><small>Preparado no significa verificado ni aprobado por un profesional.</small></div></li>
    </ol></section>
    ${record.request ? `<section class="saved-request"><div>${icon("note")}<h2>Borrador de solicitud</h2>${badge("No enviada")}</div><p>${esc(record.request.text)}</p><button class="text-link" data-action="download-request" data-id="${item.id}">${icon("download")}Descargar solicitud</button></section>` : ""}
    <section class="notes-section"><div class="section-header"><h2>Notas para la revisión <span>${record.notes.length}</span></h2></div>${record.notes.length ? `<ul class="notes-list">${record.notes.map((note, index) => `<li><span class="note-avatar">LG</span><div><strong>Laura · nota del demo</strong><small>${dateLabel(note.date)}</small><p>${esc(note.text)}</p><button class="text-link subtle" data-action="delete-note" data-id="${item.id}" data-index="${index}">Eliminar nota</button></div></li>`).join("")}</ul>` : '<p class="empty-note">Todavía no hay notas. Puedes añadir contexto en el paso 2.</p>'}</section>
    <nav class="queue-navigation" aria-label="Recorrido de asuntos"><span class="queue-position">${navigation.index + 1} de ${navigation.total} en este recorrido</span><a class="next-detail button secondary" href="${next ? detailHref(next.id, context, navigation.ids) : finishHref(context)}">${next ? `Siguiente asunto: ${next.title}` : "Terminar recorrido: ver resumen de revisión"}${icon("arrow")}</a></nav></div>
    <aside class="evidence-panel"><div class="section-header"><h2>Documento de origen</h2>${badge("Ejemplo", "demo")}</div>${primary ? `<div class="paper-preview">${paper(primary, item.sources[0].field ?? "payments", 1)}</div><div class="evidence-info"><strong>${primary.title}</strong><p>Recibido en el demo el ${dateLabel(primary.date)}</p><a class="button secondary full-width" href="${sourceURL(primary.id, item.sources[0].field ?? "payments", 1)}">${icon("search")}Inspeccionar documento</a></div>` : `<div class="no-document">${icon("file")}<h3>Aquí falta un soporte.</h3><p>El valor informado no tiene un certificado vinculado.</p><button class="button secondary" data-action="health">${icon("plus")}Añadir ejemplo</button><small>Solo añade un documento ficticio. No sube archivos privados.</small></div>`}<div class="evidence-info"><h3>Estado de la evidencia</h3>${evidenceSteps(item)}<p class="evidence-caveat">Recibir o extraer datos no equivale a verificar un documento.</p></div></aside></div></section>`;
}
function documentList() {
  return `<section class="page">${heading("Tus soportes", "Consulta el origen de los datos y qué se ha hecho con cada documento.", badge(`${availableDocuments(state).length} disponibles`))}<div class="demo-note">${icon("info")}<p>Son reproducciones sintéticas, no certificados auténticos ni archivos que hayas subido. El demo no realiza OCR real.</p></div><div class="document-catalog">${availableDocuments(
    state,
  )
    .map(
      (doc) =>
        `<article><div class="catalog-top"><span class="file-tile">${documentArtwork(doc.id)}</span><div><h2>${doc.title}</h2><p>${doc.issuer}</p></div>${badge(doc.extracted ? "Datos extraídos (demo)" : "Documento recibido", doc.extracted ? "blue" : "neutral")}</div><dl class="catalog-facts"><div><dt>Recibido (demo)</dt><dd>${dateLabel(doc.date)}</dd></div><div><dt>Páginas (ejemplo)</dt><dd>${doc.pages}</dd></div><div><dt>Revisión humana</dt><dd>No iniciada</dd></div></dl><a class="text-link" href="${sourceURL(doc.id, doc.fields[0].key, doc.fields[0].page)}">Abrir documento ${icon("arrow")}</a></article>`,
    )
    .join(
      "",
    )}</div>${!state.healthAttached ? `<section class="missing-upload"><div>${icon("file")}<h2>Medicina prepagada</h2><p>Hay un dato informado, pero falta el certificado.</p></div><button class="button secondary" data-action="health">${icon("plus")}Añadir certificado de ejemplo</button></section>` : ""}</section>`;
}
function summary() {
  const result = scenarioResult(state);
  const count = preparedCount(state);
  const pending = items.filter((item) => !isPrepared(state, item.id));
  const context = route().query;
  const hasFilters = ["prioridad", "estado", "q"].some((key) =>
    context.has(key),
  );
  const nextAction = pending.length
    ? `<a class="button primary" href="${detailHref(
        pending[0].id,
        new URLSearchParams({ estado: "pendientes" }),
        pending.map((item) => item.id),
      )}">Continuar preparación ${icon("arrow")}</a><small>Próximo: ${pending[0].title}</small>`
    : state.packagePrepared
      ? `<button class="button primary" data-action="download-package">${icon("download")}Descargar paquete demo</button>`
      : `<button class="button primary" data-action="prepare-package">Preparar paquete demo ${icon("arrow")}</button>`;
  return `<section class="page summary-page">${heading("Tu revisión, con contexto.", "Qué has preparado, qué falta y qué sigue necesitando una persona experta.", badge("No presentada"))}
    <section class="readiness-hero" aria-labelledby="readiness-title"><div class="readiness-copy"><div class="readiness-title-row"><h2 id="readiness-title">${count} de 4 asuntos preparados</h2>${pictogram("folder")}</div><p>${readinessMessage(state)}</p><progress value="${count}" max="4" aria-label="Asuntos preparados para revisión">${count} de 4</progress><span>Preparación de contexto, no aprobación tributaria.</span></div><div class="readiness-next"><h3>Qué sigue</h3><p>${pending.length ? `Falta guardar la propuesta de ${pending.length} ${pending.length === 1 ? "asunto" : "asuntos"}. Puedes pedir información o añadir notas antes.` : state.packagePrepared ? "Tu paquete demo está preparado. Puedes descargarlo; no se ha enviado a nadie." : "Las 4 propuestas están guardadas. Reúne el paquete del demo para conservar el contexto."}</p>${nextAction}</div></section>
    ${hasFilters ? `<p class="journey-finished-note">Este resumen muestra el expediente completo. <a class="text-link" href="${reviewHref(context)}">Volver a la lista con tus filtros</a></p>` : ""}
    <div class="readiness-grid"><section class="summary-pending"><div class="section-header"><h2>4 preguntas sin validar</h2>${badge("Revisión pendiente", "amber")}</div><p>${count} de 4 tienen una propuesta guardada. Prepararlas no resuelve estas preguntas.</p><ul>${items.map((item) => `<li><a href="${detailHref(item.id)}">${itemArtwork(item.id)}<span>${item.title}<small>${isPrepared(state, item.id) ? "Propuesta guardada · sin aprobación" : "Falta guardar una propuesta"}</small></span>${icon("chevron")}</a></li>`).join("")}</ul></section>
    <section class="professional-panel"><span class="professional-icon">${icon("reviewer")}</span><div><div class="section-header"><h2>Revisión humana</h2>${badge("No iniciada")}</div><p>${state.packagePrepared ? "El paquete del demo no se ha enviado ni asignado a una persona experta." : "No hay un profesional asignado ni un resultado aprobado. Este prototipo solo prepara el contexto."}</p><div class="professional-meta"><span>Asignación: pendiente</span><span>Declaración: no presentada</span></div><p class="professional-caveat">Documento recibido, datos extraídos y cruce completado no equivalen a revisión humana.</p></div></section></div>
    <section class="illustrative-section" aria-labelledby="illustrative-title"><div class="section-header"><h2 id="illustrative-title">Escenario numérico de ejemplo</h2>${badge("Demo", "demo")}</div><p>No es una liquidación ni un resultado tributario validado.</p><details id="illustrative-calculation" ${context.get("calculo") === "abierto" ? "open" : ""}><summary>Explorar el cálculo ilustrativo ${icon("down")}</summary><div class="result-hero secondary-result"><div><div class="result-label">Escenario ilustrativo · no es una liquidación</div><h3>Saldo del escenario demo</h3><div class="result-amount">${money(result.balance)}</div><p>Se resta una retención a un parámetro ficticio de impuesto. No se calcula una obligación tributaria colombiana.</p></div><div class="scenario-control"><label for="scenario">Comparar retenciones del demo</label><select id="scenario" name="scenario"><option value="exo" ${state.scenario === "exo" ? "selected" : ""}>Exógena · ${money(7600000)}</option><option value="payroll" ${state.scenario === "payroll" ? "selected" : ""}>Certificado laboral · ${money(7920000)}</option></select><span>Explorar no significa escoger la cifra correcta.</span><a href="${sourceURL(result.source, "withholding", result.source === "exo" ? 2 : 1)}">Ver la retención en su fuente ${icon("arrow")}</a></div></div>
    <div class="calculation-detail"><h3>Cómo se forma el escenario</h3><dl><div><dt>Impuesto ilustrativo fijado para el demo</dt><dd>${money(result.exampleTax)}</dd></div><div><dt>Menos retención de la fuente seleccionada</dt><dd>− ${money(result.withholding)}</dd></div><div class="formula-total"><dt>Saldo ilustrativo</dt><dd>${money(result.balance)}</dd></div></dl><p>Los ${money(result.exampleTax)} son un parámetro ficticio, no un cálculo a partir de normas, ingresos o deducciones. Los otros asuntos no se incorporan a esta operación.</p></div>
    <section class="summary-evidence"><div class="section-header"><h3>Datos y fuentes del ejemplo</h3>${icon("file")}</div><ul><li><span>Ingresos laborales<strong>${money(DEMO.income)}</strong></span><a href="${sourceURL("payroll", "income")}" aria-label="Ver fuente de los ingresos laborales">${icon("arrow")}</a></li><li><span>Saldo bancario por contrastar<strong>${money(42850000)}</strong></span><a href="${sourceURL("bank", "balance")}" aria-label="Ver fuente del saldo bancario">${icon("arrow")}</a></li><li><span>Retención de este escenario<strong>${money(result.withholding)}</strong></span><a href="${sourceURL(result.source, "withholding", result.source === "exo" ? 2 : 1)}" aria-label="Ver fuente de la retención">${icon("arrow")}</a></li></ul><p>Inspeccionar la fuente no acredita su exactitud legal.</p></section></details></section>
    <div class="summary-download"><div><h2>Conserva una copia de la revisión.</h2><p>El resumen demo incluye las preguntas pendientes y el escenario ilustrativo.</p></div><button class="button secondary" data-action="download-summary">${icon("download")}Descargar resumen demo</button></div></section>`;
}
function render({ focus = true } = {}) {
  const current = route();
  if (dialog.open) dialog.close();
  const valid = [
    "inicio",
    "revisar",
    "detalle",
    "documentos",
    "resumen",
  ].includes(current.page);
  const item = items.find((value) => value.id === current.id);
  const content = !valid
    ? `<section class="page">${heading("Esta vista no está disponible.", "Vuelve al resumen o elige un asunto de la lista.")}<a class="button primary" href="#/inicio">Volver al resumen</a></section>`
    : current.page === "detalle"
      ? item
        ? detail(item)
        : `<section class="page">${heading("No encontramos ese asunto.", "Elige uno de los 4 asuntos del ejemplo.")}<a class="button primary" href="#/revisar">Ver asuntos</a></section>`
      : current.page === "revisar"
        ? reviewList(current.query)
        : current.page === "documentos"
          ? documentList()
          : current.page === "resumen"
            ? summary()
            : overview();
  app.innerHTML = shell(content, valid ? current.page : "inicio");
  document.title = `${document.querySelector("h1").textContent} · Renta Clara`;
  const changed = lastRoute !== current.path;
  if (changed) window.scrollTo({ top: 0, behavior: "instant" });
  if (focus && changed)
    document.querySelector("h1")?.focus({ preventScroll: true });
  lastRoute = current.path;
  if (current.query.get("documento"))
    openSource(
      current.query.get("documento"),
      current.query.get("campo") ?? "",
      Number(current.query.get("pagina") ?? 1),
    );
}
function rerender(message, selector) {
  const position = window.scrollY;
  render({ focus: false });
  window.scrollTo({ top: position, behavior: "instant" });
  if (selector)
    document.querySelector(selector)?.focus({ preventScroll: true });
  if (message) toast(message);
}
function modal(title, intro, content, context = {}) {
  returnFocus = document.activeElement;
  dialogContext = context;
  dialog.innerHTML = `<div class="dialog-head"><div><h2 id="dialog-title" tabindex="-1">${title}</h2><p>${intro}</p></div><button class="icon-button" data-close aria-label="Cerrar ventana">${icon("close")}</button></div>${content}<div class="discard-warning" hidden><strong>Tienes cambios sin guardar.</strong><p>Puedes seguir escribiendo o descartar solo este texto.</p><div><button class="button secondary" data-keep>Seguir escribiendo</button><button class="button danger" data-discard>Descartar cambios</button></div></div>`;
  dialog.showModal();
  if (!context.form) dialog.querySelector("h2").focus({ preventScroll: true });
}
function closeDialog() {
  const source = dialogContext?.source;
  const doc = dialogContext?.doc;
  dialog.close();
  if (source) setQuery({ documento: "", campo: "", pagina: "" });
  dialogContext = null;
  const fallback = source
    ? app.querySelector(`a[href*="documento=${doc}"]`)
    : null;
  (returnFocus?.isConnected && returnFocus !== document.body
    ? returnFocus
    : (fallback ?? app.querySelector("h1"))
  )?.focus({ preventScroll: true });
}
const isDirty = () =>
  Boolean(
    dialog.open &&
      dialogContext?.form &&
      dialog.querySelector("textarea")?.value !== dialogContext.initial,
  );
function requestClose() {
  if (isDirty()) {
    dialog.querySelector(".discard-warning").hidden = false;
    dialog.querySelector("[data-keep]").focus();
  } else closeDialog();
}
function openSource(id, field, requestedPage) {
  const doc = availableDocument(state, id);
  if (!doc) {
    setQuery({ documento: "", campo: "", pagina: "" });
    toast(
      "Ese documento no está disponible. Consulta el asunto para añadir un soporte de ejemplo.",
    );
    return;
  }
  const page = Math.min(
    doc.pages,
    Math.max(1, Number.isFinite(requestedPage) ? requestedPage : 1),
  );
  modal(
    doc.title,
    "Documento sintético del demo. No es un PDF auténtico ni un soporte verificado.",
    `<div class="source-toolbar"><span>${doc.pages} ${doc.pages === 1 ? "página" : "páginas"} de ejemplo</span><div role="group" aria-label="Páginas del documento">${Array.from({ length: doc.pages }, (_, i) => `<button class="page-button" data-docpage="${i + 1}" aria-pressed="${page === i + 1}">Página ${i + 1}</button>`).join("")}</div></div><div class="source-canvas">${paper(doc, field, page, true)}</div><div class="source-modal-footer"><span>${doc.extracted ? "Datos extraídos: simulados" : "Datos extraídos: pendiente"} · Revisión humana: no iniciada</span><button class="button secondary" data-source-download="${doc.id}">${icon("download")}Descargar reproducción</button></div>`,
    { source: true, doc: id, field, page },
  );
  dialog.classList.add("source-dialog");
}
function openForm(kind, id) {
  const item = items.find((value) => value.id === id);
  if (!item) return;
  const record = getCase(state, id);
  const configs = {
    note: {
      title: "Añade contexto a este asunto",
      intro:
        "La nota se guarda en este navegador y se incluye en el paquete demo.",
      label: "Tu nota",
      initial: "",
      button: "Guardar nota",
    },
    request: {
      title: "Redacta una solicitud de información",
      intro:
        "Guarda un borrador para descargar. No se envía y no cambia el estado del asunto a preparado.",
      label: "Texto de la solicitud",
      initial: record.request?.text ?? item.request,
      button: "Guardar borrador de solicitud",
    },
    proposal: {
      title: "Propuesta para revisión profesional",
      intro:
        "Al guardar, el asunto cuenta como preparado. No confirma la cifra ni completa una revisión profesional.",
      label: "Qué necesita evaluar la persona experta",
      initial: record.proposal?.text ?? item.proposal,
      button: record.proposal
        ? "Guardar propuesta actualizada"
        : "Guardar propuesta y dejar preparado",
    },
  };
  const config = configs[kind];
  if (!config) return;
  modal(
    config.title,
    config.intro,
    `<form id="context-form"><p class="form-subject">${item.title}</p><label for="context-text">${config.label}</label><textarea id="context-text" name="context" rows="6" maxlength="1500" autocomplete="off" placeholder="Escribe el contexto que falta…" required>${esc(config.initial)}</textarea><div class="form-meta"><p id="form-error" class="form-error" role="alert"></p><span id="character-count">${config.initial.length} / 1500</span></div><div class="dialog-actions"><button type="button" class="button secondary" data-close>Cancelar</button><button type="submit" class="button primary">${config.button}</button></div></form>`,
    { form: kind, id, initial: config.initial },
  );
  dialog.classList.remove("source-dialog");
}
function confirmAction(title, description, label, action, context = {}) {
  modal(
    title,
    description,
    `<div class="dialog-actions"><button class="button secondary" data-close>Cancelar</button><button class="button ${action === "health" ? "primary" : "danger"}" data-confirm="${action}">${label}</button></div>`,
    context,
  );
  dialog.classList.remove("source-dialog");
}
function download(filename, content, type = "text/plain;charset=utf-8") {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
  toast(
    "Archivo de demostración preparado para descargar. No se envió información a terceros.",
  );
}
function downloadDocument(id) {
  const doc = availableDocument(state, id);
  if (!doc) return;
  const html = `<!doctype html><html lang="es-CO"><meta charset="utf-8"><title>${esc(doc.title)} · DEMO</title><style>body{font:16px/1.6 system-ui;max-width:800px;margin:40px auto;padding:24px;color:#173f3d}.paper-demo{padding:12px;background:#fff3d8}.document-field{padding:16px;border-bottom:1px solid #ccd7ce}.document-field span,.document-field strong{display:block}.paper-bottom{margin-top:32px}.icon{display:none}</style><body>${Array.from({ length: doc.pages }, (_, i) => paper(doc, "", i + 1, true)).join("")}</body></html>`;
  download(doc.filename, html, "text/html;charset=utf-8");
}
function action(name, target) {
  const id = target.dataset.id;
  if (["note", "request", "proposal"].includes(name)) return openForm(name, id);
  if (name === "reset")
    return confirmAction(
      "¿Reiniciar la demostración?",
      "Se eliminarán las notas, solicitudes, propuestas y el soporte de salud de ejemplo guardados por este demo en este navegador. No se modifican archivos ni declaraciones reales.",
      "Reiniciar demo",
      "reset",
    );
  if (name === "health")
    return confirmAction(
      "Añade un certificado de ejemplo",
      "Vincularemos un documento ficticio de Salud Bien por $2.400.000. Quedará como recibido, con lectura, cruce y revisión humana pendientes. No se suben archivos privados.",
      "Añadir ejemplo",
      "health",
    );
  if (name === "delete-note")
    return confirmAction(
      "¿Eliminar esta nota?",
      "Se eliminará esta nota del demo y se invalidará cualquier paquete preparado. Las otras notas se conservan.",
      "Eliminar nota",
      "delete-note",
      { id, index: Number(target.dataset.index) },
    );
  if (name === "clear-filters") {
    setQuery({ q: "", prioridad: "", estado: "" });
    document.querySelector("#search-issues").value = "";
    document.querySelector("#case-state").value = "";
    refreshResults();
    document.querySelector("#search-issues").focus();
    return;
  }
  if (name === "download-request") {
    const record = getCase(state, id);
    if (record.request)
      download(
        `Solicitud_${id}_DEMO.txt`,
        `RENTA CLARA · SOLICITUD DE EJEMPLO · NO ENVIADA\n${DEMO.person} (ficticia) · Año ${DEMO.year}\n\n${record.request.text}\n\nDatos ficticios. No constituye un documento enviado ni una confirmación tributaria.`,
      );
    return;
  }
  if (name === "prepare-package") {
    if (preparedCount(state) !== items.length)
      return toast("Prepara los 4 asuntos antes de generar el paquete.");
    save({ ...state, packagePrepared: true });
    return rerender(
      "Paquete demo preparado. La revisión humana sigue sin iniciar y no se ha enviado a nadie.",
      '[data-action="download-package"]',
    );
  }
  if (name === "download-package" || name === "download-summary")
    download(
      name === "download-package"
        ? "Renta_Clara_paquete_DEMO.json"
        : "Renta_Clara_resumen_preliminar_DEMO.json",
      JSON.stringify(reviewPackage(state), null, 2),
      "application/json;charset=utf-8",
    );
}
app.addEventListener("click", (event) => {
  const filter = event.target.closest("[data-filter]");
  if (filter) {
    setQuery({ prioridad: filter.dataset.filter });
    refreshResults();
    return;
  }
  const target = event.target.closest("[data-action]");
  if (target) action(target.dataset.action, target);
});
app.addEventListener("input", (event) => {
  if (event.target.id === "search-issues") {
    setQuery({ q: event.target.value });
    refreshResults();
  }
});
app.addEventListener(
  "toggle",
  (event) => {
    if (event.target.id === "illustrative-calculation")
      setQuery({ calculo: event.target.open ? "abierto" : "" });
    if (event.target.classList?.contains("explanation-details"))
      setQuery({ explicacion: event.target.open ? "abierta" : "" });
    if (
      event.target.id === "illustrative-calculation" ||
      event.target.classList?.contains("explanation-details")
    )
      app.querySelectorAll('a[href*="documento="]').forEach((link) => {
        link.setAttribute(
          "href",
          disclosureSourceHref(link.getAttribute("href"), route().query),
        );
      });
  },
  true,
);
// Focused controls must remain clear of the single mobile navigation bar.
app.addEventListener("focusin", (event) => {
  if (
    !matchMedia("(max-width:760px)").matches ||
    !event.target.closest("main") ||
    event.target.matches("h1,main")
  )
    return;
  const control = event.target.getBoundingClientRect();
  const navigation = document
    .querySelector(".mobile-nav")
    .getBoundingClientRect();
  if (control.bottom > navigation.top - 12 || control.top < 12)
    event.target.scrollIntoView({ block: "center", behavior: "instant" });
});
app.addEventListener("change", (event) => {
  if (event.target.id === "case-state") {
    setQuery({ estado: event.target.value });
    refreshResults();
  }
  if (event.target.id === "scenario") {
    save({ ...state, scenario: event.target.value, packagePrepared: false });
    rerender(
      "Escenario ilustrativo actualizado. No se escogió una cifra tributaria correcta.",
      "#scenario",
    );
  }
});
dialog.addEventListener("cancel", (event) => {
  event.preventDefault();
  requestClose();
});
dialog.addEventListener("click", (event) => {
  if (event.target.closest("[data-close]")) return requestClose();
  if (event.target.closest("[data-keep]")) {
    dialog.querySelector(".discard-warning").hidden = true;
    dialog.querySelector("textarea")?.focus();
    return;
  }
  if (event.target.closest("[data-discard]")) return closeDialog();
  const page = event.target.closest("[data-docpage]");
  if (page && dialogContext?.source) {
    const context = { ...dialogContext, page: Number(page.dataset.docpage) };
    setQuery({ pagina: context.page });
    dialog.close();
    openSource(context.doc, context.field, context.page);
    dialog.querySelector(`[data-docpage="${context.page}"]`).focus();
    return;
  }
  const sourceDownload = event.target.closest("[data-source-download]");
  if (sourceDownload)
    return downloadDocument(sourceDownload.dataset.sourceDownload);
  const confirmed = event.target.closest("[data-confirm]");
  if (!confirmed) return;
  const context = dialogContext;
  closeDialog();
  if (confirmed.dataset.confirm === "reset") {
    save(freshState());
    rerender(
      "Demostración reiniciada. Tus archivos reales no se modificaron.",
      '[data-action="reset"]',
    );
  }
  if (confirmed.dataset.confirm === "health") {
    save({ ...state, healthAttached: true, packagePrepared: false });
    rerender(
      "Certificado de ejemplo vinculado. Extracción, cruce y revisión humana siguen pendientes.",
      "h1",
    );
  }
  if (confirmed.dataset.confirm === "delete-note") {
    const next = normalizeState(state);
    next.cases[context.id].notes.splice(context.index, 1);
    next.packagePrepared = false;
    save(next);
    rerender(
      "Nota eliminada del demo.",
      '.preparation-workflow [data-action="note"]',
    );
  }
});
dialog.addEventListener("input", (event) => {
  if (event.target.matches("textarea")) {
    dialog.querySelector("#character-count").textContent =
      `${event.target.value.length} / 1500`;
    dialog.querySelector("#form-error").textContent = "";
  }
});
dialog.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!dialogContext?.form) return;
  const context = { ...dialogContext };
  try {
    save(
      updateCase(
        state,
        context.id,
        context.form === "note" ? "notes" : context.form,
        new FormData(event.target).get("context"),
      ),
    );
    closeDialog();
    rerender(
      context.form === "proposal"
        ? "Asunto preparado para revisión. La propuesta está guardada; no hay aprobación profesional."
        : context.form === "request"
          ? "Solicitud guardada en este navegador. No fue enviada."
          : "Nota guardada en este navegador.",
      `[data-action="${context.form}"][data-id="${context.id}"]`,
    );
  } catch (error) {
    dialog.querySelector("#form-error").textContent = error.message;
    dialog.querySelector("textarea").focus();
  }
});
document.querySelector(".skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  const main = document.querySelector("#main-content");
  main.focus();
  main.scrollIntoView({ block: "start" });
});
window.addEventListener("beforeunload", (event) => {
  if (isDirty()) {
    event.preventDefault();
    event.returnValue = "";
  }
});
window.addEventListener("hashchange", () => render());
window.addEventListener("storage", (event) => {
  if (event.key === storageKey) {
    try {
      state = normalizeState(JSON.parse(event.newValue));
    } catch {
      state = freshState();
    }
    render({ focus: false });
  }
});
render({ focus: false });
