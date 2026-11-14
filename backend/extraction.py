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
EMPLOYMENT_SCHEMA = 2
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
    value = str(value).strip().replace("$", "").replace("COP", "").replace(" ", "")
    if not re.fullmatch(r"(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?", value):
        raise ValueError("Usa formato colombiano: 42.850.000,00; no separadores ambiguos.")
    try:
        number = Decimal(value.replace(".", "").replace(",", ".")) * 100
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


def extract(path, image_dir, employment=False, render_only=False):
    import pdfplumber
    from pypdf import PdfReader
    reader = PdfReader(path, strict=True)
    if reader.is_encrypted:
        raise ExtractionError("PDF cifrado o con restricciones: este prototipo no puede procesarlo. Si tienes autorización, usa una copia sin protección.")
    if not 1 <= len(reader.pages) <= 20:
        raise ExtractionError("El límite es de 20 páginas.")
    # Narrow upload scope; not an antimalware certification.
    forbidden = {"/JS", "/JavaScript", "/OpenAction", "/AA", "/EmbeddedFiles", "/Launch", "/URI", "/SubmitForm", "/GoToR", "/GoToE", "/RichMedia", "/XFA"}
    visited = set()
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
            if any(k in obj for k in forbidden) or str(obj.get("/S", "")) in forbidden:
                return True
            return any(active(v, depth + 1) for v in obj.values())
        if isinstance(obj, (list, tuple)):
            return any(active(v, depth + 1) for v in obj)
        return False
    if active(reader.trailer["/Root"]):
        raise ExtractionError("PDF con acciones o adjuntos no admitidos.")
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
            if employment:
                for number, label in EMPLOYMENT_SCOPE_ROWS.items():
                    variants = label if isinstance(label, tuple) else (label,)
                    heading = "(?:" + "|".join(re.escape(item) for item in variants) + ")"
                    pattern = r"(?im)^" + heading + r"(?:[ \t]*:[ \t]*|[ \t]+" + number + r"[ \t]+)(\$?[ \t]*[0-9][0-9.,]*)[ \t]*$"
                    for item in page.search(pattern, regex=True) or []:
                        try:
                            if int(cents(item["groups"][0])) > 0:
                                scope.setdefault(number, {"line": number, "label": variants[0], "page": page.page_number})
                        except ValueError:
                            continue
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
                    raw = match["groups"][0].strip()
                    try:
                        normalized = normalize(key, raw)
                    except ValueError:
                        normalized = None
                    fields[key].append({"raw": raw, "value": normalized, "page": page.page_number,
                                        "bbox": [match["x0"], match["top"], match["x1"], match["bottom"]],
                                        "method": "texto_pdf"})
            page.to_image(resolution=100).save(str(image_dir / f"{page.page_number}.png"), format="PNG")
            page.close()
    if render_only:
        return {"pages": pages, "fields": {}, "state": "documento_recibido",
                "notice": "PDF aportado por el titular. Presentación sin comprobar."}
    originals = {}
    for key, matches in fields.items():
        originals[key] = matches[0] if len(matches) == 1 else {"raw": "", "value": None, "page": None,
            "bbox": None, "method": "ambiguo" if matches else "no_detectado"}
    required = EMPLOYMENT_LABELS if employment else LABELS
    if not employment and originals[ISSUER_FIELD]["method"] == "no_detectado":
        originals.pop(ISSUER_FIELD)
    result = {"pages": pages, "fields": originals,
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
        result = extract(Path(sys.argv[1]), Path(sys.argv[2]), employment=mode == ["employment"],
                         render_only=mode == ["receipt"])
        print(json.dumps(result))
    except Exception as error:
        message = str(error) if type(error) is ExtractionError else "PDF no legible o no compatible. Prueba otra copia."
        print(json.dumps({"error": message}))
        sys.exit(1)
