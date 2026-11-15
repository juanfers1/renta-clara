"""Owner-only profile and grounded explanations for the guided 2025 worksheet."""
import json
import html
import re
import unicodedata
from decimal import Decimal

from extraction import EMPLOYMENT_KINDS, ISSUER_FIELD
import renta_2025

FORM = "https://www.dian.gov.co/atencionciudadano/formulariosinstructivos/Formularios/2026/Formulario_210_2026.pdf"
DIAN = "https://micrositios.dian.gov.co/renta-personas-naturales-ag-2025/preparese-para-la-declaracion/"
ESTIMATE_LABELS = {"a_favor": "Saldo estimado a favor", "a_pagar": "Saldo estimado por pagar", "sin_saldo": "Saldo estimado de cero"}
ESTIMATE_LINES = {
    "29": "Bienes y saldos al cierre", "30": "Deudas al cierre", "31": "Patrimonio líquido",
    "32": "Ingresos laborales brutos", "33": "Aportes obligatorios de salud y pensión",
    "34": "Ingresos después de los aportes", "36": "Parte exenta de los ingresos laborales",
    "41": "Exenciones y deducciones que aplican", "42": "Base de la renta de trabajo",
    "111": "Base para calcular el impuesto", "129": "Impuesto estimado a cargo",
    "132": "Retenciones del año", "133": "Anticipo estimado del año siguiente",
}
TOPICS = {
    "pendientes": r"que (?:(?:datos|documentos|certificados)(?: u otros datos)? )?(?:me )?falta|que [^?]{0,30}\bme faltan?\b|siguiente paso|por hacer|que sigue|debo subir|necesito adjuntar|falta (?:cargar|subir|confirmar)[\w ]*certificado",
    "obligacion": r"me toca (?:declarar|presentar)|debo (?:declarar|presentar)|tengo que (?:declarar|presentar)|obligaci|tope",
    "empleadores": r"empleador|empresa|trabajo|empleo|sueldo|salari|ingreso|pago laboral",
    "retenciones": r"retenci|\bretuv|descont|descuento",
    "banco": r"banco|cuenta|saldo|diferencia|certificado bancario",
    "exogena": r"exogena|sugerida|excel|terceros",
    "resultado": r"declara|borrador|210|impuesto|pagar|present|firma|saldo a favor|saldo estimado",
}
PAYROLL_DETAILS = {"pagos por salarios", "salarios", "pagos laborales por concepto de salarios"}
ADDITIONAL_DETAILS = {"rendimientos financieros", "rendimientos financieros pagados",
                      "intereses pagados", "auxilio de cesantias", "cesantias",
                      "intereses sobre cesantias", "honorarios", "arrendamientos"}
TOPE_DETAILS = {
    "tope 1 - ingresos": "gross",
    "tope 2 - patrimonio": "assets",
    "tope 3 - consumo tc": "card",
    "tope 4 - movimiento": "deposits",
    "tope 5 - compras": "spend",
}
SIGNAL_DETAILS = {
    "total patrimonio bruto declarado en el ano anterior": "prior_assets",
    "total saldo a favor": "prior_refund",
    # En Exógena (p. ej. Formato 1009 vs. 1008), un tercero reporta sus cuentas por pagar; puede ser acreencia del titular o saldo por verificar, nunca deuda confirmada.
    "cuentas por pagar de clientes": "third_party_payables",
    "monto total de facturacion electronica susceptible de beneficio": "electronic_benefit",
}


def supported(case):
    return case["workflow"] == "exogena" and case["year"] == "2025"


def plain(text):
    return " ".join(unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower().split())


def detail_concept(text):
    return re.sub(r"\s*\(concepto:\s*[0-9]+\)\s*$", "", plain(text))


def _minor_units(raw):
    amount = Decimal(raw)
    if amount == 0 or Decimal("0.01") <= amount <= Decimal("9999999999999999999.99"):
        scaled = amount * 100
        if scaled == scaled.to_integral_value():
            return str(int(scaled))
    return None


def _is_thousand_rounding(reported_cents, cert_cents):
    diff = abs(int(reported_cents) - int(cert_cents))
    return 0 < diff < 100_000 and (int(cert_cents) % 100_000 == 0 or int(reported_cents) % 100_000 == 0)


