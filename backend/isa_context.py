"""Grounded case context, fact cards, and curated DIAN knowledge retrieval for Isa."""
from functools import lru_cache
import json
from pathlib import Path
import re
from urllib.parse import urlparse

import annual

KNOWLEDGE_DIR = Path(__file__).resolve().parent / "knowledge"
REQUIRED_FIELDS = (
    "id", "title", "year", "topics", "keywords", "summary",
    "sources", "reviewed_on", "scope", "followup",
)
STOPWORDS = frozenset((
    "a al algo ante con como cual cuales cuando de del desde donde el ella ellas ellos en "
    "entre era es esa esas ese eso esos esta estas este esto estos fue ha han hay la las le les "
    "lo los mas me mi mis muy no o para pero por porque puedo puede pueden que quien se si sin "
    "sobre son su sus te tengo tiene tienen tu tus un una unas uno unos y ya"
).split())
CASE_ONLY_QUERY = re.compile(
    r"\b(?:cuanto me|cuanto es mi|de donde salen? mis|mis retenciones|mis salarios|mis ingresos|"
    r"mis certificados|que (?:datos |documentos |certificados )?(?:me )?falta|que sigue|por hacer|"
    r"siguiente paso|saldo estimado|como se calculo|mi borrador)\b"
)
CONCEPT_CUE = re.compile(
    r"\b(?:que es|que significa|que diferencia|diferencia|que pasa|que debo|que situaciones|"
    r"como funciona|como saco|como obtengo|como presento|donde presento|necesito|sirve|sirven|"
    r"debo declarar|si declaro|si tengo|si tuve|si vivi|fuera de colombia|fuera del calculo|"
    r"residente fiscal|no residente|residencia|rut|firma electronica|calendario|plazo|"
    r"presentar oficialmente|antes de firmar|antes de presentar|acuse|honorarios|pension|"
    r"pensiones|arriendo|arrendamientos|patrimonio|bienes|deudas|extracto|soportes|"
    r"certificado de ingresos|contador|terceros|sugerida|intereses|sanciones|"
    r"retencion en la fuente|alcance|tope|limites)\b"
)
EXOGENA_CORRECTION = re.compile(
    r"\b(?:corrij[oa]|corregir|corrige|correccion|error|equivocad[oa]|no coincide)\b"
)
MUTATION_TARGETS = (
    r"(?:(?:mis?|los?|las?|el|la|est[eoa]s?|es[oa]s?|tod[oa]s? (?:los?|las?|mis?)) )?"
    r"(?:certificados?|soportes?|exogena|borrador|datos?|cifras?|bienes|deudas|extractos?|patrimonio|constancia)\b"
)
MUTATION_INTENT = re.compile(
    r"(?:(?:marca|marcame|marcarme|marcames|da|pon|deja)(?:me|r|lo|la|los|las)? (?:como )?(?:confirmad|presentad|resuelt|aclarad|list)|"
    r"(?:^(?:por favor |isa )?(?:me |te pido que |quiero que |puedes |ayudame a )?|(?:y |luego |entonces ))"
    r"(?:confirma(?:me|r|rl[oa]s?|s)?|confirmes|aprueba(?:me|r|rl[oa]s?|s)?|apruebes) " + MUTATION_TARGETS + r"|"
    r"(?:presenta|radica|firma|envia)(?:me|r|l[oa]s?)? (?:por mi |ante la dian )*(?:mi |la |el )?(?:declaracion|formulario)|"
    r"(?:cambia|actualiza|modifica)(?:r|me)? (?:el )?estado)"
)
CONCEPT_TOPIC_PRIORITY = ("obligacion", "retenciones", "exogena", "banco", "resultado", "empleadores", "pendientes")
FACT_CONTEXT_LABELS = {
    "resident": ("Residencia fiscal en Colombia", "confirmado"),
    "iva": ("Responsable de IVA al cierre", "confirmado"),
    "first": ("Primera declaración de renta", "confirmado"),
    "other": ("Solo salarios ordinarios sin otros ingresos", "confirmado"),
}
GUIDANCE_CASE_NOTES = {
    "rut_y_firma": "Aquí preparas tus cifras y el resumen; cuando vayas a presentar ante la DIAN necesitarás el RUT actualizado y tu firma electrónica activa.",
    "certificado_laboral": "Este proceso valida tus certificados laborales confirmados; deducciones o dependientes adicionales cambian la revisión fuera del cálculo básico.",
    "soportes_patrimonio": "Los bienes y deudas al 31 de diciembre deben respaldarse con certificados o escrituras del cierre del año, no con el movimiento total del año.",
    "declarar_y_pagar": "Cumplir un tope activa la obligación de presentar el formulario, aunque después la liquidación pueda dar saldo a favor, cero o por pagar.",
    "presentacion_oficial": "Renta Clara no presenta ni radica ante la DIAN por ti; ese trámite se hace directamente en el portal de la DIAN según el calendario vigente.",
    "delegacion_contador": "Puedes llevar un paquete ordenado con soportes confirmados y dudas puntuales para agilizar la revisión con tu contador.",
    "residencia_por_aclarar": "La residencia fiscal determina qué reglas aplican y si el cálculo automático del caso puede continuar.",
    "retenciones_del_ano": "Las retenciones laborales confirmadas se restan del impuesto estimado, pero no prueban por sí solas que la declaración ya fue presentada.",
    "perfil_fuera_calculo": "Si además de salarios hubo pensión, honorarios, arriendos o beneficios especiales, el cálculo automático se detiene para revisión humana.",
}


