# Renta Clara — Guided Evidence Review

## Product framing

Renta Clara is a Colombian personal-tax review experience for natural persons. It helps a person understand a draft return, inspect the source of each figure, and identify unresolved items before a possible professional review or filing step.

The prototype must never represent automated extraction, a cross-check, or a preliminary calculation as legal verification. It does not file a return with DIAN.

## Reference patterns

1. **Ramp** — field-level discrepancy explanations beside the review state, with an explicit next action. Do not copy automated verification labels as legal approval.
2. **Pennylane** — a supporting-document panel with name, date, amount and distinct suggested/accepted links. Linking a document does not mean professional review.
3. **Copilot Money** — a bounded "To Review" queue with scannable names, categories and aligned amounts. Do not copy bulk approval as completion of human review.
4. **Taxfix** — plain-language categories and a path from a summary into its inputs. Do not transfer German tax rules or filing states.
5. **Lunch Money** — overview hierarchy and distinct review tasks, with less density for Renta Clara's audience.

The team visually inspected these five references. [Ramp support](https://support.ramp.com/receipt-verification), [Pennylane help](https://help.pennylane.com/fr/articles/18804-ajouter-des-justificatifs-a-une-transaction), [Copilot Money help](https://help.copilot.money/en/articles/6045480-dashboard-tab-overview), [Taxfix help](https://support.taxfix.de/hc/en-us/articles/28609996659101-How-can-I-review-my-tax-calculation), [Lunch Money media kit](https://lunchmoney.app/media-kit/).

Tributi remains a secondary Colombian-language/context reference, not the visual template. Renta Clara should avoid making a named chatbot the primary identity because Tributi markets an agent named Clara.

## Design principles

- **Evidence before confidence.** Every important figure should expose its source.
- **Four distinct states.** “Documento recibido”, “Datos extraídos”, “Cruce completado”, and “Revisión humana” are never interchangeable.
- **Plain language with precise caveats.** Explain what is known, what is inferred, and what remains unresolved.
- **Contextual AI.** Automated assistance summarizes and explains; it does not choose the legally correct figure.
- **Progress without false completion.** The progress indicator measures preparation controls, not tax correctness.
- **Detail on demand.** The overview stays calm; supporting evidence and denser comparisons live in the detail view.

## Visual system

The palette adapts the colors of the original Renta Clara presentation to the prototype.

- Primary ink / forest: `#173F3D`
- Brand green: `#2F9E68`
- Dark action green for white text: `#176C52` (white on the brighter brand green is insufficient for normal small text)
- Bright lime accent: `#9DE66F`
- Paper background: `#F7F8EF`
- Completed cross-check: muted teal, not the primary brand color
- Needs attention: amber
- High-priority unresolved: coral
- Type: locally bundled Manrope variable font, with an OFL license in `prototype/assets/`; tabular figures for amounts, no competing monospace family

The palette follows the original pitch presentation: deep forest, bright lime, mint, and warm paper. Green is the brand language, while blue, amber, coral, and neutral gray remain reserved for workflow states so color never falsely implies verification.

## Illustration language

Use original, simple line-art figures inspired by the pitch deck's playful financial imagery: documents, comparison paths, a magnifier, and a coin. Figures use rounded geometry, heavy dark outlines, lime fills, and restrained mint backgrounds. Avoid approval check marks in the decorative figure. It is not evidence of a completed workflow state.

The September 28 identity extension carries that same language into all five pages. A smiling adult person with wavy hair is reserved for the brand; it is not a named AI agent, the fictitious LG profile, or an assigned professional. Human/professional-review status uses a neutral document-and-loupe symbol, never a face. Category drawings distinguish bank, payroll, health, housing and exogenous-information documents; receipt, extraction, comparison and human review retain separate written states. Drawings never certify those states. The approved overview illustration is unchanged.

Use richer art in orientation areas, category drawings beside review items and documents, and quieter line arrows/close controls for actions. Preserve forest, lime, mint, warm paper and Manrope. Small hover responses apply only to fine pointers without a reduced-motion preference; no continuous animation. All decorative SVGs are hidden from assistive reading and excluded from focus. The editable originals live in `prototype/identity-art.mjs`; sizing and color adaptations live in `prototype/identity.css`.

## Demo data contract

All names, identifiers, files, and amounts are fictitious and internally consistent. The year is 2025, reviewed in 2026. The current state is always “No presentada”. A fixed illustrative parameter of COP 9,440,000 minus a selected withholding produces COP 1,840,000 or COP 1,520,000; this is not a Colombian tax calculation. Four issues remain professionally unresolved even when their proposals are prepared. Human review has not started.

Initial preparation is 4 of 7 controls (57%), from the same count used by the progress bar. Four initial documents expose eight actual fixture fields; adding the synthetic health document leaves extraction and cross-check pending. “100% prepared” can only describe the preparation controls, never legal correctness or human approval.

## Navigation model

- **Resumen:** progress, document availability, extraction status, cross-check status, and pending items.
- **Por revisar:** prioritized queue with explanations and amount context.
- **Detalle:** source-to-source comparison, document preview, distinct pipeline states, and next action.
- **Resultado:** preparation readiness and next action first, then professionally unresolved questions and human-review state; an explicitly fictitious calculation lives in a secondary disclosure.
- **Soportes:** all synthetic documents, receipt metadata, and extraction/human-review state.

## Readability and workflow refinement · 28 September 2026

The existing visual identity, typography family, figures, source-linked comparison and demo fixtures are preserved. Frontend Design informed the more deliberate reading hierarchy; Web Design Guidelines informed readable mobile type, semantic controls, focus restoration, comfortable targets and the non-overlapping bottom navigation.

- Mobile important instructions and explanations: 16 px; workflow actions: 15 px; source metadata: 12 px. Reflow and spacing replace text shrinkage. At 320 px the two source cards stack deliberately.
- Put a concise next-step cue directly after the comparison. Keep longer reasons and predefined assistance in a native disclosure, not a fixed action toolbar.
- Three distinct steps: request information (an unsent draft), add context (one note entry point), and save a proposal for professional review. Only the proposal prepares an item. Request drafts are never called prepared items.
- Capture a queue in canonical order when entering from the list. Keep priority, state and search filters in links. Saved proposals never reorder that captured queue. The final item leads explicitly to the complete review summary, with a link back to the filtered list when appropriate.
- Lead the result page with prepared-item count, outstanding questions and the next action. Keep source-linked scenarios and the demo caveat in a secondary disclosure. Even 4/4 prepared items leave four questions professionally unvalidated.
- Preserve disclosure state across source inspection. Opening a supporting document must not discard the expanded reason or calculation context.

The illustrated demo uses the version two browser storage key. The functional app saves its cases in SQLite.

## Post-review identity refinements · resource version 7

- Reserve all faces for the brand links. Neutral review artwork has no avatar or approval badge.
- Put a lime “Continuar revisión” link after the hero explanation and before preparation progress. Resume the first unprepared item in canonical order using a stable pending queue. With four proposals, link to the review summary instead. Opening an item still does not prepare it.
- Use four dedicated 24px navigation variants on mobile: house, magnifier, document and chart. Keep the richer art in desktop navigation, cards and section headers. Accessible names and selected states remain text-based.
- Tighten mobile document-card padding and vertical margins; keep 16px titles, 12px supporting metadata and 44px document links. Preserve dates, page counts, extraction/receipt badges, human-review status and source links.
- Derive readiness copy from the actual proposal count, including zero, singular and plural states. Always state that professional review has not begun; prepared does not mean approved.

The [test guide](pruebas.md) describes browser checks and [the backlog](pendientes.md) tracks usability sessions with participants.
