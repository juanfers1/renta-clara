"""Local, bounded PDF worker. Never treats document text as instructions."""
import json
import re
import sys
from decimal import Decimal, InvalidOperation

LABELS = {
    "identity": "Identificación", "year": "Año gravable", "account": "Cuenta",
    "currency": "Moneda", "date": "Fecha de corte", "ownership": "Titularidad",
    "concept": "Concepto", "balance": "Saldo de la cuenta",
}
ISSUER_FIELD = "issuer_nit"
ISSUER_LABEL = "NIT emisor"
EMPLOYMENT_KINDS = ("employment_first", "employment_second")
FILING_RECEIPT = "filing_receipt"
ANNUAL_PRIVATE_KINDS = (*EMPLOYMENT_KINDS, FILING_RECEIPT)
EXTRACTION_SCHEMA = 2
EMPLOYMENT_SCHEMA = 3
EMPLOYMENT_LABELS = {
    "identity": "Identificación", "year": "Año gravable", ISSUER_FIELD: ISSUER_LABEL,
    "wages": "Pagos por salarios", "withholding": "Valor de la retención en la fuente por rentas de trabajo y pensiones",
}
EMPLOYMENT_TAX_LABELS = {
    "gross": "Total de ingresos brutos",
    "health": "Aportes obligatorios por salud a cargo del trabajador",
    "pension": "Aportes obligatorios a fondos de pensiones y solidaridad pensional a cargo del trabajador",
}
EMPLOYMENT_FORM_ROWS = {
    "wages": ("36", ("Pagos por salarios",)),
    "gross": ("52", ("Total de ingresos brutos (Sume 36 a 51)", "Total de ingresos brutos")),
    "health": ("53", (EMPLOYMENT_TAX_LABELS["health"], "Aportes obligatorios por salud")),
    "pension": ("54", (EMPLOYMENT_TAX_LABELS["pension"], "Aportes obligatorios a pensión")),
    "withholding": ("60", ("Valor de la retención en la fuente por ingresos laborales y de pensiones",
                           EMPLOYMENT_LABELS["withholding"])),
}
EMPLOYMENT_SCOPE_ROWS = {
    "47": ("Auxilio de cesantía o intereses efectivamente pagados al empleado",
           "Auxilio de cesantía e intereses efectivamente pagados al empleado"),
    "48": "Auxilio de cesantía reconocido a trabajadores del régimen tradicional del CST, contenido en el Capítulo VII, Título VIII Parte Primera",
    "49": "Auxilio de cesantía consignado al fondo de cesantías",
    "50": "Pensiones de jubilación, vejez o invalidez",
    "55": "Cotizaciones voluntarias al régimen de ahorro individual con solidaridad - RAIS",
    "56": "Aportes voluntarios a fondos de pensiones",
    "57": "Aportes a cuentas AFC",
    "58": "Aportes a cuentas AVC",
}


class ExtractionError(ValueError):
    """A safe validation message intended for display to the user."""


def cents(value):
    """Normalize a COP amount in Colombian or unambiguous Anglo bank notation to stringified cents."""
    value = str(value).strip().replace("$", "").replace("COP", "").replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+\.\d{1,2}", value):
        canonical = value.replace(",", "")
    elif re.fullmatch(r"(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?", value):
        canonical = value.replace(".", "").replace(",", ".")
    else:
        raise ValueError("Usa formato colombiano: 42.850.000,00; no separadores ambiguos.")
    try:
        number = Decimal(canonical) * 100
        if number > Decimal("999999999999999999999"):
            raise ValueError("Importe fuera del alcance.")
        return str(int(number))
    except InvalidOperation:
        raise ValueError("Importe no válido.")