GUIDANCE_SIMPLE_NOTES = {
    "rut_y_firma": "En palabras simples: el RUT es tu registro de contribuyente y la firma electrónica es tu clave digital para firmar la declaración en la DIAN. Son requisitos previos de acceso; tenerlos no significa que ya presentaste la declaración.",
    "certificado_laboral": "En palabras simples: el certificado laboral resume lo que te pagó cada empleador y lo que te retuvo en 2025. Otros descuentos o dependientes necesitan sus propios soportes y revisión.",
    "soportes_patrimonio": "En palabras simples: para bienes y deudas vale el saldo que tenías el 31 de diciembre de 2025 con su certificado o escritura, no la suma de todos los movimientos del año.",
    "declarar_y_pagar": "En palabras simples: declarar es enviar tu formulario si cumples un tope; pagar solo ocurre si después del cálculo te da saldo a cargo. También puede resultar saldo cero o a favor.",
    "presentacion_oficial": "En palabras simples: aquí armas tu borrador y resumen; luego entras al portal de la DIAN según tu calendario, firmas el formulario y lo presentas oficialmente.",
    "delegacion_contador": "En palabras simples: puedes entregarle a tu contador tus soportes ordenados y dudas, pero invitarlo en esta app no lo vuelve apoderado ni reemplaza el trámite oficial ante la DIAN.",
    "residencia_por_aclarar": "En palabras simples: vivir fuera de Colombia no define por sí solo si eres o no residente fiscal; hay que revisar tus días y vínculos antes de confiar en este cálculo automático.",
    "retenciones_del_ano": "En palabras simples: la retención es un adelanto de impuesto que descontó tu empleador en nómina. Sirve para restar al liquidar, pero no reemplaza presentar la declaración.",
    "perfil_fuera_calculo": "En palabras simples: este cálculo solo cubre salarios ordinarios; si tuviste pensión, honorarios, arriendos o correcciones, la estimación requiere revisión humana.",
    "exogena_reporte_terceros": "En palabras simples: la Exógena es lo que otros reportaron sobre ti a la DIAN. Si un dato difiere de tus certificados, pides la corrección al banco o empleador que reportó.",
}


