import { items, isPrepared, preparedCount } from "./model.mjs";
import { detailHref } from "./journey.mjs";

// Presentation only: never changes preparation, human review or saved state.
export function overviewNextAction(state) {
  const pending = items.filter((item) => !isPrepared(state, item.id));
  return pending.length
    ? {
        label: "Continuar revisión",
        href: detailHref(
          pending[0].id,
          new URLSearchParams({ estado: "pendientes" }),
          pending.map((item) => item.id),
        ),
      }
    : { label: "Ver resumen de revisión", href: "#/resumen" };
}

export function readinessMessage(state) {
  const count = preparedCount(state);
  const proposals =
    count === 0
      ? "Ningún asunto tiene una propuesta guardada."
      : count === 1
        ? "1 de 4 asuntos tiene una propuesta guardada."
        : `${count} de 4 asuntos tienen una propuesta guardada.`;
  return `${proposals} La revisión profesional no ha comenzado.`;
}