def exogena_preview(case, report):
    if not report:
        return {"state": "pendiente", "payroll": [], "additional": [], "topes": {}, "signals": {}}
    extracted = report["extracted"]
    if not extracted.get("titular_coincide") or extracted["anio"] != case["year"]:
        return {"state": "incompatible", "payroll": [], "additional": [], "topes": {}, "signals": {}}
    groups, additional, topes, signals, bank_rows = {}, [], {}, {}, 0
    for row in extracted["registros"]:
        concept = detail_concept(row["detalle"])
        if concept in PAYROLL_DETAILS:
            nit = row.get("reportante_nit")
            # Without a NIT, do not merge different rows based on a display name.
            group = groups.setdefault(nit or row["fuente"]["fila"], {
                "nit": nit, "name": row["reportante"] or "Reportante sin nombre", "rows": [],
            })
            group["rows"].append({"value": row["valor"], "cents": _minor_units(row["valor"]), "cell": row["fuente"]["valor"]})
        elif concept in ADDITIONAL_DETAILS and Decimal(row["valor"]) > 0:
            additional.append({"detail": row["detalle"], "cell": row["fuente"]["valor"]})
        elif concept in TOPE_DETAILS:
            minor = _minor_units(row["valor"])
            if minor is not None:
                topes[TOPE_DETAILS[concept]] = minor
        elif concept in SIGNAL_DETAILS:
            minor = _minor_units(row["valor"])
            if minor is not None and int(minor) > 0:
                key = SIGNAL_DETAILS[concept]
                signals[key] = str(int(signals.get(key, 0)) + int(minor))
        elif concept == "saldo cuentas bancarias (titular principal)":
            bank_rows += 1
    return {"state": "disponible", "report_id": report["id"], "payroll": list(groups.values()),
            "additional": additional, "topes": topes, "signals": signals, "bank_rows": bank_rows}


def _payroll_comparison(preview, certificates):
    blockers = []
    rounding_note = None
    wages = {doc["confirmed"][ISSUER_FIELD]["value"]: doc["confirmed"]["wages"]["value"] for doc in certificates}
    for employer in preview["payroll"]:
        nit = employer["nit"]
        if nit not in wages:
            blockers.append("Hay un pago laboral en el Excel que falta cotejar con un certificado del mismo empleador.")
            continue
        rows = employer["rows"]
        if len(rows) != 1 or rows[0]["cents"] is None:
            blockers.append("Los pagos por salarios del Excel y los certificados necesitan una aclaración antes de calcular.")
            continue
        reported_cents, cert_cents = rows[0]["cents"], wages[nit]
        if reported_cents == cert_cents:
            continue
        if _is_thousand_rounding(reported_cents, cert_cents):
            if rounding_note is None:
                rounding_note = {
                    "reported": reported_cents,
                    "certified": cert_cents,
                    "gap": str(abs(int(reported_cents) - int(cert_cents))),
                }
            continue
        blockers.append("Los pagos por salarios del Excel y los certificados necesitan una aclaración antes de calcular.")
    return blockers, rounding_note


def _collect_tax_blockers(preview, certificates, facts, bank):
    if preview["state"] == "incompatible":
        return ["El Excel guardado corresponde a otro titular o año. Reemplázalo por el reporte de este caso."], None
    blockers = []
    for doc in certificates:
        if doc["extracted"].get("otros_conceptos"):
            item = doc["extracted"]["otros_conceptos"][0]
            blockers.append(f"El certificado muestra {item['label'].lower()} en la casilla {item['line']}, página {item['page']}. Este concepto requiere revisión.")
            break
    assets = facts.get("assets")
    if assets is not None and bank["comparable"] and int(assets) < int(bank["bank"]):
        blockers.append("El total de bienes y saldos que ingresaste es menor que el saldo del certificado bancario. Revisa tus bienes y deudas.")
    if preview["additional"]:
        blockers.append("El Excel muestra otros conceptos que pueden cambiar el cálculo. Revisa el reporte antes de continuar.")
    payroll_blockers, rounding_note = _payroll_comparison(preview, certificates)
    blockers.extend(payroll_blockers)
    return blockers, rounding_note


def tax_blockers(preview, certificates, facts, bank):
    return _collect_tax_blockers(preview, certificates, facts, bank)[0]