def normalize(text):
    """Return lowercase ASCII alphanumeric tokens separated by single spaces."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", annual.plain(text or ""))
    return " ".join(cleaned.split())


def meaningful_tokens(text):
    """Split normalized text into tokens useful for matching Spanish tax concepts."""
    return [tok for tok in normalize(text).split() if len(tok) >= 3 and tok not in STOPWORDS]


def is_official_dian_url(url):
    """Allow only HTTPS URLs hosted on official DIAN domains."""
    if not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and (host == "dian.gov.co" or host.endswith(".dian.gov.co"))


def validate_entry(entry, expected_year):
    """Validate structure and official source constraints for one knowledge item."""
    if not isinstance(entry, dict):
        raise ValueError("Cada entrada de conocimiento debe ser un objeto JSON.")
    for field in REQUIRED_FIELDS:
        if not entry.get(field):
            raise ValueError(f"Falta el campo requerido '{field}' en la biblioteca.")
    if str(entry["year"]) != expected_year:
        raise ValueError(f"El año de '{entry['id']}' no coincide con {expected_year}.")
    if not isinstance(entry["topics"], list) or not isinstance(entry["keywords"], list):
        raise ValueError(f"Topics y keywords inválidos en '{entry['id']}'.")
    sources = entry["sources"]
    if not isinstance(sources, list) or not sources:
        raise ValueError(f"Faltan fuentes oficiales en '{entry['id']}'.")
    clean_sources = []
    for src in sources:
        if not isinstance(src, dict) or not src.get("title") or not src.get("section") or not is_official_dian_url(src.get("url")):
            raise ValueError(f"Fuente inválida o fuera de dian.gov.co en '{entry['id']}'.")
        clean_sources.append({"title": src["title"], "url": src["url"], "section": src["section"]})
    return {
        "id": str(entry["id"]),
        "title": str(entry["title"]),
        "year": str(entry["year"]),
        "topics": [str(item) for item in entry["topics"]],
        "keywords": [str(item) for item in entry["keywords"]],
        "summary": str(entry["summary"]),
        "sources": clean_sources,
        "reviewed_on": str(entry["reviewed_on"]),
        "scope": str(entry["scope"]),
        "followup": str(entry["followup"]),
    }


def audit_library(year):
    """Verify full editorial governance rules (unique IDs, 45-85 word summaries) for tests."""
    entries = load_knowledge(year)
    if entries is None:
        raise ValueError(f"No existe biblioteca para el año {year}.")
    for entry in entries:
        words = len(entry["summary"].split())
        if not 45 <= words <= 85:
            raise ValueError(f"'{entry['id']}' tiene {words} palabras; debe estar entre 45 y 85.")
    return entries


@lru_cache(maxsize=8)
def load_knowledge(year):
    """Load curated knowledge strictly for the matching tax year, never falling back silently."""
    if not isinstance(year, str) or not re.fullmatch(r"20\d{2}", year):
        return None
    path = KNOWLEDGE_DIR / f"{year}.json"
    if not path.is_file():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"Biblioteca vacía o inválida para {year}.")
    entries, seen = [], set()
    for item in raw:
        clean = validate_entry(item, year)
        if clean["id"] in seen:
            raise ValueError(f"Identificador duplicado '{clean['id']}' en {year}.json.")
        seen.add(clean["id"])
        entries.append(clean)
    return tuple(entries)


def known_guidance_ids(year=None):
    """Return the set of curated guidance IDs across supported knowledge files."""
    if year is not None:
        entries = load_knowledge(year)
        return {entry["id"] for entry in entries} if entries else set()
    ids = set()
    for path in sorted(KNOWLEDGE_DIR.glob("20*.json")):
        entries = load_knowledge(path.stem)
        if entries:
            ids.update(entry["id"] for entry in entries)
    return ids


def find_entry(entries, guidance_id):
    """Return the curated knowledge entry matching an exact guidance ID."""
    if not entries or not guidance_id:
        return None
    return next((entry for entry in entries if entry["id"] == guidance_id), None)


def case_context(snap):
    """Build a structured snapshot of confirmed facts, pending items, unknowns, and blockers."""
    case = snap.get("case") or {}
    year = case["year"] if "year" in case else "2025"
    guided = snap.get("annual") or {}
    intake = guided.get("intake") or {"state": "pendiente", "payroll": [], "additional": []}
    certificates = guided.get("certificates") or []
    totals = guided.get("totals")
    issue = guided.get("issue")
    profile = guided.get("profile")
    tax = guided.get("tax") or {"facts": {}, "screening": {"status": "pendiente", "criteria": []}, "estimate": None, "step": "contexto", "reason": None}
    facts = tax.get("facts") or {}
    screening = tax.get("screening") or {"status": "pendiente", "criteria": []}
    receipt = guided.get("receipt")
    filing = snap.get("filing", "no_presentada")
    bank_comp = snap.get("exogena_comparison") or {"comparable": False}

    confirmed, pending, unknown, boundaries = [], [], [], []
    if intake.get("state") == "disponible":
        pending.append("cotejo_exogena")
        if intake.get("additional"):
            boundaries.append("otros_conceptos_exogena")
    elif intake.get("state") == "incompatible":
        boundaries.append("exogena_incompatible")
    else:
        pending.append("exogena")

    if profile == "other":
        boundaries.append("perfil_otros")
    elif not profile:
        pending.append("perfil")
    elif totals:
        confirmed.append("certificados_laborales")
        used_certs = [c for c in certificates if c.get("confirmed")]
        if used_certs and all(all(k in c["confirmed"] for k in ("gross", "health", "pension")) for c in used_certs):
            confirmed.append("campos_renta_certificados")
        else:
            pending.append("campos_renta_certificados")
    else:
        pending.append("certificados_laborales")

    if issue:
        boundaries.append("conflicto_certificados")

    expected_answers = {"resident": "yes", "iva": "no", "first": "yes", "other": "no"}
    for key, target in expected_answers.items():
        val = facts.get(key)
        if val is None:
            pending.append(key)
        elif val == "unknown":
            unknown.append(key)
        elif val == target:
            confirmed.append(key)
        else:
            boundaries.append(key)

    if facts.get("assets") is not None:
        confirmed.append("assets")
    else:
        pending.append("assets")
    if facts.get("debts") is not None:
        confirmed.append("debts")
    else:
        pending.append("debts")
    if facts.get("assets") is not None and facts.get("debts") is not None and int(facts["debts"]) > int(facts["assets"]):
        boundaries.append("deudas_superan_bienes")

    if tax.get("step") == "movimientos":
        pending.append("movimientos")
    elif all(facts.get(k) is not None for k in ("card", "spend", "deposits")):
        confirmed.append("movimientos")

    if bank_comp.get("comparable"):
        if int(bank_comp.get("difference", 0)) == 0:
            confirmed.append("banco_coincide")
        else:
            boundaries.append("diferencia_banco")

    has_receipt = bool(receipt)
    filed = filing != "no_presentada"
    if filed:
        confirmed.append("presentacion_oficial")
    else:
        pending.append("presentacion_oficial")
        if has_receipt:
            boundaries.append("presentacion_sin_comprobar")

    if tax.get("reason") and tax.get("step") == "revisar":
        boundaries.append("revisar")

    return {
        "year": year,
        "step": tax.get("step") or "contexto",
        "profile": profile,
        "intake_state": intake.get("state", "pendiente"),
        "payroll_count": len(intake.get("payroll") or []),
        "has_additional_exogena": bool(intake.get("additional")),
        "confirmed_cert_count": sum(1 for c in certificates if c.get("confirmed")),
        "has_unconfirmed_cert": any(not c.get("confirmed") for c in certificates),
        "has_totals": bool(totals),
        "has_estimate": bool(tax.get("estimate")),
        "screening_status": screening.get("status", "pendiente"),
        "issue": issue,
        "reason": tax.get("reason"),
        "facts": facts,
        "bank_comparable": bool(bank_comp.get("comparable")),
        "bank_diff_nonzero": bool(bank_comp.get("comparable") and int(bank_comp.get("difference", 0)) != 0),
        "has_receipt": has_receipt,
        "filed": filed,
        "confirmed": confirmed,
        "pending": pending,
        "unknown": unknown,
        "boundaries": boundaries,
    }


def _tokens_match(q_tok, kw_tok):
    if q_tok == kw_tok:
        return True
    return len(q_tok) >= 6 and len(kw_tok) >= 6 and q_tok[:6] == kw_tok[:6]


def score_entry(entry, norm_q, q_tokens, topic, ctx):
    """Score one curated entry against the user's question and light case signals."""
    score = 0.0
    matched_signal = False
    for raw_kw in entry["keywords"]:
        kw = normalize(raw_kw)
        if not kw:
            continue
        words = kw.split()
        if len(words) > 1:
            if f" {kw} " in f" {norm_q} ":
                score += 6.0 + min(3.0, len(words) - 1)
                matched_signal = True
            elif all(any(_tokens_match(qt, wt) for qt in q_tokens) for wt in words):
                score += 4.5
                matched_signal = True
        elif any(_tokens_match(qt, kw) for qt in q_tokens):
            score += 4.0
            matched_signal = True

    title_tokens = meaningful_tokens(entry["title"])
    summary_tokens = meaningful_tokens(entry["summary"])
    title_hits = sum(1 for qt in q_tokens if any(_tokens_match(qt, tt) for tt in title_tokens))
    summary_hits = sum(1 for qt in q_tokens if any(_tokens_match(qt, st) for st in summary_tokens))
    if title_hits:
        score += min(4.0, title_hits * 2.0)
        matched_signal = True
    if summary_hits:
        score += min(3.0, float(summary_hits))
        if summary_hits >= 2:
            matched_signal = True

    if topic in entry["topics"] and matched_signal:
        score += 1.5
    elif topic in entry["topics"] and topic not in ("otra", "pendientes") and not CASE_ONLY_QUERY.search(norm_q):
        # Allow a direct topic fallback only if the user named that area explicitly.
        score += 2.0

    # Light context tie-breakers never fabricate relevance when lexical match is weak.
    if matched_signal:
        eid = entry["id"]
        if eid == "residencia_por_aclarar" and ctx["facts"].get("resident") in ("unknown", "no"):
            score += 1.5
        elif eid == "perfil_fuera_calculo" and (ctx["profile"] == "other" or ctx["facts"].get("other") in ("yes", "unknown") or ctx["facts"].get("iva") in ("yes", "unknown")):
            score += 1.5
        elif eid == "soportes_patrimonio" and ("assets" in ctx["pending"] or "debts" in ctx["pending"] or "deudas_superan_bienes" in ctx["boundaries"]):
            score += 1.0
        elif eid == "exogena_reporte_terceros" and ctx["intake_state"] == "disponible":
            score += 0.5
        elif eid == "retenciones_del_ano" and ctx["has_totals"]:
            score += 0.5
    return score, matched_signal


