"""Owner-only profile and grounded explanations for the guided 2025 worksheet."""
import json
import html
import re
import threading
import unicodedata
import urllib.request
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
    "pendientes": r"que (?:me )?falta|siguiente paso|por hacer|que sigue|debo subir|necesito adjuntar",
    "obligacion": r"me toca (?:declarar|presentar)|debo (?:declarar|presentar)|tengo que (?:declarar|presentar)|obligaci|tope",
    "empleadores": r"empleador|empresa|trabajo|empleo|sueldo|salari|ingreso|pago laboral",
    "retenciones": r"retenci|descont",
    "banco": r"banco|cuenta|saldo|diferencia|certificado bancario",
    "exogena": r"exogena|sugerida|excel|terceros",
    "resultado": r"declara|borrador|210|impuesto|pagar|present|firma|saldo a favor|saldo estimado",
}
PAYROLL_DETAILS = {"pagos por salarios", "salarios", "pagos laborales por concepto de salarios"}
ADDITIONAL_DETAILS = {"rendimientos financieros", "rendimientos financieros pagados",
                      "intereses pagados", "auxilio de cesantias", "cesantias",
                      "intereses sobre cesantias", "honorarios", "arrendamientos"}


def supported(case):
    return case["workflow"] == "exogena" and case["year"] == "2025"


def plain(text):
    return " ".join(unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower().split())


def exogena_preview(case, report):
    if not report:
        return {"state": "pendiente", "payroll": [], "additional": []}
    extracted = report["extracted"]
    if not extracted.get("titular_coincide") or extracted["anio"] != case["year"]:
        return {"state": "incompatible", "payroll": [], "additional": []}
    groups, additional, bank_rows = {}, [], 0
    for row in extracted["registros"]:
        concept = plain(row["detalle"])
        if concept in PAYROLL_DETAILS:
            nit = row.get("reportante_nit")
            # Without a NIT, do not merge different rows based on a display name.
            group = groups.setdefault(nit or row["fuente"]["fila"], {
                "nit": nit, "name": row["reportante"] or "Reportante sin nombre", "rows": [],
            })
            amount = Decimal(row["valor"])
            minor = None
            if amount == 0 or Decimal("0.01") <= amount <= Decimal("9999999999999999999.99"):
                scaled = amount * 100
                if scaled == scaled.to_integral_value():
                    minor = str(int(scaled))
            group["rows"].append({"value": row["valor"], "cents": minor, "cell": row["fuente"]["valor"]})
        elif concept in ADDITIONAL_DETAILS and Decimal(row["valor"]) > 0:
            additional.append({"detail": row["detalle"], "cell": row["fuente"]["valor"]})
        elif concept == "saldo cuentas bancarias (titular principal)":
            bank_rows += 1
    return {"state": "disponible", "report_id": report["id"], "payroll": list(groups.values()),
            "additional": additional, "bank_rows": bank_rows}


def tax_blockers(preview, certificates, facts, bank):
    if preview["state"] == "incompatible":
        return ["El Excel guardado corresponde a otro titular o año. Reemplázalo por el reporte de este caso."]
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
    wages = {doc["confirmed"][ISSUER_FIELD]["value"]: doc["confirmed"]["wages"]["value"] for doc in certificates}
    for employer in preview["payroll"]:
        nit = employer["nit"]
        if nit not in wages:
            blockers.append("Hay un pago laboral en el Excel que falta cotejar con un certificado del mismo empleador.")
        elif len(employer["rows"]) != 1 or employer["rows"][0]["cents"] != wages[nit]:
            blockers.append("Los pagos por salarios del Excel y los certificados necesitan una aclaración antes de calcular.")
    return blockers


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
    blockers = tax_blockers(preview, used, facts, bank) if totals else []
    assessment = renta_2025.project(facts, used, totals, blockers)
    return {"profile": profile, "certificates": certificates, "totals": totals, "issue": issue,
            "intake": preview, "tax_revision": tax_revision, "tax": assessment}


def default_topic(question):
    ascii_text = plain(question)
    if re.search(TOPICS["pendientes"], ascii_text) and re.search(TOPICS["banco"], ascii_text):
        return "banco"
    if re.search(r"saldo (?:a favor|estimado|por pagar)", ascii_text):
        return "resultado"
    for topic in ("pendientes", "obligacion", "retenciones", "exogena", "banco", "empleadores", "resultado"):
        if re.search(TOPICS[topic], ascii_text):
            return topic
    return "otra"