def project(profile, current, case, report, facts, tax_revision, bank):
    certificates = [current[kind] for kind in EMPLOYMENT_KINDS if kind in current]
    target = {"one": 1, "two": 2}.get(profile)
    used = [current[kind] for kind in EMPLOYMENT_KINDS[:target] if kind in current] if target else []
    totals = None
    issue = None
    if target == 1 and len(certificates) > 1:
        issue = "Hay dos certificados cargados. Revisa cuántas empresas te pagaron durante el año."
    elif target and len(used) == target and all(doc["confirmed"] for doc in used):
        fields = [doc["confirmed"] for doc in used]
        if len({entry[ISSUER_FIELD]["value"] for entry in fields}) != target:
            issue = "Los certificados tienen el mismo NIT. Revisa si cargaste dos veces el certificado de una empresa."
        else:
            totals = {key: str(sum(int(entry[key]["value"]) for entry in fields))
                      for key in ("wages", "withholding")}
    preview = exogena_preview(case, report)
    blockers, rounding_note = _collect_tax_blockers(preview, used, facts, bank) if totals else ([], None)
    if rounding_note:
        preview = {**preview, "rounding_note": rounding_note}
    assessment = renta_2025.project(facts, used, totals, blockers, intake=preview)
    return {"profile": profile, "certificates": certificates, "totals": totals, "issue": issue,
            "intake": preview, "tax_revision": tax_revision, "tax": assessment}


def default_topic(question):
    ascii_text = plain(question)
    if re.search(TOPICS["pendientes"], ascii_text) and re.search(TOPICS["banco"], ascii_text):
        return "banco"
    if re.search(r"saldo (?:a favor|estimado|por pagar)|sale (?:a favor|por pagar)", ascii_text):
        return "resultado"
    for topic in ("pendientes", "obligacion", "retenciones", "exogena", "banco", "empleadores", "resultado"):
        if re.search(TOPICS[topic], ascii_text):
            return topic
    return "otra"


def evidence_stamp(snap):
    guided = snap["annual"]
    return [guided["profile"], [[doc["id"], doc["revision_id"]] for doc in guided["certificates"]],
            guided["tax_revision"], guided["receipt"]["id"] if guided["receipt"] else None]


def employment_sources(guided, key):
    return [{"id": doc["id"], "key": key, "page": doc["confirmed"][key]["page"],
             "label": f"Empleo {EMPLOYMENT_KINDS.index(doc['kind']) + 1}",
             "amount": doc["confirmed"][key]["value"]}
            for doc in guided["certificates"] if doc["confirmed"] and key in doc["confirmed"]]


def exogena_amount_sources(snap, amount):
    """Yield exact value-cell matches from the compatible, current workbook."""
    intake = snap["annual"]["intake"]
    reports = snap.get("exogena_reports") or []
    if intake["state"] != "disponible" or not reports or reports[0]["id"] != intake.get("report_id"):
        return
    report = reports[0]
    for row in report["extracted"]["registros"]:
        if _minor_units(row["valor"]) == amount:
            source = row["fuente"]
            yield {
                "id": report["id"],
                "name": row["reportante"] or "Reportante sin nombre en el Excel",
                "detail": row["detalle"],
                "cell": f"{source['hoja']}!{source['valor']}",
                "amount": amount,
            }