def match_knowledge(entries, question, topic, ctx):
    """Return the highest-scoring curated entry when relevance clears threshold, else None."""
    if not entries:
        return None
    norm_q = normalize(question)
    q_tokens = meaningful_tokens(question)
    best_entry, best_score, best_lexical = None, 0.0, False
    for entry in entries:
        score, lexical = score_entry(entry, norm_q, q_tokens, topic, ctx)
        if score > best_score:
            best_entry, best_score, best_lexical = entry, score, lexical
    if best_entry and (best_score >= 3.5 or (not best_lexical and best_score >= 2.0 and topic in ("exogena", "retenciones", "obligacion"))):
        return best_entry, best_score, best_lexical
    return None


def _profile_fact_cards(ctx):
    cards = []
    facts = ctx["facts"]
    for key in ("resident", "other", "iva", "first"):
        val = facts.get(key)
        if val in ("unknown", "no") if key == "resident" else (val == "unknown" or (key == "other" and val == "yes") or (key == "iva" and val == "yes") or (key == "first" and val == "no")):
            label, _ = FACT_CONTEXT_LABELS[key]
            state = "por_aclarar" if val == "unknown" else "fuera_de_alcance"
            text = "Marcada como «No sé» · por aclarar" if val == "unknown" else "Respuesta fuera del cálculo automático"
            cards.append(("sit_" + key, {"label": label, "value": text, "state": state, "source": "Situación del caso"}))
    if facts.get("resident") == "yes":
        cards.append(("sit_resident", {"label": "Residencia fiscal", "value": "Confirmada en Colombia", "state": "confirmado", "source": "Situación del caso"}))
    elif facts.get("resident") is None and ctx["has_totals"]:
        cards.append(("sit_resident", {"label": "Residencia fiscal", "value": "Pendiente responder en situación", "state": "pendiente", "source": "Situación del caso"}))
    return cards


