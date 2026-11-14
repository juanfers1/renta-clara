// Fictitious fixtures. These are not authentic certificates or DIAN data.
export const DEMO = Object.freeze({
  person: "Laura Gómez",
  year: 2025,
  referenceDate: "2026-09-28",
  income: 86400000,
  exampleTax: 9440000,
});

export const documents = [
  {
    id: "exo",
    title: "Información exógena",
    issuer: "DIAN · reproducción de ejemplo",
    filename: "Exogena_2025_ejemplo.html",
    date: "2026-08-18",
    pages: 2,
    fieldCount: 2,
    extracted: true,
    crossed: true,
    fields: [
      {
        key: "bank",
        label: "Saldo reportado · Bancolombia",
        value: 44120000,
        page: 1,
      },
      {
        key: "withholding",
        label: "Retención reportada · Nova SAS",
        value: 7600000,
        page: 2,
      },
    ],
  },
  {
    id: "bank",
    title: "Certificado Bancolombia",
    issuer: "Bancolombia · reproducción de ejemplo",
    filename: "Bancolombia_2025_ejemplo.html",
    date: "2026-08-18",
    pages: 1,
    fieldCount: 2,
    extracted: true,
    crossed: true,
    fields: [
      {
        key: "balance",
        label: "Saldo al 31 de diciembre de 2025",
        value: 42850000,
        page: 1,
      },
      {
        key: "account",
        label: "Cuenta de ahorros",
        value: "Terminada en 3812",
        page: 1,
      },
    ],
  },
  {
    id: "payroll",
    title: "Certificado de ingresos",
    issuer: "Nova SAS · reproducción de ejemplo",
    filename: "Ingresos_Nova_2025_ejemplo.html",
    date: "2026-08-17",
    pages: 1,
    fieldCount: 2,
    extracted: true,
    crossed: true,
    fields: [
      {
        key: "income",
        label: "Ingresos laborales",
        value: DEMO.income,
        page: 1,
      },
      {
        key: "withholding",
        label: "Retención en la fuente",
        value: 7920000,
        page: 1,
      },
    ],
  },
  {
    id: "home",
    title: "Crédito de vivienda",
    issuer: "Entidad de crédito · reproducción de ejemplo",
    filename: "Vivienda_2025_ejemplo.html",
    date: "2026-08-19",
    pages: 1,
    fieldCount: 2,
    extracted: true,
    crossed: false,
    fields: [
      {
        key: "interest",
        label: "Intereses pagados durante 2025",
        value: 5180000,
        page: 1,
      },
      {
        key: "holders",
        label: "Titulares",
        value: "Laura Gómez y Daniel Ruiz (ficticios)",
        page: 1,
      },
    ],
  },
];

export const healthDocument = {
  id: "health",
  title: "Certificado de medicina prepagada",
  issuer: "Salud Bien · reproducción de ejemplo",
  filename: "Salud_2025_ejemplo.html",
  date: DEMO.referenceDate,
  pages: 1,
  fieldCount: 0,
  extracted: false,
  crossed: false,
  fields: [
    {
      key: "payments",
      label: "Pagos del certificado de ejemplo",
      value: 2400000,
      page: 1,
    },
  ],
};