class LocalGuide:
    """The model selects a topic; only app code supplies amounts and source links."""

    def __init__(self, port):
        if not 1 <= port <= 65535:
            raise ValueError("Puerto de IA local no válido.")
        self.endpoint = f"http://127.0.0.1:{port}/v1/chat/completions"
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        self.slots = threading.BoundedSemaphore(1)

    def topic(self, question):
        if not self.slots.acquire(blocking=False):
            return None
        try:
            body = {
                "model": "renta-clara-qwen", "temperature": 0, "max_tokens": 30,
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [
                    {"role": "system", "content": "Clasifica: pendientes (siguiente paso), obligacion (si debe declarar), empleadores (sueldos), retenciones (descuentos a título de renta), banco (saldo de cuenta), exogena (reporte de terceros), resultado (cálculo o presentación), otra (ninguno). Responde con el objeto JSON pedido."},
                    {"role": "user", "content": question},
                ],
                "response_format": {"type": "json_schema", "json_schema": {"name": "tema", "schema": {
                    "type": "object", "properties": {"tema": {"enum": [*TOPICS, "otra"]}},
                    "required": ["tema"], "additionalProperties": False,
                }}},
            }
            req = urllib.request.Request(self.endpoint, json.dumps(body).encode(), {"Content-Type": "application/json"})
            with self.opener.open(req, timeout=12) as response:
                result = json.loads(response.read(32769))
            topic = json.loads(result["choices"][0]["message"]["content"])["tema"]
            return topic if topic in (*TOPICS, "otra") else None
        except (OSError, ValueError, LookupError, TypeError, AttributeError):
            return None
        finally:
            self.slots.release()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def answer(snap, topic, used_model):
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
    response = {"text": messages[topic], "topic": topic, "local_ai": used_model, "revision": snap["revision"],
                "evidence": [guided["profile"], [[doc["id"], doc["revision_id"]] for doc in guided["certificates"]],
                             guided["tax_revision"], guided["receipt"]["id"] if guided["receipt"] else None]}
    if topic in ("empleadores", "retenciones"):
        key = "wages" if topic == "empleadores" else "withholding"
        if guided["totals"]:
            response["amount"] = guided["totals"][key]
            response["sources"] = [{"id": doc["id"], "key": key, "page": doc["confirmed"][key]["page"]}
                                   for doc in guided["certificates"]]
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
        response["text"] += (" Ya cargaste el reporte de este caso." if snap["exogena_reports"]
                             else " Puedes cargar el Excel en Soportes cuando lo tengas.")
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
        else:
            response["text"] += " Todavía faltan datos para orientarte en este caso."
        response["reference"] = renta_2025.THRESHOLDS
        response["action"] = "assessment"
    if topic == "pendientes":
        step = guided["tax"]["step"]
        if not guided["profile"]:
            response["text"] = "Empieza con el archivo de la DIAN, si lo tienes, y cuéntanos cuántas empresas te pagaron."
        elif not guided["totals"]:
            response["text"] = guided["issue"] or "Carga y confirma los certificados laborales que te faltan. Encontrarás el siguiente en Mi año."
        else:
            response["text"] = {
                "contexto": "Los certificados están listos. Responde las preguntas sobre tu situación para saber qué cálculo aplica.",
                "bienes": "Confirma tus bienes y deudas al 31 de diciembre. Ese dato es distinto del total que moviste por el banco durante el año.",
                "movimientos": "Faltan algunos totales de compras, tarjeta o consignaciones para revisar la obligación de declarar.",
                "resultado": "La estimación está disponible. Puedes revisar su origen y descargar el resumen del caso.",
                "sin_criterio": "Terminaste la revisión de los criterios cubiertos. Puedes guardar el resumen con tus datos.",
            }.get(step, guided["tax"]["reason"] or "Revisa la evidencia que aún está pendiente.")
            response["action"] = "assessment"
    if topic == "resultado" and not guided["totals"]:
        response["text"] = "El borrador laboral está por completar. Cuando confirmes los certificados, podrás ver qué importes se incluyeron y de dónde salen."
    elif topic == "resultado" and guided["tax"]["estimate"]:
        labels = {"a_favor": "a favor", "a_pagar": "por pagar", "sin_saldo": "de cero"}
        estimate = guided["tax"]["estimate"]
        response["text"] = "El cálculo preliminar muestra un saldo " + labels[estimate["kind"]] + " antes de sanciones e intereses."
        response["text"] += " El saldo combina el impuesto y el anticipo estimados, y descuenta las retenciones que ya te practicaron."
        response["amount"] = estimate["amount"]
        response["action"] = "assessment"
    if topic in ("empleadores", "retenciones", "resultado"):
        response["reference"] = FORM
    return response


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
        reason = tax["reason"] or "Faltan datos del caso para completar la revisión y estimar el impuesto."
        taxes = f"<h2>Qué queda por resolver</h2><p>{html.escape(reason)}</p>"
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
