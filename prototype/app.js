const items = [
  {
    id: "saldo-bancolombia",
    priority: "high",
    priorityLabel: "Prioridad alta",
    title: "Saldo de cuenta Bancolombia al 31 de diciembre",
    short: "El certificado bancario y la información exógena muestran valores distintos.",
    amount: "$1.270.000",
    amountLabel: "diferencia por aclarar",
    sourceA: "Certificado Bancolombia",
    sourceAAmount: "$42.850.000",
    sourceAMeta: "Saldo reportado en el certificado recibido",
    sourceB: "Información exógena DIAN",
    sourceBAmount: "$44.120.000",
    sourceBMeta: "Valor extraído del reporte descargado",
    explanation:
      "Los dos documentos parecen referirse al mismo producto financiero, pero sus saldos no coinciden. La diferencia puede deberse a la fecha de corte, a otra cuenta asociada o a la forma en que fue reportada la información.",
    next:
      "Confirma si tenías otra cuenta en Bancolombia o solicita al banco el detalle del saldo reportado a la DIAN antes de usar cualquiera de los dos valores.",
    sourceFile: "Certificado_Bancolombia_2025.pdf",
    sourceMeta: "Recibido el 18 ago 2026 · 2 páginas",
    status: { received: true, extracted: true, crossed: true, human: false },
  },
  {
    id: "retencion-laboral",
    priority: "high",
    priorityLabel: "Prioridad alta",
    title: "Retención en la fuente del certificado laboral",
    short: "La retención del certificado laboral supera el valor de la exógena.",
    amount: "$320.000",
    amountLabel: "diferencia por aclarar",
    sourceA: "Certificado laboral Nova SAS",
    sourceAAmount: "$7.920.000",
    sourceAMeta: "Retenciones informadas por el empleador",
    sourceB: "Información exógena DIAN",
    sourceBAmount: "$7.600.000",
    sourceBMeta: "Retenciones visibles en el reporte descargado",
    explanation:
      "El certificado laboral contiene una retención mayor que la información exógena. El prototipo no determina cuál cifra corresponde usar.",
    next:
      "Revisa si el empleador expidió una corrección o consulta con la persona encargada de nómina antes de continuar.",
    sourceFile: "Certificado_Ingresos_Nova_2025.pdf",
    sourceMeta: "Recibido el 17 ago 2026 · 1 página",
    status: { received: true, extracted: true, crossed: true, human: false },
  },
  {
    id: "medicina-prepagada",
    priority: "medium",
    priorityLabel: "Prioridad media",
    title: "Pagos de medicina prepagada sin soporte",
    short: "Se registró un valor manual, pero todavía no hay un certificado adjunto.",
    amount: "$2.400.000",
    amountLabel: "valor informado por ti",
    sourceA: "Dato ingresado manualmente",
    sourceAAmount: "$2.400.000",
    sourceAMeta: "Valor indicado durante el cuestionario",
    sourceB: "Documento de soporte",
    sourceBAmount: "No disponible",
    sourceBMeta: "No se encontró un certificado adjunto",
    explanation:
      "El valor se conserva como dato informado por la persona usuaria. Sin un documento, no es posible completar el cruce ni afirmar que pueda aplicarse en la declaración.",
    next: "Adjunta el certificado anual expedido por la entidad de medicina prepagada.",
    sourceFile: "Sin documento asociado",
    sourceMeta: "Pendiente de carga",
    status: { received: false, extracted: false, crossed: false, human: false },
  },
  {
    id: "intereses-vivienda",
    priority: "low",
    priorityLabel: "Prioridad baja",
    title: "Confirmar titularidad del crédito de vivienda",
    short: "El certificado fue leído, pero la titularidad conjunta requiere confirmación.",
    amount: "$5.180.000",
    amountLabel: "intereses informados",
    sourceA: "Certificado crédito de vivienda",
    sourceAAmount: "$5.180.000",
    sourceAMeta: "Intereses pagados durante 2025",
    sourceB: "Datos personales",
    sourceBAmount: "50 %",
    sourceBMeta: "Participación indicada en el cuestionario",
    explanation:
      "El certificado menciona dos titulares. Hace falta confirmar cómo debe interpretarse esa participación antes de incluir un valor en el resumen.",
    next: "Confirma tu porcentaje de participación y deja una nota para la revisión humana.",
    sourceFile: "Certificado_Credito_Vivienda_2025.pdf",
    sourceMeta: "Recibido el 19 ago 2026 · 1 página",
    status: { received: true, extracted: true, crossed: false, human: false },
  },
];