def normalize(key, value):
    value = str(value).strip()
    if len(value) > 120:
        raise ValueError("Campo demasiado largo.")
    if key in ("balance", "wages", "withholding") or key in EMPLOYMENT_TAX_LABELS:
        return cents(value)
    if key in ("identity", "account"):
        if key == "identity" and re.fullmatch(r"\d{1,3}(?:\.\d{3})+", value):
            value = value.replace(".", "")
        if not re.fullmatch(r"\d{5,20}", value):
            raise ValueError("Usa una identificación o cuenta completa válida.")
    elif key == ISSUER_FIELD:
        match = re.fullmatch(r"([0-9]{5,15}|[0-9]{1,3}(?:\.[0-9]{3}){1,4})(?:\s*-\s*[0-9])?", value)
        if not match or not 5 <= len(match[1].replace(".", "")) <= 15:
            raise ValueError("Indica el NIT del emisor con su número base. El dígito de verificación es opcional si está separado por guion.")
        return match[1].replace(".", "")
    elif key == "year":
        if not re.fullmatch(r"20\d{2}", value):
            raise ValueError("Año no válido.")
    elif key == "date":
        import datetime
        try:
            datetime.date.fromisoformat(value)
        except ValueError:
            raise ValueError("Fecha de corte: AAAA-MM-DD.")
    elif key == "currency":
        if value != "COP":
            raise ValueError("Este corte solo admite COP.")
    elif key == "ownership":
        if value not in ("100%", "50%", "25%"):
            raise ValueError("Titularidad admitida: 100%, 50% o 25%. Solo 100% es comparable en este corte.")
    elif key == "concept":
        if value not in ("saldo_cuenta", "patrimonio_total", "otro"):
            raise ValueError("Concepto no admitido.")
    elif key not in LABELS:
        raise ValueError("Campo no admitido.")
    return value


# Casillas del Formulario 210 (DIAN Res. 000044 de 2024 / Res. Única 000227 de 2025, arts. 1.2.2.12–1.2.2.13; instructivo 2026).
# Las coordenadas (y_top, x1_anchor) corresponden al formato Carta estándar MUISCA (612x792 pt).
F210_CELLS = {
    "29": ("assets", 192.2, 252.0),
    "30": ("debts", 192.2, 411.0),
    "31": ("net_worth", 192.2, 590.0),
    "32": ("gross", 216.2, 230.0),
    "43": ("honorarios", 216.2, 350.0),
    "58": ("capital", 216.2, 470.0),
    "74": ("non_labor", 216.2, 590.0),
    "33": ("contributions", 240.2, 230.0),
    "77": ("non_labor_costs", 252.2, 590.0),
    "129": ("tax", 576.2, 590.0),
    "131": ("prior_refund", 600.2, 590.0),
    "132": ("withholding", 612.2, 590.0),
    "133": ("advance", 624.2, 590.0),
    "136": ("balance_due", 648.2, 451.0),
    "137": ("balance_favor", 648.2, 590.0),
}


def _validate_safe_pdf(path):
    """Reject encrypted, oversized, and active-content PDFs before parsing."""
    from pypdf import PdfReader

    reader = PdfReader(path, strict=True)
    if reader.is_encrypted:
        raise ExtractionError("PDF cifrado o con restricciones: este prototipo no puede procesarlo. Si tienes autorización, usa una copia sin protección.")
    if not 1 <= len(reader.pages) <= 20:
        raise ExtractionError("El límite es de 20 páginas.")
    # Narrow upload scope; not an antimalware certification.
    forbidden = {"/JS", "/JavaScript", "/OpenAction", "/AA", "/EmbeddedFiles", "/Launch", "/URI", "/SubmitForm", "/GoToR", "/GoToE", "/RichMedia", "/XFA"}
    visited = set()

    def _safe_open_action(value):
        if hasattr(value, "get_object"):
            value = value.get_object()
        return isinstance(value, (list, tuple))

    def active(obj, depth=0):
        if hasattr(obj, "get_object"):
            obj = obj.get_object()
        if not isinstance(obj, (dict, list, tuple)):
            return False
        marker = id(obj)
        if marker in visited:
            return False
        if depth > 64 or len(visited) >= 20000:
            raise ExtractionError("PDF demasiado complejo para inspeccionar sus acciones. Usa otra copia.")
        visited.add(marker)
        if isinstance(obj, dict):
            if str(obj.get("/S", "")) in forbidden:
                return True
            for key, value in obj.items():
                if key in forbidden and not (key == "/OpenAction" and _safe_open_action(value)):
                    return True
            return any(active(v, depth + 1) for v in obj.values())
        if isinstance(obj, (list, tuple)):
            return any(active(v, depth + 1) for v in obj)
        return False

    if active(reader.trailer["/Root"]):
        raise ExtractionError("PDF con acciones o adjuntos no admitidos.")
    return reader