def answer(snap, topic):
    guided = snap["annual"]
    messages = {
        "pendientes": "Tu guía muestra qué falta confirmar en este caso.",
        "obligacion": "La obligación de declarar depende de datos del año, como tus ingresos, bienes o movimientos.",
        "empleadores": "Los certificados de tus empleadores indican los pagos que recibiste durante el año.",
        "retenciones": "La retención es el dinero que te descontaron a título de impuesto de renta. El importe certificado es un dato del borrador.",
        "banco": "El saldo bancario indica cuánto había en la cuenta al cierre del año.",
        "exogena": "El archivo de la DIAN reúne datos que reportaron terceros, como empresas y bancos. Puedes contrastarlos con tus certificados.",
        "resultado": "Tu borrador reúne los importes de salarios y retenciones que confirmaste. Falta completar los demás conceptos y la liquidación.",
        "otra": "Puedo ayudarte con los salarios, retenciones, saldo bancario, reporte de la DIAN y borrador de este caso. Prueba «¿De dónde salen mis retenciones?».",
    }
    response = {"text": messages[topic], "topic": topic, "local_ai": False, "revision": snap["revision"],
                "evidence": evidence_stamp(snap)}
    if topic in ("empleadores", "retenciones"):
        key = "wages" if topic == "empleadores" else "withholding"
        if guided["totals"]:
            response["amount"] = guided["totals"][key]
            response["sources"] = employment_sources(guided, key)
        response["text"] += " Puedes abrir los certificados usados." if guided["totals"] else " Confirma los certificados que faltan para ver la suma."
    if topic == "banco":
        comparison = snap["exogena_comparison"]
        if comparison["comparable"]:
            response["text"] += (" Esto es lo que difiere entre el saldo del Excel y el del certificado. Su causa queda por aclarar."
                                 if int(comparison["difference"]) else " El Excel y el certificado muestran el mismo saldo para esta cuenta.")
            response["amount"] = comparison["difference"]
            response["sources"] = [{"id": comparison["bank_doc_id"], "key": "balance", "page": comparison["bank_page"],
                                    "label": "Certificado bancario"}]
            response["spreadsheet"] = {"id": comparison["report_id"], "cell": f'{comparison["sheet"]}!{comparison["cell"]}'}
        else:
            response["text"] += " " + comparison["reason"]
    if topic == "exogena":
        intake = guided["intake"]
        response["text"] = ("La exógena es el reporte de lo que terceros informaron a la DIAN. "
                            "La declaración sugerida es un borrador con algunas casillas ya llenas. "
                            "Puedes contrastar lo reportado con tus certificados y completar o corregir la sugerida en la DIAN.")
        if intake["state"] == "disponible":
            response["reports"] = [
                {"id": intake["report_id"], "name": employer["name"], "cell": f"Reporte!{row['cell']}", "amount": row["cents"]}
                for employer in intake["payroll"][:6] for row in employer["rows"][:4]
            ]
            response["text"] += (" Estas cifras son salarios reportados por tus empleadores."
                                 if response["reports"] else " Este Excel no tiene filas de salario que podamos identificar.")
        if intake["state"] == "incompatible":
            response["text"] += " El Excel guardado corresponde a otro caso. Usa el reporte de este titular y año."
        response["reference"] = DIAN
    if topic == "obligacion":
        screen = guided["tax"]["screening"]
        criteria = [item["label"] for item in screen["criteria"] if item["met"] is True]
        if screen["status"] == "criterio_identificado":
            response["text"] += " Identificamos este criterio con los datos confirmados: " + criteria[0].lower() + "."
            triggering = next(item for item in screen["criteria"] if item["met"] is True)
            if triggering.get("value") is not None:
                response["amount"] = triggering["value"]
        elif screen["status"] == "sin_criterio_identificado":
            response["text"] += " Con los datos confirmados de este perfil, ninguno de los criterios revisados se cumple."
        elif screen.get("exogena_met"):
            reported = next(item for item in screen["criteria"] if item.get("reported_met") is True)
            response["text"] += (f" Tu Exógena reporta un criterio por encima del tope ({reported['label'].lower()}), "
                                 "por lo que probablemente sí te corresponda declarar (verifícalo con tus extractos).")
            response["amount"] = reported["reported"]
        else:
            response["text"] += " Todavía faltan datos para orientarte en este caso."
        response["reference"] = renta_2025.THRESHOLDS
        response["action"] = "assessment"
    if topic == "pendientes":
        step = guided["tax"]["step"]
        if guided["profile"] == "other":
            response["text"] = "Tu situación requiere revisar otros soportes. Puedes guardar lo que ya reuniste y consultarlo con tu contador."
        elif not guided["profile"]:
            response["text"] = "Empieza con el archivo de la DIAN, si lo tienes, y cuéntanos cuántas empresas te pagaron."
        elif not guided["totals"]:
            response["text"] = guided["issue"] or "Carga y confirma los certificados laborales que te faltan. Encontrarás el siguiente en Mi año."
        else:
            guidance = guided["tax"].get("guidance") or []
            pending_note = (
                "Marcaste «No sé» en datos de situación. En Mi año encontrarás dónde consultar cada uno para volver y completar el flujo."
                if step == "revisar" and guidance and all(item.get("kind") == "por_confirmar" for item in guidance)
                else guided["tax"]["reason"] or "Revisa la evidencia que aún está pendiente."
            )
            response["text"] = {
                "contexto": "Los certificados están listos. Responde las preguntas sobre tu situación para saber qué cálculo aplica.",
                "bienes": "Confirma tus bienes y deudas al 31 de diciembre. Ese dato es distinto del total que moviste por el banco durante el año.",
                "movimientos": "Faltan algunos totales de compras, tarjeta o consignaciones para revisar la obligación de declarar.",
                "resultado": "La estimación está disponible. Puedes revisar su origen y descargar el resumen del caso.",
                "sin_criterio": "Terminaste la revisión de los criterios cubiertos. Puedes guardar el resumen con tus datos.",
            }.get(step, pending_note)
            response["action"] = "assessment"
    if topic == "resultado" and not guided["totals"]:
        response["text"] = "El borrador laboral está por completar. Cuando confirmes los certificados, podrás ver qué importes se incluyeron y de dónde salen."
    elif topic == "resultado" and guided["tax"]["estimate"]:
        labels = {"a_favor": "a favor", "a_pagar": "por pagar", "sin_saldo": "de cero"}
        estimate = guided["tax"]["estimate"]
        response["text"] = "El cálculo preliminar muestra un saldo " + labels[estimate["kind"]] + " antes de sanciones e intereses."
        response["text"] += " El saldo combina el impuesto y el anticipo estimados, y descuenta las retenciones que ya te practicaron."
        response["amount"] = estimate["amount"]
        response["breakdown"] = [
            {"label": ESTIMATE_LINES[line], "amount": estimate["lines"][line]} for line in ("129", "132", "133")
        ]
        response["sources"] = employment_sources(guided, "withholding")
        response["action"] = "assessment"
    elif topic == "resultado" and (guided["tax"].get("draft_guide") or {}).get("status") == "ready":
        draft = guided["tax"]["draft_guide"]
        response["text"] = f"{draft['summary']} En Mi año tienes el borrador base casilla por casilla para ajustarlo directamente en MUISCA."
        response["action"] = "assessment"
    elif topic == "resultado":
        response["text"] = guided["tax"]["reason"] or "La estimación está pendiente. Completa el paso actual de Mi año."
    if topic in ("empleadores", "retenciones", "resultado"):
        response["reference"] = FORM
    return response