export const items = [
  {
    id: "saldo-bancolombia",
    title: "Saldo de tu cuenta Bancolombia",
    category: "Patrimonio",
    priority: "alta",
    amount: 1270000,
    amountLabel: "de diferencia",
    tag: "Valores distintos",
    kind: "difference",
    short:
      "El certificado y la exógena no muestran el mismo saldo al cierre del año.",
    sources: [
      {
        doc: "bank",
        field: "balance",
        label: "Certificado bancario",
        value: 42850000,
        page: 1,
      },
      {
        doc: "exo",
        field: "bank",
        label: "Información exógena",
        value: 44120000,
        page: 1,
      },
    ],
    explanation:
      "Hay una diferencia de $1.270.000 entre las dos fuentes. Puede deberse a otra cuenta, una fecha de corte distinta o un reporte que necesita aclaración. Comparar los valores no permite decidir cuál es correcto.",
    next: "Pide al banco el detalle del saldo reportado y confirma si tenías otra cuenta.",
    request:
      "Solicito el detalle del saldo al 31 de diciembre de 2025 de la cuenta terminada en 3812 y del valor reportado en la información exógena. El certificado de ejemplo muestra $42.850.000 y la exógena $44.120.000, con una diferencia de $1.270.000.",
    proposal:
      "Presentar ambas fuentes y pedir al profesional que determine el saldo aplicable.",
    crossed: true,
  },
  {
    id: "retencion-laboral",
    title: "Retención en la fuente de Nova SAS",
    category: "Retenciones",
    priority: "alta",
    amount: 320000,
    amountLabel: "de diferencia",
    tag: "Valores distintos",
    kind: "difference",
    short:
      "El certificado laboral tiene una retención mayor que la información exógena.",
    sources: [
      {
        doc: "payroll",
        field: "withholding",
        label: "Certificado laboral",
        value: 7920000,
        page: 1,
      },
      {
        doc: "exo",
        field: "withholding",
        label: "Información exógena",
        value: 7600000,
        page: 2,
      },
    ],
    explanation:
      "El empleador informa $7.920.000 y la exógena muestra $7.600.000. La diferencia es de $320.000. Puede haber una corrección o información pendiente; no seleccionamos automáticamente una cifra.",
    next: "Consulta con nómina si existe un certificado corregido o una actualización del reporte.",
    request:
      "Solicito confirmar la retención en la fuente de 2025 y si existe un certificado corregido. El certificado de ejemplo informa $7.920.000 frente a $7.600.000 en la exógena; la diferencia es $320.000.",
    proposal:
      "Mantener las dos retenciones identificadas para que el profesional determine cuál corresponde.",
    crossed: true,
  },
  {
    id: "medicina-prepagada",
    title: "Pagos de medicina prepagada",
    category: "Posibles deducciones",
    priority: "media",
    amount: 2400000,
    amountLabel: "informados por ti",
    tag: "Falta un soporte",
    kind: "missing",
    short:
      "Registraste un valor, pero todavía no hay un certificado que lo respalde.",
    sources: [
      { label: "Dato del cuestionario", value: 2400000 },
      {
        doc: "health",
        field: "payments",
        label: "Certificado de salud",
        value: 2400000,
        page: 1,
      },
    ],
    explanation:
      "El cuestionario conserva $2.400.000 como valor informado. Sin soporte no se puede completar el cruce ni afirmar que el pago sea una deducción aplicable.",
    next: "Consigue el certificado anual de la entidad de medicina prepagada.",
    request:
      "Solicito un certificado de los pagos de medicina prepagada de 2025, con titular, fechas y monto total. El valor informado en este demo es $2.400.000.",
    proposal:
      "Solicitar evaluación del soporte y de su posible tratamiento, sin dar por válida una deducción.",
    crossed: false,
  },
  {
    id: "intereses-vivienda",
    title: "Tu participación en el crédito de vivienda",
    category: "Posibles deducciones",
    priority: "baja",
    amount: 5180000,
    amountLabel: "de intereses informados",
    tag: "Falta confirmar",
    kind: "context",
    short:
      "El documento menciona dos titulares. Tu participación necesita contexto.",
    sources: [
      {
        doc: "home",
        field: "interest",
        label: "Certificado de vivienda",
        value: 5180000,
        page: 1,
      },
      { label: "Dato del cuestionario", value: "50 % de participación" },
    ],
    explanation:
      "El documento informa $5.180.000 de intereses y menciona dos titulares. El 50 % es una respuesta del cuestionario, no un porcentaje confirmado por el certificado. No aplicamos automáticamente $2.590.000 como deducción.",
    next: "Describe tu participación y cómo se pagaron las cuotas para la revisión profesional.",
    request:
      "Solicito confirmar la participación y distribución de pagos del crédito de vivienda en 2025. El certificado de ejemplo informa $5.180.000 de intereses y dos titulares; el cuestionario indica 50 % sin verificación.",
    proposal:
      "Presentar el certificado y el porcentaje informado para evaluar el tratamiento entre titulares.",
    crossed: false,
  },
];

export const money = (value) =>
  new Intl.NumberFormat("es-CO", {
    style: "currency",
    currency: "COP",
    maximumFractionDigits: 0,
  }).format(value);
export const dateLabel = (value) =>
  new Intl.DateTimeFormat("es-CO", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "America/Bogota",
  }).format(new Date(`${value}T12:00:00-05:00`));
export const freshState = () => ({
  version: 2,
  cases: {},
  healthAttached: false,
  scenario: "exo",
  packagePrepared: false,
});
export const getCase = (state, id) =>
  state.cases[id] ?? { notes: [], request: null, proposal: null };