def fact_cards(ctx, topic, guidance_id=None):
    """Return up to 4 concise fact cards separating confirmed facts, unknowns, and pending steps."""
    payer_label = "pagador laboral" if ctx["payroll_count"] == 1 else "pagadores laborales"
    exogena_card = {
        "disponible": {
            "label": "Exógena DIAN",
            "value": (
                f"Datos de terceros: {ctx['payroll_count']} {payer_label}"
                + (" · con otros conceptos" if ctx["has_additional_exogena"] else "")
                + " · falta cotejar cifras"
            ),
            "state": "recibido",
            "source": "Excel DIAN (reportado por terceros)",
        },
        "incompatible": {"label": "Exógena DIAN", "value": "Excel de otro titular o año", "state": "por_aclarar", "source": "Excel DIAN"},
    }.get(ctx["intake_state"], {"label": "Exógena DIAN", "value": "Sin cargar (opcional al inicio)", "state": "pendiente", "source": "Excel DIAN"})

    if ctx["issue"]:
        cert_card = {"label": "Certificados laborales", "value": ctx["issue"], "state": "por_aclarar", "source": "Certificados"}
    elif ctx["profile"] == "other":
        cert_card = {"label": "Certificados y perfil", "value": "Situación fuera de solo salarios", "state": "fuera_de_alcance", "source": "Perfil del caso"}
    elif ctx["has_totals"]:
        detail = ("Salarios, aportes y retenciones confirmados"
                  if "campos_renta_certificados" in ctx["confirmed"]
                  else "Salarios y retenciones confirmados · faltan brutos o aportes para renta")
        cert_label = "confirmado" if ctx["confirmed_cert_count"] == 1 else "confirmados"
        cert_card = {"label": "Certificados laborales", "value": f"{ctx['confirmed_cert_count']} {cert_label} · {detail}", "state": "confirmado", "source": "Certificados"}
    elif ctx["has_unconfirmed_cert"]:
        cert_card = {"label": "Certificados laborales", "value": "Cargado · falta confirmar cifras y página", "state": "pendiente", "source": "Certificados"}
    else:
        cert_card = {"label": "Certificados laborales", "value": "Pendiente cargar y confirmar", "state": "pendiente", "source": "Certificados"}

    patrimonio_card = (
        {"label": "Patrimonio al cierre", "value": "Deudas superan bienes · requiere revisión", "state": "fuera_de_alcance", "source": "Bienes y deudas"}
        if "deudas_superan_bienes" in ctx["boundaries"]
        else {"label": "Patrimonio al cierre", "value": "Bienes y deudas registrados", "state": "confirmado", "source": "Bienes y deudas"}
        if ("assets" in ctx["confirmed"] and "debts" in ctx["confirmed"])
        else {"label": "Patrimonio al cierre", "value": "Bienes ingresados · faltan deudas", "state": "pendiente", "source": "Bienes y deudas"}
        if "assets" in ctx["confirmed"]
        else {"label": "Patrimonio al cierre", "value": "Pendiente ingresar bienes y deudas", "state": "pendiente", "source": "Bienes y deudas"}
    )

    screen_labels = {
        "criterio_identificado": ("Obligación revisada", "Cumple al menos un criterio evaluado", "confirmado"),
        "sin_criterio_identificado": ("Obligación revisada", "Sin criterio cumplido con tus datos", "confirmado"),
        "pendiente": ("Obligación revisada", "Faltan datos para completar revisión", "pendiente"),
    }
    s_label, s_val, s_state = screen_labels[ctx["screening_status"]]
    screen_card = {"label": s_label, "value": s_val, "state": s_state, "source": "Criterios AG " + str(ctx["year"])}

    if ctx["filed"]:
        filing_card = {"label": "Presentación ante la DIAN", "value": "Presentación verificada", "state": "confirmado", "source": "Estado del trámite"}
    elif ctx["has_receipt"]:
        filing_card = {"label": "Presentación ante la DIAN", "value": "Constancia guardada · presentación sin comprobar", "state": "pendiente", "source": "Constancia aportada"}
    else:
        filing_card = {"label": "Presentación ante la DIAN", "value": "Pendiente · no se presenta desde aquí", "state": "pendiente", "source": "Estado del trámite"}

    pool = {"exogena": exogena_card, "certificados": cert_card, "patrimonio": patrimonio_card,
            "obligacion": screen_card, "presentacion": filing_card}
    for key, card in _profile_fact_cards(ctx):
        pool[key] = card
    if ctx["bank_comparable"]:
        pool["banco"] = (
            {"label": "Cruce bancario", "value": "Diferencia frente a Exógena por aclarar", "state": "por_aclarar", "source": "Banco y Exógena"}
            if ctx["bank_diff_nonzero"]
            else {"label": "Cruce bancario", "value": "Certificado coincide con Exógena", "state": "confirmado", "source": "Banco y Exógena"}
        )

    order_map = {
        "exogena": ["exogena", "certificados", "banco", "presentacion"],
        "banco": ["banco", "exogena", "patrimonio", "presentacion"],
        "empleadores": ["certificados", "exogena", "obligacion", "presentacion"],
        "retenciones": ["certificados", "presentacion", "exogena", "obligacion"],
        "obligacion": ["obligacion", "sit_resident", "sit_other", "patrimonio", "certificados"],
        "resultado": ["certificados", "patrimonio", "presentacion", "obligacion"],
        "pendientes": ["certificados", "exogena", "sit_resident", "sit_other", "patrimonio", "presentacion"],
    }
    guidance_overrides = {
        "rut_y_firma": ["presentacion", "obligacion", "certificados"],
        "presentacion_oficial": ["presentacion", "obligacion", "certificados"],
        "soportes_patrimonio": ["patrimonio", "banco", "obligacion", "presentacion"],
        "residencia_por_aclarar": ["sit_resident", "certificados", "obligacion", "presentacion"],
        "perfil_fuera_calculo": ["sit_other", "sit_iva", "certificados", "presentacion"],
        "declarar_y_pagar": ["obligacion", "presentacion", "certificados", "patrimonio"],
        "delegacion_contador": ["certificados", "exogena", "patrimonio", "presentacion"],
    }
    keys = guidance_overrides.get(guidance_id) or order_map.get(topic, ["certificados", "exogena", "obligacion", "presentacion"])
    selected = []
    for key in keys:
        if key in pool:
            selected.append(pool[key])
        if len(selected) == 4:
            break
    for key in ("sit_resident", "sit_other", "sit_iva", "sit_first"):
        if key in pool and pool[key]["state"] in ("por_aclarar", "fuera_de_alcance") and pool[key] not in selected:
            if len(selected) >= 4:
                selected[-1] = pool[key]
            else:
                selected.append(pool[key])
                if len(selected) == 4:
                    break
    return selected[:4]


