import { items, isPrepared } from "./model.mjs";

const plain = (value) =>
  String(value)
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();
export function filterReviewItems(
  state,
  query = new URLSearchParams(),
  entries = items,
) {
  const search = plain(query.get("q") ?? "");
  const priority = query.get("prioridad");
  const status = query.get("estado");
  return entries.filter(
    (item) =>
      (!priority || item.priority === priority) &&
      (!status ||
        (status === "preparados"
          ? isPrepared(state, item.id)
          : !isPrepared(state, item.id))) &&
      plain(
        `${item.title} ${item.category} ${item.short} ${item.tag}`,
      ).includes(search),
  );
}
export function filterContext(query = new URLSearchParams()) {
  const result = new URLSearchParams();
  for (const key of ["prioridad", "estado", "q"])
    if (query.get(key)) result.set(key, query.get(key));
  return result;
}
export function stableQueueIds(ids = items.map((item) => item.id)) {
  const selected = new Set(Array.isArray(ids) ? ids : []);
  return items.filter((item) => selected.has(item.id)).map((item) => item.id);
}
export function queueNavigation(id, ids = items.map((item) => item.id)) {
  const queue = stableQueueIds(ids);
  // A direct item link outside the current filter remains visitable, without looping.
  if (!queue.includes(id) && items.some((item) => item.id === id))
    queue.push(id);
  const ordered = stableQueueIds(queue);
  const index = ordered.indexOf(id);
  return {
    ids: ordered,
    index,
    total: ordered.length,
    nextId: index >= 0 ? (ordered[index + 1] ?? null) : null,
  };
}
export function detailHref(
  id,
  query = new URLSearchParams(),
  ids = items.map((item) => item.id),
) {
  const context = filterContext(query);
  context.set("cola", queueNavigation(id, ids).ids.join(","));
  return `#/detalle/${id}?${context}`;
}
export function reviewHref(query = new URLSearchParams()) {
  const context = filterContext(query);
  return `#/revisar${context.size ? `?${context}` : ""}`;
}
export function finishHref(query = new URLSearchParams()) {
  const context = filterContext(query);
  return `#/resumen${context.size ? `?${context}` : ""}`;
}
export function disclosureSourceHref(href, current = new URLSearchParams()) {
  const [path, search = ""] = href.split("?");
  const params = new URLSearchParams(search);
  for (const key of ["calculo", "explicacion"])
    if (current.get(key)) params.set(key, current.get(key));
    else params.delete(key);
  return `${path}${params.size ? `?${params}` : ""}`;
}