const documents = [
  { name: "Información exógena DIAN 2025", meta: "PDF · 2,4 MB", status: "crossed", label: "Cruce completado" },
  { name: "Certificado Bancolombia 2025", meta: "PDF · 184 KB", status: "crossed", label: "Cruce completado" },
  { name: "Certificado de ingresos Nova SAS", meta: "PDF · 220 KB", status: "extracted", label: "Datos extraídos" },
  { name: "Certificado crédito de vivienda", meta: "PDF · 196 KB", status: "received", label: "Documento recibido" },
];

const icons = {
  home: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3.5 10.5 12 3l8.5 7.5"/><path d="M5.5 9.5v10h13v-10M9.5 19.5v-6h5v6"/></svg>`,
  review: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M9 5h10M9 12h10M9 19h10"/><path d="m3.5 5 1.3 1.3L7 3.8M3.5 12l1.3 1.3L7 10.8M3.5 19l1.3 1.3L7 17.8"/></svg>`,
  summary: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg>`,
  info: `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M12 10v6M12 7h.01"/></svg>`,
  file: `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M6 2.8h8l4 4V21H6z"/><path d="M14 2.8V7h4M9 12h6M9 16h6"/></svg>`,
  spark: `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M12 2.8 13.8 8 19 9.8 13.8 12 12 17.2 10.2 12 5 9.8 10.2 8z"/><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/></svg>`,
  arrow: `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M5 12h14M14 7l5 5-5 5"/></svg>`,
  back: `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M19 12H5M10 7l-5 5 5 5"/></svg>`,
  upload: `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 15v5h16v-5"/></svg>`,
};

const illustrations = {
  review: `<svg class="hero-figure" viewBox="0 0 260 190" role="img" aria-label="Documento conectado con una revisión y monedas">
    <path class="figure-line" stroke-width="4" stroke-linecap="round" d="M16 104c28-42 46-40 70-9s41 25 62-9 38-43 94-20"/>
    <rect class="figure-paper" x="38" y="29" width="100" height="126" rx="14" stroke-width="3" transform="rotate(-7 38 29)"/>
    <path class="figure-ink" stroke-width="4" stroke-linecap="round" d="M63 60h48M60 79h62M58 99h42"/>
    <rect class="figure-soft" x="57" y="112" width="65" height="23" rx="6" stroke-width="3"/>
    <circle class="figure-accent" cx="165" cy="111" r="38" stroke-width="3"/>
    <circle class="figure-paper" cx="165" cy="111" r="23" stroke-width="3"/>
    <path class="figure-ink" stroke-width="4" stroke-linecap="round" d="m153 111 8 8 17-20"/>
    <circle class="figure-accent" cx="219" cy="55" r="24" stroke-width="3"/>
    <path class="figure-ink" stroke-width="3" stroke-linecap="round" d="M219 43v24M228 49c-2-4-16-5-16 2 0 8 16 4 16 11 0 6-12 6-17 2"/>
    <path class="figure-line" stroke-width="3" stroke-linecap="round" d="m204 142 7-11 7 11 11 7-11 7-7 11-7-11-11-7z"/>
  </svg>`,
  growth: `<svg class="summary-figure" viewBox="0 0 220 150" role="img" aria-label="Planta con monedas">
    <path class="line" stroke-width="4" stroke-linecap="round" d="M111 103V54"/>
    <circle class="coin" cx="57" cy="88" r="22" stroke-width="3"/>
    <circle class="coin" cx="166" cy="87" r="27" stroke-width="3"/>
    <path class="line" stroke-width="3" stroke-linecap="round" d="M57 76v24M65 82c-2-4-16-5-16 2 0 8 16 4 16 11M166 72v30M175 79c-3-5-19-6-19 2 0 9 19 5 19 13"/>
    <path class="pot" d="M76 99h72l-11 40H87z"/>
    <path class="leaf" d="M111 77c-25-2-37-15-39-35 24-2 38 10 39 35ZM111 67c22-2 34-14 37-32-22-3-34 9-37 32Z" stroke-width="3"/>
    <path class="line" stroke-width="3" stroke-linecap="round" d="M88 112h48"/>
  </svg>`,
};