def _report_draft_guide(draft, money):
    if not draft:
        return ""
    if draft.get("status") != "ready":
        return f"<p><strong>{html.escape(draft['title'])}:</strong> {html.escape(draft['summary'])}</p>"
    rows = "".join(
        f"<tr><td>{html.escape(item['casilla'])}</td><th scope='row'>{html.escape(item['label'])}</th>"
        f"<td>{html.escape(money(item['value']) if item.get('value') is not None else 'Por definir')}</td>"
        f"<td>{html.escape(item['source'])}</td><td>{html.escape(item['note'])}</td></tr>"
        for item in draft.get("lines") or []
    )
    adjustments = draft.get("adjustments") or []
    adj_html = ""
    if adjustments:
        adj_items = "".join(
            f"<li><strong>Casilla {html.escape(adj['casillas'])} · {html.escape(adj['title'])}</strong>"
            + (f" ({html.escape(money(adj['value']))})" if adj.get("value") is not None else "")
            + f": {html.escape(adj['detail'])}</li>"
            for adj in adjustments
        )
        adj_html = f"<h4>Conceptos adicionales por revisar en MUISCA</h4><ul>{adj_items}</ul>"
    return (
        f"<h3>{html.escape(draft['title'])}</h3>"
        f"<p><strong>{html.escape(draft['summary'])}</strong></p>"
        f"<p><small>{html.escape(draft['disclaimer'])}</small></p>"
        "<table><thead><tr><th>Casilla</th><th>Concepto</th><th>Importe base</th><th>Origen</th><th>Nota</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>{adj_html}"
    )