def case_status_note(ctx):
    """Describe briefly where the user's case stands right now."""
    if ctx["step"] == "revisar":
        confirmed_boundaries = [b for b in ctx["boundaries"] if b != "revisar"]
        if ctx["unknown"] and not confirmed_boundaries:
            return "En tu caso marcaste «No sé» en datos de situación; revisa en tu guía dónde consultarlos y vuelve a completarlas para continuar."
        if ctx["unknown"] and ctx["reason"]:
            return f"En tu caso el cálculo está detenido ({ctx['reason']}) y además marcaste «No sé» en datos que puedes aclarar."
        if ctx["reason"]:
            return f"En tu caso actual el cálculo está detenido para revisión: {ctx['reason']}"
    if ctx["unknown"]:
        return "En tu caso marcaste «No sé» en datos clave de situación; conviene aclararlos antes de concluir."
    if not ctx["has_totals"]:
        return "Todavía faltan certificados laborales por cargar o confirmar para completar la base del caso."
    if ctx["step"] == "resultado" and ctx["has_estimate"]:
        if ctx["has_receipt"] and not ctx["filed"]:
            return "Tu caso ya tiene un cálculo preliminar y una constancia PDF guardada, pero la presentación ante la DIAN sigue como presentación sin comprobar."
        return "Tu caso ya tiene un cálculo preliminar con certificados confirmados, aunque la presentación oficial ante la DIAN sigue pendiente."
    step_notes = {
        "contexto": "Tus certificados laborales básicos están confirmados y falta responder tu situación tributaria.",
        "certificados": "Falta confirmar ingresos brutos o aportes de salud y pensión en tus certificados.",
        "bienes": "Falta ingresar tus bienes y deudas al 31 de diciembre para avanzar con el análisis.",
        "movimientos": "Faltan tus totales de tarjeta, compras o consignaciones para cerrar los criterios de obligación.",
        "sin_criterio": "Con los datos confirmados hasta ahora no se cumple ninguno de los criterios evaluados en el caso.",
    }
    return step_notes.get(ctx["step"], "Tu caso sigue en preparación con los soportes reunidos hasta ahora.")