def _muisca_cell_cents(token):
    token = token.strip()
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", token) or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", token) or re.fullmatch(r"\d{1,12}", token):
        return str(int(re.sub(r"[,.]", "", token)) * 100)
    return None


def extract_f210_preliminar(path):
    """Statelessly read standard DIAN Formulario 210 (612x792 MUISCA) casillas without guessing unfamiliar layouts."""
    import pdfplumber

    _validate_safe_pdf(path)
    with pdfplumber.open(path) as pdf:
        page = pdf.pages[0]
        try:
            if page.width > 2000 or page.height > 2000:
                raise ExtractionError("Dimensiones de página fuera del alcance.")
            text = page.extract_text() or ""
            if len(text) > 30000:
                raise ExtractionError("PDF demasiado complejo para inspeccionar.")
            if abs(page.width - 612) > 2 or abs(page.height - 792) > 2:
                return {"state": "requiere_manual", "values": {}, "casillas": {},
                        "notice": "El PDF no tiene el formato estándar Carta MUISCA (612×792) del Formulario 210. Escribe las cifras a mano."}
            words = page.extract_words() or []
        finally:
            page.close()

    def _band_digits(top_min, top_max, x0_min, x0_max):
        tokens = sorted((w for w in words if top_min <= w["top"] <= top_max and x0_min <= w["x0"] <= x0_max and re.fullmatch(r"\d+", w["text"])), key=lambda w: w["x0"])
        return "".join(w["text"] for w in tokens)

    is_muisca = any(w["text"] == "PRIVADA" and 25 <= w["top"] <= 48 for w in words) or (
        "espacio reservado para la dian" in text.lower() or "impuesto de ganancias ocasionales" in text.lower()
    )
    if not is_muisca:
        return {"state": "requiere_manual", "values": {}, "casillas": {},
                "notice": "No confirmamos el encabezado MUISCA del Formulario 210 en este PDF. Escribe las cifras a mano."}

    casillas = {}
    values = {}
    for casilla, (key, y_top, x1_anchor) in F210_CELLS.items():
        candidates = [
            w for w in words
            if abs(w["top"] - y_top) <= 4.5 and (x1_anchor - 75) <= w["x1"] <= (x1_anchor + 8)
            and _muisca_cell_cents(w["text"]) is not None
        ]
        if len(candidates) == 1:
            amount = _muisca_cell_cents(candidates[0]["text"])
            casillas[casilla] = amount
            if key not in ("net_worth", "honorarios", "capital", "tax", "advance", "balance_due", "balance_favor"):
                values[key] = amount

    due, favor = casillas.get("136"), casillas.get("137")
    if due is not None and favor is not None:
        if int(favor) > 0 and int(due) == 0:
            values["balance_kind"], values["balance"] = "a_favor", favor
        else:
            values["balance_kind"], values["balance"] = "a_pagar", due

    if sum(k in values for k in ("gross", "withholding", "balance")) < 2:
        return {"state": "requiere_manual", "values": {}, "casillas": {},
                "notice": "No pudimos ubicar con certeza las casillas del Formulario 210 en esta copia. Escribe las cifras a mano."}

    year_raw = _band_digits(55, 73, 60, 114)
    form_candidates = [w["text"] for w in words if 65 <= w["top"] <= 83 and 450 <= w["x0"] <= 585 and re.fullmatch(r"\d{10,18}", w["text"])]
    identity_raw = _band_digits(162, 179, 80, 194)
    return {
        "state": "datos_extraidos",
        "anio": year_raw if re.fullmatch(r"20\d{2}", year_raw) else None,
        "formulario": form_candidates[0] if len(form_candidates) == 1 else None,
        "identificacion": identity_raw if re.fullmatch(r"\d{5,15}", identity_raw) else None,
        "casillas": casillas,
        "values": values,
        "notice": "Cifras leídas del PDF del Formulario 210 en memoria (no se guardaron en el caso).",
    }


