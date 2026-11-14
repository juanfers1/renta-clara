import test from "node:test";
import assert from "node:assert/strict";
import {
  DEMO,
  documents,
  items,
  freshState,
  normalizeState,
  updateCase,
  progress,
  preparedCount,
  pendingCount,
  availableDocuments,
  scenarioResult,
  reviewPackage,
} from "./model.mjs";
test("initial counts use the same seven controls and four unresolved cases", () => {
  const state = freshState();
  assert.equal(preparedCount(state), 0);
  assert.equal(pendingCount(state), 4);
  assert.equal(availableDocuments(state).length, 4);
  assert.equal(progress(state).complete, 4);
  assert.equal(progress(state).total, 7);
  assert.equal(progress(state).percent, 57);
});
test("every extracted source figure and difference matches the synthetic document", () => {
  for (const item of items)
    for (const source of item.sources) {
      if (source.doc === "health" || !source.doc) continue;
      const field = documents
        .find((doc) => doc.id === source.doc)
        .fields.find((field) => field.key === source.field);
      assert.equal(field.value, source.value);
      assert.equal(field.page, source.page);
    }
  for (const item of items.filter((item) => item.kind === "difference"))
    assert.equal(
      Math.abs(item.sources[0].value - item.sources[1].value),
      item.amount,
    );
  assert.equal(
    documents.reduce((count, doc) => count + doc.fields.length, 0),
    8,
  );
});
test("illustrative arithmetic is internally consistent in both scenarios", () => {
  assert.equal(scenarioResult(freshState()).balance, 1840000);
  assert.equal(
    scenarioResult({ ...freshState(), scenario: "payroll" }).balance,
    1520000,
  );
  assert.equal(DEMO.exampleTax, 9440000);
});
test("notes and requests never prepare or professionally validate a case", () => {
  let state = updateCase(
    freshState(),
    items[0].id,
    "notes",
    "  Texto de prueba  ",
  );
  state = updateCase(state, items[0].id, "request", "Solicitud ficticia");
  assert.equal(state.cases[items[0].id].notes[0].text, "Texto de prueba");
  assert.equal(preparedCount(state), 0);
  assert.equal(reviewPackage(state).humanReview, "No iniciada");
  assert.equal(reviewPackage(state).filed, false);
});
test("received health support does not imply extraction, cross-check or human review", () => {
  const state = { ...freshState(), healthAttached: true };
  const health = availableDocuments(state).find((doc) => doc.id === "health");
  assert.equal(health.extracted, false);
  assert.equal(health.crossed, false);
  assert.equal(progress(state).complete, 5);
  assert.equal(progress(state).percent, 71);
  assert.equal(
    reviewPackage(state).documents.find((doc) => doc.id === "health")
      .humanReviewed,
    false,
  );
});
test("all proposals enable preparation but leave all four cases professionally unresolved", () => {
  let state = freshState();
  for (const item of items)
    state = updateCase(state, item.id, "proposal", item.proposal);
  state = normalizeState({
    ...state,
    healthAttached: true,
    packagePrepared: true,
  });
  assert.equal(progress(state).percent, 100);
  assert.equal(preparedCount(state), 4);
  assert.equal(pendingCount(state), 0);
  const result = reviewPackage(state);
  assert.equal(result.unresolvedItems.length, 4);
  assert.ok(
    result.unresolvedItems.every((item) => item.stillNeedsProfessionalReview),
  );
  assert.equal(result.legallyValidated, false);
  assert.equal(result.filed, false);
  assert.equal(result.humanReview, "No iniciada");
  state = updateCase(state, items[0].id, "notes", "Cambio de contexto");
  assert.equal(state.packagePrepared, false);
});
test("corrupt, legacy and incomplete states are normalized without promoting review states", () => {
  assert.deepEqual(normalizeState(null), freshState());
  assert.deepEqual(normalizeState({ version: 1 }), freshState());
  assert.equal(
    normalizeState({ ...freshState(), packagePrepared: true }).packagePrepared,
    false,
  );
  const state = normalizeState({
    version: 2,
    cases: { [items[0].id]: { notes: [{ text: "Nota", date: "not-a-date" }] } },
  });
  assert.equal(state.cases[items[0].id].notes[0].date, DEMO.referenceDate);
});
test("invalid input and oversized input are rejected, with bounded notes", () => {
  assert.throws(() => updateCase(freshState(), "unknown", "notes", "Texto"));
  assert.throws(() =>
    updateCase(freshState(), items[0].id, "unknown", "Texto"),
  );
  assert.throws(() => updateCase(freshState(), items[0].id, "notes", "  "));
  assert.throws(() =>
    updateCase(freshState(), items[0].id, "notes", "x".repeat(1501)),
  );
  let state = freshState();
  for (let i = 0; i < 30; i++)
    state = updateCase(state, items[0].id, "notes", `Nota ${i}`);
  assert.equal(state.cases[items[0].id].notes.length, 25);
});