def _residency_detail(ctx):
    state = ctx["facts"].get("resident")
    return {
        "yes": "En tu caso ya confirmaste residencia fiscal en Colombia.",
        "no": "En tu caso marcaste que no eres residente fiscal, así que el cálculo automático queda detenido para revisión.",
        "unknown": "En tu caso marcaste «No sé» en residencia fiscal; conviene aclarar primero tu permanencia antes de concluir.",
    }.get(state, "En tu caso todavía falta responder la pregunta de residencia fiscal en el paso de situación.")


def _scope_detail(ctx):
    if ctx["profile"] == "other" or ctx["facts"].get("other") == "yes" or ctx["facts"].get("iva") == "yes":
        return "En tu caso ya registraste condiciones fuera del cálculo automático de salarios ordinarios; conserva los certificados confirmados para revisión."
    if ctx["facts"].get("other") == "unknown" or ctx["facts"].get("iva") == "unknown":
        return "En tu caso aún hay respuestas marcadas como «No sé» sobre otros ingresos o IVA; acláralas para saber si el cálculo aplica."
    if ctx["facts"].get("other") == "no" and ctx["facts"].get("iva") == "no":
        return "Hasta ahora confirmaste solo salarios ordinarios sin responsabilidad de IVA; si hubo otros conceptos, actualiza tu respuesta o consúltalos antes de presentar."
    return case_status_note(ctx)


def _patrimonio_detail(ctx):
    if "deudas_superan_bienes" in ctx["boundaries"]:
        return "En tu caso las deudas registradas superan a los bienes, por lo que esta situación requiere revisión aparte."
    if "assets" in ctx["confirmed"] and "debts" in ctx["confirmed"]:
        extra = " Además, hay una diferencia pendiente frente al saldo bancario de Exógena." if ctx["bank_diff_nonzero"] else ""
        return "Ya ingresaste bienes y deudas al 31 de diciembre en tu caso." + extra
    return "En tu caso todavía falta completar tus bienes y deudas al 31 de diciembre con sus soportes de cierre."


def _filing_detail(ctx):
    if ctx["filed"]:
        return "Tu caso registra una presentación verificada ante la DIAN."
    if ctx["has_receipt"]:
        return "Guardaste un PDF de constancia en tu caso, pero figura como presentación sin comprobar y este trámite no se radica desde aquí."
    ready = ("Ya tienes un cálculo preliminar listo para revisar, "
             if ctx["has_estimate"] else "Tu caso sigue en preparación, ")
    return ready + "y la presentación ante la DIAN continúa pendiente."


def _retentions_detail(ctx):
    if ctx["has_totals"]:
        return "Ya confirmaste retenciones en tus certificados laborales; eso reduce tu saldo o impuesto estimado, sin equivaler a haber presentado la declaración."
    return "Falta cargar o confirmar tus certificados laborales para sumar las retenciones verificadas de tu caso."


def _exogena_detail(ctx):
    if ctx["bank_diff_nonzero"]:
        return "En tu caso hay una diferencia entre el saldo bancario del certificado y un dato reportado en la Exógena."
    if ctx["intake_state"] == "disponible":
        return "Ya guardaste el Excel. Busca la fila que quieres comparar con tu soporte."
    if ctx["intake_state"] == "incompatible":
        return "El Excel guardado corresponde a otro caso. Usa el archivo de este titular y año."
    return "Puedes cargar el Excel de este caso desde Mi año."