export const isPrepared = (state, id) => Boolean(getCase(state, id).proposal);
export const preparedCount = (state) =>
  items.filter((item) => isPrepared(state, item.id)).length;
export const pendingCount = (state) => items.length - preparedCount(state);
export const availableDocuments = (state) =>
  state.healthAttached ? [...documents, healthDocument] : documents;
export const availableDocument = (state, id) =>
  availableDocuments(state).find((doc) => doc.id === id);
export const progress = (state) => {
  const checks = [
    { label: "Documentos iniciales recibidos", complete: true },
    { label: "Datos iniciales extraídos en el demo", complete: true },
    { label: "Saldo bancario comparado", complete: true },
    { label: "Retenciones comparadas", complete: true },
    { label: "Soporte de salud disponible", complete: state.healthAttached },
    {
      label: "4 asuntos preparados para revisión",
      complete: preparedCount(state) === items.length,
    },
    { label: "Paquete de revisión preparado", complete: state.packagePrepared },
  ];
  const complete = checks.filter((check) => check.complete).length;
  return {
    checks,
    complete,
    total: checks.length,
    percent: Math.round((complete / checks.length) * 100),
  };
};
export const scenarioResult = (state) => {
  const withholding = state.scenario === "payroll" ? 7920000 : 7600000;
  return {
    exampleTax: DEMO.exampleTax,
    withholding,
    balance: DEMO.exampleTax - withholding,
    source: state.scenario === "payroll" ? "payroll" : "exo",
  };
};

export function normalizeState(input) {
  const state = freshState();
  if (!input || input.version !== 2) return state;
  state.healthAttached = input.healthAttached === true;
  state.scenario = input.scenario === "payroll" ? "payroll" : "exo";
  state.packagePrepared = input.packagePrepared === true;
  for (const item of items) {
    const record = input.cases?.[item.id];
    if (!record || typeof record !== "object") continue;
    const entry = (value) =>
      value && typeof value.text === "string" && value.text.trim()
        ? {
            text: value.text.slice(0, 1500),
            date:
              typeof value.date === "string" &&
              /^\d{4}-\d{2}-\d{2}$/.test(value.date) &&
              Number.isFinite(Date.parse(value.date))
                ? value.date
                : DEMO.referenceDate,
          }
        : null;
    state.cases[item.id] = {
      notes: Array.isArray(record.notes)
        ? record.notes.map(entry).filter(Boolean).slice(-25)
        : [],
      request: entry(record.request),
      proposal: entry(record.proposal),
    };
  }
  if (state.packagePrepared && preparedCount(state) !== items.length)
    state.packagePrepared = false;
  return state;
}

export function updateCase(state, id, key, text) {
  if (!items.some((item) => item.id === id))
    throw new Error("Asunto desconocido");
  if (!["notes", "request", "proposal"].includes(key))
    throw new Error("Acción desconocida");
  const clean = String(text ?? "").trim();
  if (!clean || clean.length > 1500)
    throw new Error("Escribe entre 1 y 1500 caracteres.");
  const next = normalizeState(state);
  const record = getCase(next, id);
  const entry = { text: clean, date: DEMO.referenceDate };
  if (key === "notes") record.notes = [...record.notes, entry].slice(-25);
  else record[key] = entry;
  next.cases[id] = record;
  next.packagePrepared = false;
  return next;
}

export function reviewPackage(state) {
  return {
    title: "Renta Clara · paquete de revisión DEMOSTRATIVO",
    demo: true,
    person: DEMO.person,
    year: DEMO.year,
    generatedAt: DEMO.referenceDate,
    filed: false,
    humanReview: "No iniciada",
    legallyValidated: false,
    disclaimer:
      "Datos ficticios. No es una declaración, asesoría tributaria, documento auténtico ni prueba de envío. La simulación resta una retención a un parámetro ilustrativo; no calcula impuestos colombianos.",
    scenario: scenarioResult(state),
    preparation: progress(state),
    documents: availableDocuments(state).map((doc) => ({
      id: doc.id,
      name: doc.title,
      synthetic: true,
      extractedInDemo: doc.extracted,
      humanReviewed: false,
    })),
    unresolvedItems: items.map((item) => ({
      id: item.id,
      title: item.title,
      priority: item.priority,
      stillNeedsProfessionalReview: true,
      prepared: isPrepared(state, item.id),
      sources: item.sources,
      ...getCase(state, item.id),
    })),
  };
}
