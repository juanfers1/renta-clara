// Original Renta Clara vectors: decorative artwork, never workflow evidence.
const ink = "var(--art-ink, #173f3d)";
const paper = "var(--art-paper, #f7f8ef)";
const mint = "var(--art-mint, #d2ebd7)";
const lime = "var(--art-lime, #9de66f)";
const wash = `<path class="art-wash" d="M5 12C10 3 30 1 39 7c10 7 9 29-1 35-9 6-30 4-34-6C1 29 1 20 5 12Z" fill="var(--art-wash, #edf3e4)" stroke="none"/>`;
const sheet = `<path d="M12 8h17l8 8v24H12Z" fill="${paper}"/><path d="M29 8v9h8" fill="${mint}"/>`;
const coin = `<circle cx="35" cy="33" r="9" fill="${lime}"/><path d="M35 27v12m3-9c-4-4-8 1-4 3 6 1 5 6-1 5" fill="none"/>`;
const drawings = Object.freeze({
  home: `<path d="m7 23 17-15 17 15" fill="${mint}"/><path d="M12 21v20h25V21L24 11Z" fill="${paper}"/><path d="M21 41V29h9v12" fill="${lime}"/><path d="M16 23h4"/><path d="m33 8 3-3"/><path d="M8 42h32"/>`,
  review: `<g transform="rotate(-6 24 24)"><rect x="11" y="9" width="26" height="33" rx="5" fill="${paper}"/><rect x="18" y="5" width="12" height="8" rx="3" fill="${mint}"/><path d="M17 21h12M17 29h9M17 36h7"/></g><circle cx="33" cy="31" r="8" fill="${lime}" fill-opacity=".8"/><path d="m39 37 5 6" stroke-width="4"/>`,
  file: `<g transform="rotate(-5 24 24)">${sheet}<path d="M18 22h13M18 28h9"/><rect x="17" y="32" width="14" height="4" rx="2" fill="${lime}" stroke="none"/></g><path d="M6 20v10M3 25h6" stroke="${lime}"/>`,
  result: `<g transform="rotate(5 24 24)">${sheet}<rect x="17" y="27" width="4" height="9" rx="1" fill="${mint}"/><rect x="23" y="22" width="4" height="14" rx="1" fill="${lime}"/><path d="M31 23v13M17 18h7"/></g><circle cx="8" cy="35" r="3" fill="${lime}" stroke="none"/>`,
  reviewer: `<rect x="9" y="7" width="26" height="33" rx="4" fill="${paper}"/><path d="M15 15h14M15 23h8M15 31h5"/><circle cx="33" cy="29" r="8" fill="${mint}"/><path d="m39 35 5 6" stroke-width="3.5"/><path d="M29 29h8" stroke="var(--art-lime, #70b851)" stroke-width="3"/>`,
  scan: `<g transform="rotate(5 24 24)">${sheet}<path d="M18 21h13M18 27h10M18 33h7"/></g><path d="M5 13V7h6m27 0h6v6M5 35v6h6m27 0h6v-6" fill="none"/><path d="M5 25h38" stroke="var(--art-lime, #70b851)" stroke-width="3"/>`,
  compare: `<g transform="rotate(-8 17 25)"><rect x="5" y="10" width="19" height="29" rx="3" fill="${mint}"/><path d="M10 18h9m-9 6h6"/></g><g transform="rotate(8 32 24)"><rect x="23" y="8" width="19" height="29" rx="3" fill="${paper}"/><path d="M28 16h9m-9 6h7"/></g><path d="M17 29h17l-3-3m-1 9H13l3 3" fill="none" stroke-width="2.4"/><circle cx="36" cy="36" r="4" fill="${lime}" stroke="none"/>`,
  bank: `<path d="m6 18 14-9 14 9Z" fill="${mint}"/><path d="M8 20h24v19H8Z" fill="${paper}"/><path d="M12 23v11m8-11v11m8-11v11M6 39h28"/>${coin}`,
  payroll: `<g transform="rotate(-7 23 25)"><rect x="9" y="8" width="29" height="33" rx="4" fill="${paper}"/><path d="M17 7v8q0 5 5 5t5-5V6" fill="none"/><path d="M15 25h15M15 31h8"/><path d="M15 36h7" stroke="var(--art-lime, #70b851)" stroke-width="3"/></g>${coin}`,
  exo: `<g transform="rotate(-9 17 24)"><rect x="6" y="9" width="27" height="31" rx="4" fill="${mint}"/></g><g transform="rotate(5 28 25)"><rect x="15" y="8" width="27" height="33" rx="4" fill="${paper}"/><path d="M21 16h14M21 23h6m4 0h4M21 29h6m4 0h4"/><rect x="20" y="33" width="16" height="4" rx="2" fill="${lime}" stroke="none"/></g>`,
  health: `<g transform="rotate(-5 24 25)">${sheet}<path d="M18 28h13M18 34h9"/><path d="M22 18h7m-3.5-3.5v7" stroke-width="3"/></g><path d="M5 36q5-5 9 2t9-1" fill="none" stroke="var(--art-lime, #70b851)" stroke-width="3"/>`,
  housing: `<path d="m8 22 16-13 16 13" fill="${mint}"/><path d="M13 20v21h22V20L24 12Z" fill="${paper}"/><path d="M20 41V28h8v13" fill="${lime}"/><path d="M10 41h29"/><path d="M31 11V6h5v9" fill="${mint}"/><path d="M5 12v5m-2-2h4" stroke="var(--art-lime, #70b851)"/>`,
  note: `<g transform="rotate(-5 24 24)"><rect x="8" y="10" width="29" height="30" rx="4" fill="${paper}"/><path d="M14 18h14M14 24h10M14 31h7"/><path d="m28 29 11-17 5 3-11 17-7 3Z" fill="${lime}"/></g>`,
  folder: `<g transform="rotate(-7 24 22)"><path d="M8 10h17l7 7v24H8Z" fill="${mint}"/><path d="M25 10v8h7M14 23h12"/></g><g transform="rotate(6 29 22)"><rect x="18" y="9" width="20" height="30" rx="3" fill="${paper}"/><path d="M23 17h10m-10 6h7"/></g><path d="M4 26h14l4 4h22l-4 13H8Z" fill="${lime}"/><path d="M15 36h13"/><path d="M39 4v5m-2.5-2.5h5" stroke="${lime}"/>`,
});