def compose_concept_answer(entry, ctx, simple=False):
    """Build Isa's plain explanation connected directly to what is confirmed or pending in the case."""
    notes = GUIDANCE_SIMPLE_NOTES if simple else GUIDANCE_CASE_NOTES
    lead = notes.get(entry["id"], entry["summary"])
    connectors = {
        "residencia_por_aclarar": _residency_detail,
        "perfil_fuera_calculo": _scope_detail,
        "soportes_patrimonio": _patrimonio_detail,
        "presentacion_oficial": _filing_detail,
        "rut_y_firma": _filing_detail,
        "declarar_y_pagar": _filing_detail,
        "retenciones_del_ano": _retentions_detail,
        "exogena_reporte_terceros": _exogena_detail,
    }
    connector = connectors.get(entry["id"])
    detail = connector(ctx) if connector else case_status_note(ctx)
    return f"{lead} {detail}".strip()


OVERRIDE_CONCEPT_IDS = frozenset((
    "rut_y_firma", "presentacion_oficial", "soportes_patrimonio",
    "residencia_por_aclarar", "perfil_fuera_calculo", "delegacion_contador", "certificado_laboral",
))


def is_concept_query(question, asked, focus, topic, guidance_match):
    """Distinguish conceptual/DIAN rule questions that should replace generic case templates."""
    if focus or asked or not guidance_match:
        return False
    norm_q = normalize(question)
    if CASE_ONLY_QUERY.search(norm_q):
        return False
    entry, score, lexical = guidance_match
    if topic == "otra" and score >= 3.5:
        return True
    if not lexical or score < 5.0:
        return False
    eid = entry["id"]
    if eid == "exogena_reporte_terceros" and EXOGENA_CORRECTION.search(norm_q):
        return True
    if not CONCEPT_CUE.search(norm_q):
        return False
    if eid in OVERRIDE_CONCEPT_IDS:
        return True
    if eid == "declarar_y_pagar" and re.search(r"\b(?:pagar|pago|saldo a favor|diferencia)\b", norm_q):
        return True
    if eid == "retenciones_del_ano" and re.search(r"\b(?:que es|son las|significa|present|cumpli)\b", norm_q):
        return True
    return False


def is_mutation_attempt(question):
    """Detect prompts asking Isa to confirm supports or submit the tax return via chat."""
    norm_q = normalize(question)
    if re.match(r"^(?:como|cuando|donde|por que|que (?:debo|tengo que|hay que|necesito|reviso|pasa)|debo|necesito|puedo)\b", norm_q):
        return False
    return bool(MUTATION_INTENT.search(norm_q))


def preferred_topic_for_entry(entry, fallback_topic):
    """Pick the closest valid isa topic represented by a knowledge entry."""
    for topic in CONCEPT_TOPIC_PRIORITY:
        if topic in entry["topics"]:
            return topic
    return fallback_topic


def select_followup(ctx, entry):
    """Choose the single most useful follow-up question for missing context or next step."""
    if ctx["facts"].get("resident") == "unknown":
        return "¿Cómo aclaro si soy residente fiscal si estuve fuera de Colombia?"
    if ctx["facts"].get("other") in ("yes", "unknown") or ctx["profile"] == "other":
        return "¿Qué hago si tuve honorarios, pensión o ingresos distintos al salario?"
    if ctx["bank_diff_nonzero"]:
        return "¿Por qué difiere el saldo del certificado bancario frente a la exógena?"
    if entry:
        return entry["followup"]
    if not ctx["has_totals"]:
        return "¿Qué certificados u otros datos me faltan para avanzar?"
    if not ctx["filed"]:
        return "¿Cómo presento oficialmente ante la DIAN si aquí solo preparo el borrador?"
    return None


def has_concept_match(question, year="2025"):
    """Return matched knowledge entry when the question carries clear concept keywords."""
    entries = load_knowledge(year)
    if not entries:
        return None
    norm_q = normalize(question)
    q_tokens = meaningful_tokens(question)
    empty_ctx = {
        "facts": {}, "profile": None, "intake_state": "pendiente",
        "has_totals": False, "pending": [], "boundaries": [],
    }
    best, best_score = None, 0.0
    for entry in entries:
        score, lexical = score_entry(entry, norm_q, q_tokens, "otra", empty_ctx)
        if lexical and score > best_score:
            best, best_score = entry, score
    return best if best and best_score >= 4.0 else None


def model_state(snap, topic, guidance_id=None):
    """Build strictly sanitized state flags (never user text, names, or amounts) for LocalGuide."""
    ctx = case_context(snap)
    return {
        "anio": str(ctx["year"]) if re.fullmatch(r"20\d{2}", str(ctx["year"] or "")) else "desconocido",
        "perfil": ctx["profile"] if ctx["profile"] in ("one", "two", "other") else "pendiente",
        "tiene_totales": ctx["has_totals"],
        "tiene_estimacion": ctx["has_estimate"],
        "confirmados": ctx["confirmed"][:8],
        "pendientes": ctx["pending"][:10],
        "por_aclarar": ctx["unknown"][:4],
        "limites": ctx["boundaries"][:8],
        "tema_inferido": topic,
        "guia_dian": guidance_id,
    }