const app = document.querySelector("#app");
let activeFilter = "all";

function routeInfo() {
  const raw = location.hash.replace(/^#\/?/, "") || "inicio";
  const [page, id] = raw.split("/");
  return { page, id };
}

function go(path) {
  location.hash = `#/${path}`;
}

function navItem(path, label, icon, current, count = "") {
  const active = current === path || (path === "revisar" && current === "detalle");
  return `<a class="nav-link ${active ? "active" : ""}" href="#/${path}" ${active ? 'aria-current="page"' : ""}>
    ${icon}<span>${label}</span>${count ? `<span class="nav-count">${count}</span>` : ""}
  </a>`;
}

function mobileItem(path, label, icon, current) {
  const active = current === path || (path === "revisar" && current === "detalle");
  return `<a class="mobile-link ${active ? "active" : ""}" href="#/${path}" ${active ? 'aria-current="page"' : ""}>${icon}<span>${label}</span></a>`;
}

function shell(content, current) {
  return `<div class="app-shell">
    <aside class="sidebar">
      <a class="brand" href="#/inicio" aria-label="Renta Clara, ir al inicio">
        <span class="brand-mark">RC</span>
        <span><span class="brand-name">Renta Clara</span><span class="brand-subtitle">Revisión guiada</span></span>
      </a>
      <div class="side-label">Declaración 2025</div>
      <nav class="side-nav" aria-label="Navegación principal">
        ${navItem("inicio", "Resumen", icons.home, current)}
        ${navItem("revisar", "Por revisar", icons.review, current, "4")}
        ${navItem("resumen", "Resultado", icons.summary, current)}
      </nav>
      <div class="sidebar-foot"><strong>Estado actual</strong>Preparación en curso. Esta declaración no ha sido presentada ante la DIAN.</div>
    </aside>
    <main class="main">
      <header class="topbar">
        <span class="topbar-context">Año gravable 2025 · Borrador demostrativo</span>
        <div class="profile"><div class="profile-copy"><span class="profile-name">Laura Gómez</span><span class="profile-meta">C.C. terminada en 4821</span></div><span class="avatar">LG</span></div>
      </header>
      ${content}
    </main>
    <nav class="mobile-nav" aria-label="Navegación móvil">
      ${mobileItem("inicio", "Resumen", icons.home, current)}
      ${mobileItem("revisar", "Revisar", icons.review, current)}
      ${mobileItem("resumen", "Resultado", icons.summary, current)}
    </nav>
  </div>`;
}

function statusChip(type, label) {
  return `<span class="status-chip ${type}"><span class="dot"></span>${label}</span>`;
}

function overview() {
  return `<section class="content page-enter">
    <div class="heading-row">
      <div><p class="eyebrow">Tu revisión</p><h1 class="page-heading">Entiende antes de continuar.</h1><p class="page-intro">Reunimos tus soportes, mostramos de dónde sale cada cifra y separamos lo revisado de lo que todavía necesita tu atención.</p></div>
      <span class="state-chip"><span class="dot"></span>No presentada</span>
    </div>
    <div class="notice">${icons.info}<span>Este es un ejemplo con datos ficticios. Los valores son preliminares y no constituyen asesoría tributaria ni confirman la exactitud legal de una declaración.</span></div>
    <article class="progress-card">
      <div><p class="progress-kicker">Progreso de preparación</p><h2 class="progress-title">Estamos contrastando tus datos</h2><p class="progress-copy">Ya recibimos cuatro documentos. Dos cruces muestran diferencias y un valor todavía no tiene soporte.</p><div class="progress-track" aria-label="64 por ciento completado"><div class="progress-fill"></div></div><div class="progress-meta"><span>Documentos y cruces</span><span>64 %</span></div></div>
      <div class="progress-score"><div class="score-copy"><span class="score">4/7</span><span class="score-label">controles completados</span></div>${illustrations.review}</div>
    </article>
    <div class="section-head"><div><h2>Estado de la información</h2><p>Cada etapa se registra por separado.</p></div></div>
    <div class="metric-grid">
      <article class="metric-card"><div class="metric-top"><span class="metric-icon">${icons.file}</span>${statusChip("received", "Recibidos")}</div><div class="metric-value">4</div><div class="metric-label">documentos disponibles</div><div class="metric-note">Los archivos están disponibles; recibirlos no significa haber validado su contenido.</div></article>
      <article class="metric-card"><div class="metric-top"><span class="metric-icon">${icons.spark}</span>${statusChip("extracted", "Extraídos")}</div><div class="metric-value">28</div><div class="metric-label">datos leídos</div><div class="metric-note">La extracción automática puede contener errores y debe contrastarse.</div></article>
      <article class="metric-card"><div class="metric-top"><span class="metric-icon">${icons.review}</span>${statusChip("human", "Pendiente")}</div><div class="metric-value">0</div><div class="metric-label">revisiones humanas</div><div class="metric-note">Una persona experta todavía no ha revisado este borrador.</div></article>
    </div>
    <div class="section-head"><div><h2>Soportes y pendientes</h2><p>Documentos disponibles y asuntos que pueden cambiar el resultado.</p></div><button class="link-button" data-go="revisar">Ver todo lo pendiente →</button></div>
    <div class="split-grid">
      <section class="panel"><div class="panel-head"><h3>Documentos disponibles</h3><span>4 archivos</span></div><ul class="document-list">${documents.map(doc => `<li class="document-row"><span class="file-icon">${icons.file}</span><div><div class="document-name">${doc.name}</div><div class="document-meta">${doc.meta}</div></div>${statusChip(doc.status, doc.label)}</li>`).join("")}</ul></section>
      <section><div class="panel"><div class="panel-head"><h3>Necesitan atención</h3><span>4 asuntos</span></div><ul class="mini-review-list">${items.slice(0, 3).map(item => `<li><button class="mini-review" data-item="${item.id}"><span class="priority-bar ${item.priority}"></span><span><span class="mini-review-title">${item.title}</span><span class="mini-review-subtitle">${item.amountLabel}</span></span><span class="chevron">›</span></button></li>`).join("")}</ul></div><div class="assistant-card"><span class="assistant-icon">${icons.spark}</span><div><span class="assistant-label">Ayuda contextual</span><p>La asistencia automática organiza y explica la información. No decide qué cifra es correcta ni reemplaza la revisión humana.</p></div></div></section>
    </div>
  </section>`;
}

function reviewCard(item) {
  return `<li><article class="review-card" data-item="${item.id}" tabindex="0" role="link" aria-label="Revisar ${item.title}"><div><div class="review-card-top"><span class="priority-chip ${item.priority}">${item.priorityLabel}</span><span class="source-chip">${item.sourceA}</span></div><h3>${item.title}</h3><p>${item.short}</p></div><div class="review-amount"><div class="amount">${item.amount}</div><div class="amount-label">${item.amountLabel}</div></div></article></li>`;
}

function reviewList() {
  const visible = activeFilter === "all" ? items : items.filter(item => item.priority === activeFilter);
  return `<section class="content page-enter"><p class="eyebrow">Control antes de continuar</p><h1 class="page-heading">Por revisar</h1><p class="page-intro">Priorizamos diferencias, soportes faltantes y datos que requieren contexto. Abrir un asunto no lo marca como resuelto.</p>
    <div class="notice">${icons.info}<span>“Prioridad alta” significa que el asunto podría cambiar el resumen. No significa que exista un error tributario confirmado.</span></div>
    <div class="toolbar"><div class="filter-group" role="group" aria-label="Filtrar asuntos"><button class="filter-button ${activeFilter === "all" ? "active" : ""}" data-filter="all">Todos</button><button class="filter-button ${activeFilter === "high" ? "active" : ""}" data-filter="high">Alta</button><button class="filter-button ${activeFilter === "medium" ? "active" : ""}" data-filter="medium">Media</button><button class="filter-button ${activeFilter === "low" ? "active" : ""}" data-filter="low">Baja</button></div><span class="toolbar-count">${visible.length} de ${items.length} asuntos</span></div>
    <ul class="review-list">${visible.length ? visible.map(reviewCard).join("") : `<li class="empty-filter">No hay asuntos con esta prioridad.</li>`}</ul>
  </section>`;
}

function statusLine(ok, label, okText, pendingText) {
  return `<div class="status-line"><span>${label}</span><span>${ok ? okText : pendingText}</span></div>`;
}

function detail(item) {
  return `<section class="content page-enter"><button class="back-link" data-go="revisar">${icons.back}Volver a “Por revisar”</button><div class="heading-row"><div><div class="review-card-top"><span class="priority-chip ${item.priority}">${item.priorityLabel}</span><span class="source-chip">${item.sourceA}</span></div><h1 class="page-heading" style="margin-top:14px">${item.title}</h1><p class="page-intro">Compara las fuentes antes de decidir el siguiente paso.</p></div><span class="state-chip"><span class="dot"></span>Sin resolver</span></div>
    <div class="detail-grid">
      <article class="panel issue-panel"><h2 style="margin:0;font-size:1.05rem">Lo que encontramos</h2><div class="comparison"><div class="comparison-card"><div class="comparison-source">${item.sourceA}</div><div class="comparison-amount">${item.sourceAAmount}</div><div class="comparison-note">${item.sourceAMeta}</div></div><span class="comparison-vs">VS</span><div class="comparison-card"><div class="comparison-source">${item.sourceB}</div><div class="comparison-amount">${item.sourceBAmount}</div><div class="comparison-note">${item.sourceBMeta}</div></div></div><div class="difference-box"><span>${item.amountLabel}</span><span>${item.amount}</span></div><div class="explanation"><h3>Por qué necesita revisión</h3><p>${item.explanation}</p></div><div class="next-step"><h3>Siguiente acción sugerida</h3><p>${item.next}</p><div class="action-row"><button class="button primary" data-demo-action="Solicitud registrada">${icons.arrow}Registrar solicitud</button><button class="button secondary" data-demo-action="Nota guardada para revisión humana">Dejar nota</button></div></div><div class="assistant-card"><span class="assistant-icon">${icons.spark}</span><div><span class="assistant-label">Explicación automática</span><p>Esta explicación resume las fuentes del demo. No selecciona una cifra, no valida el soporte y no confirma un tratamiento tributario.</p></div></div></article>
      <aside class="panel source-panel"><div class="source-preview"><div class="paper-preview"><div class="paper-logo"></div><div class="paper-title">Certificado tributario 2025</div><div class="paper-line"></div><div class="paper-line short"></div><div class="paper-highlight"><div class="paper-highlight-label">Valor detectado</div><div class="paper-highlight-value">${item.sourceAAmount}</div></div><div class="paper-line"></div><div class="paper-line short"></div></div></div><div class="source-meta"><h3>${item.sourceFile}</h3><p>${item.sourceMeta}</p><div class="status-stack">${statusLine(item.status.received, "Documento recibido", "Sí", "No")}${statusLine(item.status.extracted, "Datos extraídos", "Sí, automáticamente", "Pendiente")}${statusLine(item.status.crossed, "Cruce completado", "Sí", "Pendiente")}${statusLine(item.status.human, "Revisión humana", "Completada", "No iniciada")}</div><button class="button ghost" style="width:100%;margin-top:16px" data-demo-action="Vista del documento abierta en modo demostrativo">${icons.file}Inspeccionar fuente</button></div></aside>
    </div>
  </section>`;
}

function summary() {
  return `<section class="content page-enter"><div class="heading-row"><div><p class="eyebrow">Resultado provisional</p><h1 class="page-heading">Resumen de tu borrador</h1><p class="page-intro">Separamos la estimación, los asuntos sin resolver y el estado de la revisión humana para que nada parezca más definitivo de lo que es.</p></div><span class="state-chip"><span class="dot"></span>No presentada</span></div>
    <div class="summary-hero"><div><h2>Estimación preliminar</h2><div class="estimate">$1.840.000</div><p class="estimate-copy">Posible saldo a pagar calculado con los datos disponibles del demo. Puede cambiar cuando se resuelvan los cuatro asuntos pendientes. No es una liquidación definitiva.</p></div><div class="summary-side">${illustrations.growth}<button class="button secondary" data-demo-action="Detalle del cálculo abierto en modo demostrativo">Ver cómo se estimó</button></div></div>
    <div class="summary-grid"><article class="summary-card"><span class="status-chip extracted"><span class="dot"></span>Estimación</span><h3>Datos incluidos</h3><p>El borrador usa información extraída y valores informados por la usuaria.</p><ul class="summary-list"><li><span class="dot"></span>Ingresos laborales: $86.400.000</li><li><span class="dot"></span>Patrimonio informado: $168.570.000</li><li><span class="dot"></span>Retenciones preliminares: $7.600.000</li></ul></article>
      <article class="summary-card"><span class="status-chip blocked"><span class="dot"></span>4 pendientes</span><h3>Asuntos sin resolver</h3><p>Dos diferencias, un soporte faltante y una confirmación de titularidad.</p><ul class="summary-list"><li><span class="dot"></span>Saldo Bancolombia</li><li><span class="dot"></span>Retención laboral</li><li><span class="dot"></span>Medicina prepagada</li><li><span class="dot"></span>Crédito de vivienda</li></ul></article>
      <article class="summary-card"><span class="status-chip human"><span class="dot"></span>No iniciada</span><h3>Revisión humana</h3><p>Ninguna persona experta ha revisado las fuentes ni el tratamiento del borrador.</p><ul class="summary-list"><li><span class="dot"></span>Asignación: pendiente</li><li><span class="dot"></span>Comentarios profesionales: ninguno</li><li><span class="dot"></span>Resultado revisado: no</li></ul></article></div>
    <div class="summary-footer"><div><h3>La declaración no se ha presentado</h3><p>El prototipo no firma, presenta ni envía información a la DIAN.</p></div><button class="button primary" data-go="revisar">Resolver pendientes</button></div>
  </section>`;
}

function render() {
  const { page, id } = routeInfo();
  const validPage = ["inicio", "revisar", "detalle", "resumen"].includes(page) ? page : "inicio";
  let content;
  if (validPage === "inicio") content = overview();
  if (validPage === "revisar") content = reviewList();
  if (validPage === "detalle") content = detail(items.find(item => item.id === id) || items[0]);
  if (validPage === "resumen") content = summary();
  app.innerHTML = shell(content, validPage);
  window.scrollTo({ top: 0, behavior: "instant" });
}

function toast(message) {
  document.querySelector(".toast")?.remove();
  const node = document.createElement("div");
  node.className = "toast";
  node.setAttribute("role", "status");
  node.textContent = `${message}. Esta acción es solo demostrativa y no cambia una declaración real.`;
  document.body.append(node);
  setTimeout(() => node.remove(), 3600);
}

app.addEventListener("click", (event) => {
  const goTarget = event.target.closest("[data-go]");
  if (goTarget) return go(goTarget.dataset.go);
  const itemTarget = event.target.closest("[data-item]");
  if (itemTarget) return go(`detalle/${itemTarget.dataset.item}`);
  const filterTarget = event.target.closest("[data-filter]");
  if (filterTarget) { activeFilter = filterTarget.dataset.filter; return render(); }
  const demoTarget = event.target.closest("[data-demo-action]");
  if (demoTarget) return toast(demoTarget.dataset.demoAction);
});

app.addEventListener("keydown", (event) => {
  if ((event.key === "Enter" || event.key === " ") && event.target.matches("[data-item][role='link']")) {
    event.preventDefault();
    go(`detalle/${event.target.dataset.item}`);
  }
});

window.addEventListener("hashchange", render);
render();