export const artNames = Object.freeze(Object.keys(drawings));
export function pictogram(name) {
  const selected = Object.hasOwn(drawings, name) ? name : "file";
  return `<svg class="icon illustrated art-${selected}" viewBox="0 0 48 48" fill="none" stroke="${ink}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${wash}${drawings[selected]}</svg>`;
}

// Dedicated 24px navigation glyphs: no tiny paper folds or decorative sparks.
const compactDrawings = Object.freeze({
  home: `<path d="m3 10 9-7 9 7"/><path d="M5 9v12h14V9L12 4Z" fill="${paper}"/><path d="M9 21v-8h6v8" fill="${lime}"/>`,
  review: `<circle cx="10" cy="10" r="7" fill="${mint}"/><path d="m15.5 15.5 5 5" stroke-width="2.6"/><path d="M7 10h6" stroke="${ink}"/>`,
  file: `<path d="M6 3h8l4 4v14H6Z" fill="${paper}"/><path d="M14 3v5h4" fill="${mint}"/><path d="M9 14h6" stroke="var(--art-lime, #70b851)" stroke-width="2.6"/>`,
  result: `<path d="M3 21h18"/><rect x="5" y="12" width="3" height="6" rx="1" fill="${mint}"/><rect x="11" y="5" width="3" height="13" rx="1" fill="${lime}"/><path d="M19 9v9"/>`,
});
export const compactNavNames = Object.freeze(Object.keys(compactDrawings));
export function compactNavIcon(name) {
  const selected = Object.hasOwn(compactDrawings, name) ? name : "file";
  return `<svg class="icon nav-compact compact-${selected}" viewBox="0 0 24 24" fill="none" stroke="${ink}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${compactDrawings[selected]}</svg>`;
}
export function documentArtwork(id) {
  return pictogram(
    {
      bank: "bank",
      payroll: "payroll",
      exo: "exo",
      home: "housing",
      health: "health",
    }[id] ?? "file",
  );
}
export function itemArtwork(id) {
  return documentArtwork(
    {
      "saldo-bancolombia": "bank",
      "retencion-laboral": "payroll",
      "medicina-prepagada": "health",
      "intereses-vivienda": "home",
    }[id],
  );
}

export const brandMark = `<svg class="brand-symbol brand-person" viewBox="0 0 64 64" fill="none" stroke="#173f3d" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">
  <path d="M7 11C14 2 43 0 54 9c10 8 10 34 2 45-8 10-35 11-47 2C-1 48-1 22 7 11Z" fill="#9de66f" stroke="none"/>
  <path d="M12 33C7 26 11 13 17 11c5-8 19-7 24-1 10 0 15 12 12 20 5 7 0 15-7 16H18c-8-2-10-8-6-13Z" fill="#173f3d"/>
  <path d="M9 60c1-11 10-17 23-17s22 6 23 17" fill="#d2ebd7"/>
  <path d="M25 39v8c0 7 14 7 14 0v-8" fill="#f3c6a7"/>
  <path d="M17 24c9 2 17-3 21-10 0 6 4 10 10 11v10c0 12-8 17-16 17S17 44 17 34Z" fill="#f3c6a7"/>
  <path d="M18 24c3 0 7-1 11-4m8-7c-1 6-3 8-6 11" fill="none"/>
  <ellipse cx="23" cy="35" rx="3.5" ry="2.2" fill="#df998d" stroke="none"/>
  <ellipse cx="42" cy="35" rx="3.5" ry="2.2" fill="#df998d" stroke="none"/>
  <circle cx="26" cy="30" r="1.5" fill="#173f3d" stroke="none"/>
  <circle cx="39" cy="30" r="1.5" fill="#173f3d" stroke="none"/>
  <path d="M28 38q5 4 9-1" fill="none"/>
  <path d="m19 53 8 4 5-4 5 4 8-4" fill="none"/>
</svg>`;