def _record_match(fields, key, raw, page_number, bbox):
    try:
        normalized = normalize(key, raw)
    except ValueError:
        normalized = None
    fields[key].append({
        "raw": raw,
        "value": normalized,
        "page": page_number,
        "bbox": [round(float(v), 2) for v in bbox],
        "method": "texto_pdf",
    })


def _record_scope(scope, number, raw, page_number):
    label = EMPLOYMENT_SCOPE_ROWS[number]
    canonical = label[0] if isinstance(label, tuple) else label
    try:
        if int(cents(raw)) > 0:
            scope.setdefault(number, {"line": number, "label": canonical, "page": page_number})
    except ValueError:
        return


def _merge_bbox(words):
    return [
        min(w["x0"] for w in words),
        min(w["top"] for w in words),
        max(w["x1"] for w in words),
        max(w["bottom"] for w in words),
    ]


def _extract_f220_sap(page, text, fields, scope):
    """Extract positional DIAN Form 220 values exported without printed field labels (e.g. SAP)."""
    if abs(page.width - 612) > 6 or abs(page.height - 792) > 6:
        return
    if "decreto reglamentario 836 de 1991" not in text.lower():
        return
    words = page.extract_words() or []
    footer_top = min((w["top"] for w in words if w["text"].lower() == "decreto"), default=510)
    money_re = re.compile(r"^(?:\d{1,3}(?:\.\d{3})*,\d{2}|\d{1,3}(?:,\d{3})*\.\d{2})$")
    amounts = sorted(
        (w for w in words if w["x1"] >= 500 and 150 <= w["top"] < footer_top and money_re.fullmatch(w["text"])),
        key=lambda w: w["top"],
    )
    if len(amounts) != 25:
        return
    block1, block2 = amounts[:17], amounts[17:]
    if any(not 9.0 <= (b["top"] - a["top"]) <= 16.0 for a, b in zip(block1, block1[1:])):
        return
    if not 16.5 <= (block2[0]["top"] - block1[-1]["top"]) <= 32.0:
        return
    if any(not 9.0 <= (b["top"] - a["top"]) <= 16.0 for a, b in zip(block2, block2[1:])):
        return
    try:
        c1 = [int(cents(w["text"])) for w in block1]
    except ValueError:
        return
    if sum(c1[:16]) != c1[16]:
        return

    years = [w for w in words if w["top"] <= 50 and 250 <= w["x0"] <= 400 and re.fullmatch(r"20\d{2}", w["text"])]
    if len(years) == 1:
        _record_match(fields, "year", years[0]["text"], page.page_number, _merge_bbox(years))

    nit_tokens = [
        w for w in words
        if 68 <= w["top"] <= 105 and 15 <= w["x0"] <= 160 and re.fullmatch(r"\d+", w["text"])
    ]
    if nit_tokens and (max(w["top"] for w in nit_tokens) - min(w["top"] for w in nit_tokens)) <= 3.0:
        nit_tokens.sort(key=lambda w: w["x0"])
        if 5 <= len(nit_tokens) <= 15 and all(len(w["text"]) == 1 for w in nit_tokens) and all(
            0 < (b["x0"] - a["x0"]) <= 24 for a, b in zip(nit_tokens, nit_tokens[1:])
        ):
            nit_raw = "".join(w["text"] for w in nit_tokens)
            avg_top = sum(w["top"] for w in nit_tokens) / len(nit_tokens)
            dv = [w for w in words if abs(w["top"] - avg_top) <= 3.0 and 162 <= w["x0"] <= 210 and re.fullmatch(r"\d", w["text"])]
            if len(dv) <= 1:
                bbox = _merge_bbox(nit_tokens + dv[:1])
                _record_match(fields, ISSUER_FIELD, f"{nit_raw}-{dv[0]['text']}" if len(dv) == 1 else nit_raw, page.page_number, bbox)
        elif len(nit_tokens) == 1 and 5 <= len(nit_tokens[0]["text"]) <= 15:
            avg_top = nit_tokens[0]["top"]
            dv = [w for w in words if abs(w["top"] - avg_top) <= 3.0 and 162 <= w["x0"] <= 210 and re.fullmatch(r"\d", w["text"])]
            if len(dv) <= 1:
                bbox = _merge_bbox(nit_tokens + dv[:1])
                _record_match(fields, ISSUER_FIELD, f"{nit_tokens[0]['text']}-{dv[0]['text']}" if len(dv) == 1 else nit_tokens[0]["text"], page.page_number, bbox)

    id_words = [
        w for w in words
        if 110 <= w["top"] <= 142 and 52 <= w["x0"] <= 170
        and (re.fullmatch(r"\d{5,15}", w["text"]) or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", w["text"]))
    ]
    if len(id_words) == 1:
        _record_match(fields, "identity", id_words[0]["text"], page.page_number, _merge_bbox(id_words))

    for key, token in (
        ("wages", block1[0]),
        ("gross", block1[16]),
        ("health", block2[0]),
        ("pension", block2[1]),
        ("withholding", block2[7]),
    ):
        _record_match(fields, key, token["text"], page.page_number, _merge_bbox([token]))

    for idx, number in ((11, "47"), (12, "48"), (13, "49"), (14, "50")):
        _record_scope(scope, number, block1[idx]["text"], page.page_number)
    for idx, number in ((2, "55"), (3, "56"), (4, "57"), (5, "58")):
        _record_scope(scope, number, block2[idx]["text"], page.page_number)


def _find_word_pair(words, first, second, top_min=0, top_max=2000, max_gap=20):
    pairs = []
    for i, a in enumerate(words):
        if a["text"].lower() == first and top_min <= a["top"] <= top_max:
            for b in words[i + 1:]:
                if abs(b["top"] - a["top"]) <= 4 and 0 < (b["x0"] - a["x1"]) <= max_gap and b["text"].lower() == second:
                    pairs.append((a, b))
                    break
    return pairs


def _extract_bank_annual_certificate(page, words, text_lower, fields):
    """Extract explicitly labeled savings balance and taxpayer metadata from annual bank tax certificates."""
    required_anchors = (
        "certificado anual de retención",
        "información adicional",
        "año gravable",
        "número de identificación",
        "saldo disponible a diciembre 31",
    )
    if not all(anchor in text_lower for anchor in required_anchors):
        return
    amount_re = re.compile(r"^\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{1,2})?$")

    year_val = None
    for a, b in _find_word_pair(words, "año", "gravable", top_max=200):
        candidates = [
            w for w in words
            if (a["top"] + 8) <= w["top"] <= (a["top"] + 50)
            and (a["x0"] - 30) <= w["x0"] <= (b["x1"] + 30)
            and re.fullmatch(r"20\d{2}", w["text"])
        ]
        if len(candidates) == 1:
            year_val = candidates[0]["text"]
            _record_match(fields, "year", year_val, page.page_number, _merge_bbox(candidates))
            break

    client_markers = ("cliente", "titular", "contribuyente", "sujeto", "retenido", "beneficiario", "identificación", "identificacion", "cédula", "cedula")
    agente = _find_word_pair(words, "agente", "retenedor", top_max=260)
    if len(agente) == 1:
        ag_left, ag_right = agente[0]
        ag_top = ag_left["top"]
        nit_hdrs = [w for w in words if abs(w["top"] - ag_top) <= 4 and w["x0"] > ag_right["x1"] and w["text"].upper() == "NIT"]
        dv_hdrs = [w for w in words if abs(w["top"] - ag_top) <= 4 and w["x0"] > ag_right["x1"] and w["text"].upper().replace(".", "") == "DV"]
        if len(nit_hdrs) == 1:
            nh = nit_hdrs[0]
            between_hdr = " ".join(
                w["text"].lower() for w in words
                if abs(w["top"] - ag_top) <= 4 and ag_right["x1"] < w["x0"] < nh["x0"]
            )
            if not any(marker in between_hdr for marker in client_markers):
                vals = [w for w in words if (nh["top"] + 8) <= w["top"] <= (nh["top"] + 35) and (nh["x0"] - 40) <= w["x0"] <= (nh["x1"] + 40) and re.fullmatch(r"\d{5,15}", w["text"])]
                if len(vals) == 1:
                    row_ctx = " ".join(
                        w["text"].lower() for w in words
                        if abs(w["top"] - vals[0]["top"]) <= 4 and w["x0"] < vals[0]["x0"]
                    )
                    if not any(marker in row_ctx for marker in client_markers):
                        dv = [w for w in words if len(dv_hdrs) == 1 and abs(w["top"] - vals[0]["top"]) <= 4 and (dv_hdrs[0]["x0"] - 20) <= w["x0"] <= (dv_hdrs[0]["x1"] + 20) and re.fullmatch(r"\d", w["text"])]
                        raw = f"{vals[0]['text']}-{dv[0]['text']}" if len(dv) == 1 else vals[0]["text"]
                        _record_match(fields, ISSUER_FIELD, raw, page.page_number, _merge_bbox(vals + dv[:1]))

    for i, a in enumerate(words):
        if a["text"].lower() == "número" and a["top"] <= 360 and i + 2 < len(words):
            b, c = words[i + 1], words[i + 2]
            if b["text"].lower() == "de" and c["text"].lower() == "identificación" and abs(c["top"] - a["top"]) <= 4:
                ids = [
                    w for w in words
                    if (a["top"] + 8) <= w["top"] <= (a["top"] + 35)
                    and (a["x0"] - 35) <= w["x0"] <= (c["x1"] + 30)
                    and (re.fullmatch(r"\d{5,15}", w["text"]) or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", w["text"]))
                ]
                if len(ids) == 1:
                    _record_match(fields, "identity", ids[0]["text"], page.page_number, _merge_bbox(ids))
                    break

    page_identities = {item["value"] for item in fields["identity"] if item["page"] == page.page_number and item["value"] is not None}
    if page_identities:
        fields[ISSUER_FIELD] = [
            item for item in fields[ISSUER_FIELD]
            if not (item["page"] == page.page_number and item["value"] in page_identities)
        ]

    dec31 = _find_word_pair(words, "diciembre", "31", top_min=260, top_max=450)
    if year_val and len(dec31) == 1:
        _record_match(fields, "date", f"{year_val}-12-31", page.page_number, _merge_bbox([dec31[0][0], dec31[0][1]]))
        cutoff_top = dec31[0][0]["top"]
        for a, b in _find_word_pair(words, "saldo", "cuenta", top_min=int(cutoff_top), top_max=int(cutoff_top + 60)):
            row_words = [w for w in words if abs(w["top"] - a["top"]) <= 4 and w["x0"] >= a["x0"]]
            row_text = " ".join(w["text"].lower() for w in row_words)
            if "ahorros" not in row_text:
                continue
            money = [w for w in row_words if w["x0"] > b["x1"] and amount_re.fullmatch(w["text"])]
            if len(money) == 1:
                _record_match(fields, "balance", money[0]["text"], page.page_number, _merge_bbox(money))


def _extract_bank_savings_extracto(page, words, text_lower, fields):
    """Extract cutoff date, account number and RESUMEN/SALDO ACTUAL from savings statements."""
    if not all(anchor in text_lower for anchor in ("estado de cuenta", "cuenta de ahorros", "resumen", "saldo actual", "desde:", "hasta:", "número")):
        return
    amount_re = re.compile(r"^\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{1,2})?$")

    for i, a in enumerate(words):
        if a["text"].upper() == "HASTA:" and a["top"] <= 200 and i + 1 < len(words):
            dt = words[i + 1]
            m = re.fullmatch(r"(20\d{2})[/-](\d{2})[/-](\d{2})", dt["text"])
            if abs(dt["top"] - a["top"]) <= 4 and m:
                bbox = _merge_bbox([dt])
                _record_match(fields, "date", f"{m[1]}-{m[2]}-{m[3]}", page.page_number, bbox)
                _record_match(fields, "year", m[1], page.page_number, bbox)
                break

    cta = _find_word_pair(words, "cuenta", "de", top_max=200)
    if cta:
        cta_top = cta[0][0]["top"]
        for num in words:
            if num["text"].upper() == "NÚMERO" and abs(num["top"] - cta_top) <= 35:
                accts = [w for w in words if abs(w["top"] - num["top"]) <= 4 and w["x0"] > num["x1"] and re.fullmatch(r"\d{5,20}", w["text"])]
                if len(accts) == 1:
                    _record_match(fields, "account", accts[0]["text"], page.page_number, _merge_bbox(accts))
                    break

    resumen = [w for w in words if w["text"].upper() == "RESUMEN" and 200 <= w["top"] <= 420]
    if len(resumen) == 1:
        res_top = resumen[0]["top"]
        for sa_a, sa_b in _find_word_pair(words, "saldo", "actual", top_min=int(res_top), top_max=int(res_top + 110)):
            same_row = sorted((w for w in words if abs(w["top"] - sa_a["top"]) <= 4 and w["x0"] > sa_b["x1"]), key=lambda w: w["x0"])
            next_label = next((w["x0"] for w in same_row if re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{2,}", w["text"])), sa_a["x0"] + 275)
            money = [w for w in same_row if w["x0"] < next_label and amount_re.fullmatch(w["text"])]
            if len(money) == 1:
                _record_match(fields, "balance", money[0]["text"], page.page_number, _merge_bbox(money))


def extract(path, image_dir, employment=False, render_only=False):
    import pdfplumber
    _validate_safe_pdf(path)
    labels = {} if render_only else ({**EMPLOYMENT_LABELS, **EMPLOYMENT_TAX_LABELS} if employment else {**LABELS, ISSUER_FIELD: ISSUER_LABEL})
    fields = {key: [] for key in labels}
    pages = []
    scope = {}
    text_count = 0
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            if page.width > 2000 or page.height > 2000:
                raise ExtractionError("Dimensiones de página fuera del alcance.")
            text = page.extract_text() or ""
            text_count += len(text)
            if len(text) > 30000 or text_count > 200000:
                raise ExtractionError("PDF demasiado complejo para este corte. Usa un anexo acotado a la cuenta.")
            pages.append({"width": page.width, "height": page.height})
            page_matches = 0
            if employment:
                for number, label in EMPLOYMENT_SCOPE_ROWS.items():
                    variants = label if isinstance(label, tuple) else (label,)
                    heading = "(?:" + "|".join(re.escape(item) for item in variants) + ")"
                    pattern = r"(?im)^" + heading + r"(?:[ \t]*:[ \t]*|[ \t]+" + number + r"[ \t]+)(\$?[ \t]*[0-9][0-9.,]*)[ \t]*$"
                    for item in page.search(pattern, regex=True) or []:
                        _record_scope(scope, number, item["groups"][0], page.page_number)
            for key, label in labels.items():
                # Horizontal whitespace only: a blank label must never consume a value
                # from the next line or silently attach it to the wrong field.
                if employment and key in EMPLOYMENT_FORM_ROWS:
                    number, variants = EMPLOYMENT_FORM_ROWS[key]
                    heading = "(?:" + "|".join(re.escape(name) for name in variants) + ")"
                    # A printed number alone labels the field, never an amount.
                    separator = r"(?:[ \t]*:[ \t]*|[ \t]+" + number + r"[ \t]+)"
                    value = r"(\$?[ \t]*[0-9][0-9.,]*)"
                elif employment and key in ("identity", ISSUER_FIELD, "year"):
                    heading = {
                        "identity": r"(?:Identificación|25\.[ \t]*Número de identificación)",
                        ISSUER_FIELD: r"(?:NIT emisor|5\.[ \t]*Número de Identificación Tributaria \(NIT\))",
                        "year": r"Año gravable",
                    }[key]
                    separator = r"[ \t]*:[ \t]*"
                    value = r"([0-9][0-9.\-]*)"
                else:
                    heading, separator, value = re.escape(label), r"[ \t]*:[ \t]*", r"([^\r\n]+)"
                matches = page.search(r"(?im)^" + heading + separator + value + r"[ \t]*$", regex=True) or []
                for match in matches:
                    page_matches += 1
                    _record_match(
                        fields,
                        key,
                        match["groups"][0].strip(),
                        page.page_number,
                        [match["x0"], match["top"], match["x1"], match["bottom"]],
                    )
            if not render_only and not page_matches:
                if employment:
                    _extract_f220_sap(page, text, fields, scope)
                else:
                    words = page.extract_words() or []
                    text_lower = text.lower()
                    _extract_bank_annual_certificate(page, words, text_lower, fields)
                    _extract_bank_savings_extracto(page, words, text_lower, fields)
            page.to_image(resolution=100).save(str(image_dir / f"{page.page_number}.png"), format="PNG")
            page.close()
    if render_only:
        return {"esquema": EXTRACTION_SCHEMA, "pages": pages, "fields": {}, "state": "documento_recibido",
                "notice": "PDF aportado por el titular. Presentación sin comprobar."}
    originals = {}
    for key, matches in fields.items():
        originals[key] = matches[0] if len(matches) == 1 else {"raw": "", "value": None, "page": None,
            "bbox": None, "method": "ambiguo" if matches else "no_detectado"}
    required = EMPLOYMENT_LABELS if employment else LABELS
    if not employment and originals[ISSUER_FIELD]["method"] == "no_detectado":
        originals.pop(ISSUER_FIELD)
    result = {"esquema": EXTRACTION_SCHEMA, "pages": pages, "fields": originals,
              "state": "datos_extraidos" if all(originals[k]["value"] is not None for k in required) else "requiere_transcripcion",
              "notice": "Sin OCR: transcribe desde la página original." if text_count < 20 else "Extracción acotada; confirma contra el PDF."}
    if employment:
        result.update(esquema_laboral=EMPLOYMENT_SCHEMA, otros_conceptos=list(scope.values()))
    return result


if __name__ == "__main__":
    from pathlib import Path
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (18, 18))
        resource.setrlimit(resource.RLIMIT_FSIZE, (30 * 1024 * 1024, 30 * 1024 * 1024))
        if sys.platform.startswith("linux"):
            resource.setrlimit(resource.RLIMIT_AS, (768 * 1024 * 1024, 768 * 1024 * 1024))
        mode = sys.argv[3:]
        if mode == ["f210"]:
            result = extract_f210_preliminar(Path(sys.argv[1]))
        else:
            result = extract(Path(sys.argv[1]), Path(sys.argv[2]), employment=mode == ["employment"],
                             render_only=mode == ["receipt"])
        print(json.dumps(result))
    except Exception as error:
        message = str(error) if type(error) is ExtractionError else "PDF no legible o no compatible. Prueba otra copia."
        print(json.dumps({"error": message}))
        sys.exit(1)
