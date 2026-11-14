import test from "node:test";
import assert from "node:assert/strict";
import { items, freshState, updateCase } from "./model.mjs";
import {
  overviewNextAction,
  readinessMessage,
} from "./review-presentation.mjs";

test("overview resumes the first unprepared item in a stable pending queue, then ends at the summary", () => {
  let state = freshState();
  for (let count = 0; count < items.length; count++) {
    const action = overviewNextAction(state);
    const [path, search] = action.href.split("?");
    const query = new URLSearchParams(search);
    assert.equal(action.label, "Continuar revisión");
    assert.equal(path, `#/detalle/${items[count].id}`);
    assert.equal(query.get("estado"), "pendientes");
    assert.equal(
      query.get("cola"),
      items
        .slice(count)
        .map((item) => item.id)
        .join(","),
    );
    state = updateCase(
      state,
      items[count].id,
      "proposal",
      "Propuesta del demo",
    );
  }
  assert.deepEqual(overviewNextAction(state), {
    label: "Ver resumen de revisión",
    href: "#/resumen",
  });
});

test("readiness wording matches zero, partial and full preparation without implying human review", () => {
  let state = freshState();
  const expected = [
    "Ningún asunto tiene una propuesta guardada.",
    "1 de 4 asuntos tiene una propuesta guardada.",
    "2 de 4 asuntos tienen una propuesta guardada.",
    "3 de 4 asuntos tienen una propuesta guardada.",
    "4 de 4 asuntos tienen una propuesta guardada.",
  ];
  for (let count = 0; count <= items.length; count++) {
    assert.equal(
      readinessMessage(state),
      `${expected[count]} La revisión profesional no ha comenzado.`,
    );
    assert.doesNotMatch(readinessMessage(state), /aunque|aprobado|verificado/);
    if (count < items.length)
      state = updateCase(
        state,
        items[count].id,
        "proposal",
        "Propuesta del demo",
      );
  }
});

test("notes and request drafts do not skip the overview destination or mutate saved state", () => {
  let state = updateCase(
    freshState(),
    items[0].id,
    "request",
    "Solicitud sin enviar",
  );
  state = updateCase(state, items[0].id, "notes", "Contexto ficticio");
  const original = structuredClone(state);
  assert.match(
    overviewNextAction(state).href,
    /^#\/detalle\/saldo-bancolombia\?/,
  );
  assert.match(readinessMessage(state), /^Ningún asunto/);
  assert.deepEqual(state, original);
});