def report(snap, money, packaged=False):
    year = snap["case"]["year"]
    guided = snap["annual"]
    if not guided or (not packaged and not guided["totals"]):
        raise ValueError("Completa los certificados antes de abrir el resumen laboral.")
    documents = [doc for doc in guided["certificates"] if doc["confirmed"]]
    entries, taxes, reported = [], "", ""
    for key, label, line in (
        ("wages", "Pagos por salarios", "32"), ("gross", "Ingresos laborales brutos", "32"),
        ("health", "Aportes obligatorios de salud", "33"), ("pension", "Aportes obligatorios de pensión", "33"),
        ("withholding", "Retenciones de empleadores", "132"),
    ):
        parts = []
        for index, doc in enumerate(documents, 1):
            field = doc["confirmed"].get(key)
            if not field:
                continue
            page = field["page"]
            source = f"soportes/empleo-{index}.pdf#page={page}" if packaged else f'/api/documents/{doc["id"]}/page/{page}'
            parts.append(f'<li>{html.escape(doc["name"])} · {money(field["value"])} · <a href="{source}">página {page}</a></li>')
        if parts:
            total = guided["totals"].get(key) if guided["totals"] else None
            value = f"{money(total)} · aporte a casilla {line}" if total is not None else f"Origen de datos para casilla {line}"
            entries.append(f'<h2>{label}</h2><p>{value}</p><ul>{"".join(parts)}</ul>')
    tax = guided["tax"]
    estimate = tax["estimate"]
    if estimate:
        lines = "".join(f"<tr><th scope='row'>{label}</th><td>{line}</td><td>{money(estimate['lines'][line])}</td></tr>"
                        for line, label in ESTIMATE_LINES.items())
        taxes = (f'<h2>{ESTIMATE_LABELS[estimate["kind"]]} · {money(estimate["amount"])}</h2>'
                 '<p>Antes de sanciones e intereses. Bienes y deudas fueron informados por el titular. Cifras en pesos antes del redondeo del formulario.</p>'
                 f'<table><thead><tr><th>Concepto</th><th>Casilla</th><th>Importe</th></tr></thead><tbody>{lines}</tbody></table>')
    elif tax["step"] == "sin_criterio":
        taxes = "<h2>Revisión de obligación</h2><p>Los datos confirmados de este perfil quedaron por debajo de los criterios revisados.</p>"
    else:
        screen = tax["screening"]
        reported_hits = [r for r in screen.get("criteria", []) if r.get("reported_met") is True]
        oblig = ""
        if reported_hits:
            hit_rows = "".join(f"<li>{html.escape(r['label'])}: {money(r['reported'])} (tope {money(r['limit'])})</li>" for r in reported_hits)
            oblig = f"<p><strong>Criterio reportado en Exógena:</strong></p><ul>{hit_rows}</ul>"
        items = tax.get("guidance") or []
        steps = ("<ol>" + "".join(
            f"<li><strong>{html.escape(i['title'])}</strong> — {html.escape(i['action'])} "
            f"<small>({html.escape(i['where'])})</small></li>" for i in items
        ) + "</ol>") if items else f"<p>{html.escape(tax['reason'] or 'Faltan datos del caso para completar la revisión y estimar el impuesto.')}</p>"
        draft_html = _report_draft_guide(tax.get("draft_guide"), money)
        taxes = f"<h2>Cómo proceder con tu caso</h2>{oblig}{draft_html}{steps}"
    if guided["intake"]["payroll"]:
        rows = "".join(f'<li>{html.escape(group["name"])} · {", ".join("Reporte!" + html.escape(row["cell"]) for row in group["rows"])}</li>'
                       for group in guided["intake"]["payroll"])
        reported = f'<h2>Pagos laborales que aparecen en la Exógena</h2><p>Datos reportados por terceros.</p><ul>{rows}</ul>'
    bank = snap["exogena_comparison"]
    if bank["comparable"] and int(bank["difference"]):
        reported += (f'<h2>Saldo bancario pendiente de aclarar</h2><p>Hay {money(bank["difference"])} de diferencia entre '
                     f'la Exógena ({html.escape(bank["sheet"])}!{html.escape(bank["cell"])}) y el certificado. '
                     'El cálculo usa el total de bienes y saldos confirmado por el titular.</p>')
    style = ("body{font:16px/1.55 system-ui,sans-serif;color:#183b34;background:#fbfcf8;margin:0}"
             "main{max-width:760px;margin:auto;padding:28px 20px}h1,h2{line-height:1.2}h2{font-size:1.2em;margin-top:28px}"
             "table{border-collapse:collapse;width:100%;font-size:.9em}th,td{padding:7px;text-align:left;border-bottom:1px solid #ced9cc}"
             "a{color:#215644}ul{padding-left:20px}li{margin:5px 0;overflow-wrap:anywhere}@media print{body{background:white}}")
    return (f'<!doctype html><html lang="es-CO"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<style>{style}</style><title>Resumen preliminar · {year}</title></head><body>'
            f'<main><h1>Resumen preliminar para la declaración</h1><p>Año gravable {year} · Declaración sin presentar en Renta Clara</p>'
            f'{taxes}{"".join(entries)}{reported}'
            f'<p><a href="{FORM}">Formulario 210 e instructivo de la DIAN</a> · <a href="{renta_2025.THRESHOLDS}">Criterios de obligación</a></p>'
            '</main></body></html>').encode()
