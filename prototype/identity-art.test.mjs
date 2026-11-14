import test from "node:test";
import assert from "node:assert/strict";
import {
  artNames,
  brandMark,
  pictogram,
  documentArtwork,
  itemArtwork,
  compactNavNames,
  compactNavIcon,
} from "./identity-art.mjs";

test("original artwork is decorative, non-focusable and self-contained", () => {
  for (const art of [
    brandMark,
    ...artNames.map(pictogram),
    ...compactNavNames.map(compactNavIcon),
  ]) {
    assert.match(art, /^<svg /);
    assert.match(art, /aria-hidden="true"/);
    assert.match(art, /focusable="false"/);
    assert.doesNotMatch(art, /<script|<foreignObject|<image|href=|\bid=/i);
  }
});
test("all five documents and four review items have distinct semantic drawings", () => {
  assert.equal(
    new Set(["bank", "payroll", "exo", "home", "health"].map(documentArtwork))
      .size,
    5,
  );
  for (const [item, doc] of [
    ["saldo-bancolombia", "bank"],
    ["retencion-laboral", "payroll"],
    ["medicina-prepagada", "health"],
    ["intereses-vivienda", "home"],
  ])
    assert.equal(itemArtwork(item), documentArtwork(doc));
});
test("receipt, extraction, comparison and human-review artwork do not render approval badges", () => {
  for (const name of ["file", "scan", "compare", "reviewer"])
    assert.doesNotMatch(
      pictogram(name),
      /check|approved|verified|aprobado|verificado/i,
    );
});
test("reviewer artwork is distinct from the face reserved for the brand", () => {
  assert.ok(artNames.includes("reviewer"));
  assert.ok(!artNames.includes("person"));
  assert.match(pictogram("reviewer"), /art-reviewer/);
  assert.doesNotMatch(pictogram("reviewer"), /brand-person|ellipse/);
  assert.match(brandMark, /brand-person/);
});
test("compact navigation has four dedicated, simpler 24px variants", () => {
  assert.deepEqual(compactNavNames, ["home", "review", "file", "result"]);
  for (const name of compactNavNames) {
    const small = compactNavIcon(name);
    assert.match(small, /viewBox="0 0 24 24"/);
    assert.match(small, /nav-compact/);
    assert.doesNotMatch(small, /transform=|art-wash/);
    assert.notEqual(small, pictogram(name));
    assert.ok((small.match(/<(?:path|rect|circle)\b/g) ?? []).length <= 4);
  }
  assert.equal(compactNavIcon('" onload="alert(1)'), compactNavIcon("file"));
});
test("unknown artwork names fall back to the document drawing without markup injection", () => {
  assert.equal(pictogram('" onload="alert(1)'), pictogram("file"));
  assert.equal(documentArtwork("unknown"), pictogram("file"));
});
