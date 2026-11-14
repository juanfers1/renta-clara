import test from "node:test";
import assert from "node:assert/strict";
import { items, freshState, updateCase, normalizeState } from "./model.mjs";
import {
  filterReviewItems,
  stableQueueIds,
  queueNavigation,
  detailHref,
  reviewHref,
  finishHref,
  disclosureSourceHref,
} from "./journey.mjs";

test("regression: all four items are visited sequentially, without returning to item one", () => {
  const ids = items.map((item) => item.id),
    visited = [];
  let current = ids[0];
  while (current) {
    assert.ok(!visited.includes(current), "queue must never loop");
    visited.push(current);
    current = queueNavigation(current, ids).nextId;
  }
  assert.deepEqual(visited, ids);
  assert.equal(queueNavigation(ids[3], ids).nextId, null);
  assert.equal(finishHref(), "#/resumen");
});
test("filtered queue follows canonical order and preserves filters through the final destination", () => {
  const query = new URLSearchParams({
    prioridad: "alta",
    estado: "pendientes",
    q: "fuente",
  });
  const entries = filterReviewItems(
    freshState(),
    new URLSearchParams({ prioridad: "alta" }),
  );
  assert.deepEqual(
    entries.map((item) => item.id),
    items.slice(0, 2).map((item) => item.id),
  );
  const ids = entries.map((item) => item.id);
  assert.equal(queueNavigation(ids[0], ids).nextId, ids[1]);
  assert.equal(queueNavigation(ids[1], ids).nextId, null);
  for (const href of [
    detailHref(ids[0], query, ids),
    reviewHref(query),
    finishHref(query),
  ]) {
    const params = new URLSearchParams(href.split("?")[1]);
    assert.equal(params.get("prioridad"), "alta");
    assert.equal(params.get("estado"), "pendientes");
    assert.equal(params.get("q"), "fuente");
  }
});
test("preparation does not remove an item from the frozen journey or cause backward navigation", () => {
  const query = new URLSearchParams({ estado: "pendientes" });
  let state = freshState();
  const ids = filterReviewItems(state, query).map((item) => item.id);
  for (let i = 0; i < ids.length; i++) {
    state = updateCase(state, ids[i], "proposal", "Propuesta ficticia");
    const navigation = queueNavigation(ids[i], ids);
    assert.equal(navigation.index, i);
    assert.equal(navigation.total, 4);
    assert.equal(navigation.nextId, ids[i + 1] ?? null);
  }
  assert.equal(filterReviewItems(state, query).length, 0);
});
test("invalid, duplicated or reordered queue IDs cannot create a cycle", () => {
  const ids = items.map((item) => item.id);
  assert.deepEqual(
    stableQueueIds([ids[1], ids[0], ids[1], "unknown"]),
    ids.slice(0, 2),
  );
  assert.equal(queueNavigation(ids[3], [ids[0]]).nextId, null);
});
test("existing version-two notes, requests, proposals and scenario remain unchanged", () => {
  let state = freshState();
  for (const item of items)
    state = updateCase(state, item.id, "proposal", item.proposal);
  state = updateCase(state, items[0].id, "notes", "Nota anterior");
  state = updateCase(state, items[0].id, "request", "Solicitud anterior");
  state = {
    ...state,
    healthAttached: true,
    scenario: "payroll",
    packagePrepared: true,
  };
  assert.deepEqual(normalizeState(state), state);
});
test("source links preserve disclosure state without losing filters, queue or highlighted field", () => {
  const href =
    "#/detalle/retencion-laboral?prioridad=alta&cola=saldo-bancolombia%2Cretencion-laboral&documento=exo&pagina=2&campo=withholding";
  const expanded = disclosureSourceHref(
    href,
    new URLSearchParams({ calculo: "abierto", explicacion: "abierta" }),
  );
  const params = new URLSearchParams(expanded.split("?")[1]);
  assert.equal(params.get("calculo"), "abierto");
  assert.equal(params.get("explicacion"), "abierta");
  assert.equal(params.get("prioridad"), "alta");
  assert.equal(params.get("cola"), "saldo-bancolombia,retencion-laboral");
  assert.equal(params.get("documento"), "exo");
  assert.equal(params.get("pagina"), "2");
  assert.equal(params.get("campo"), "withholding");
  assert.equal(disclosureSourceHref(expanded), href);
});
