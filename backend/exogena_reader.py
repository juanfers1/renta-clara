"""Read-only DIAN workbook reader.

Returns source cell coordinates for human review. It does not decide whether
reported balances are correct or belong to the same account as another file.
"""
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import zipfile
import io
import json
import sys
import unicodedata
from extraction import normalize

class ReaderError(ValueError):
    """A safe, user-facing validation message."""


MAX_ARCHIVE = 10 * 1024 * 1024
MAX_EXPANDED = 50 * 1024 * 1024
MAX_ROWS = 10000
MAX_COLS = 32
REPORT_SCHEMA = 2
HEADERS = {
    "nit": "reportante_nit",
    "nombre / razon social": "reportante",
    "detalle": "detalle",
    "valor": "valor",
    "informacion adicional": "informacion_adicional",
    "uso en la declaracion sugerida": "uso_sugerida",
    "uso en declaracion sugerida": "uso_sugerida",
    "uso declaracion sugerida": "uso_sugerida",
}
REQUIRED_HEADERS = {"reportante_nit", "reportante", "detalle", "valor"}


def header_label(value):
    if not isinstance(value, str):
        return ""
    label = unicodedata.normalize("NFKD", " ".join(value.lower().split()))
    return "".join(char for char in label if not unicodedata.combining(char))


def report_columns(values):
    columns = {}
    duplicates = set()
    labels = [header_label(value) for value in values]
    for index, label in enumerate(labels):
        if not label:
            continue
        next_label = labels[index + 1] if index + 1 < len(labels) else ""
        # Real DIAN workbooks repeat "NIT" for the reported subject right before
        # "Nombre/Razón Social reportada por el tercero".
        key = "reportado_nit" if label == "nit" and "reportada por el tercero" in next_label else HEADERS.get(label)
        if key:
            if key in columns:
                duplicates.add(key)
            columns[key] = index
    if not REQUIRED_HEADERS <= columns.keys():
        return None
    if duplicates:
        raise ReaderError("El reporte contiene encabezados duplicados. Descarga el Excel original.")
    columns.pop("reportado_nit", None)
    return columns


def read_report(path):
    import openpyxl
    from openpyxl import load_workbook

    # openpyxl's safe XML parser is optional and can be disabled by environment.
    # Do not process untrusted worksheets unless entity protection is active.
    if not openpyxl.DEFUSEDXML:
        raise ReaderError("La protección XML no está activa. No se procesó el archivo.")

    if isinstance(path, bytes):
        size = len(path)
        path = io.BytesIO(path)
    else:
        path = Path(path)
        size = path.stat().st_size
    if size > MAX_ARCHIVE:
        raise ReaderError("El archivo supera el límite de tamaño.")
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > 1000 or sum(x.file_size for x in entries) > MAX_EXPANDED:
                raise ReaderError("El archivo es demasiado complejo.")
            if any(x.flag_bits & 1 for x in entries):
                raise ReaderError("No se admiten archivos cifrados.")
            if any(x.filename.lower().startswith(("xl/externallinks/", "xl/embeddings/", "xl/activex/", "xl/ctrlprops/", "xl/querytables/", "xl/webextensions/")) or x.filename.lower().endswith(("vbaproject.bin", "connections.xml")) for x in entries):
                raise ReaderError("No se admiten macros, enlaces externos ni archivos incrustados.")
            # Inspect every worksheet, including columns beyond the display
            # range, before preserving or returning the original workbook.
            from defusedxml.ElementTree import iterparse
            for entry in entries:
                lower = entry.filename.lower()
                if lower.startswith("xl/worksheets/") and lower.endswith(".xml"):
                    with archive.open(entry) as worksheet:
                        for _, element in iterparse(worksheet, events=("end",)):
                            if element.tag.rsplit("}", 1)[-1] == "f":
                                raise ReaderError("El reporte contiene una fórmula no admitida.")
                            element.clear()
        workbook = load_workbook(path, read_only=True, data_only=False, keep_links=False)
        try:
            if "Reporte" not in workbook.sheetnames:
                raise ReaderError("No se encontró la hoja Reporte de la DIAN.")
            sheet = workbook["Reporte"]
            # Some DIAN exports report an incorrect dimension (e.g. A1:H15).
            # Iteration must read the XML through its end, subject to hard limits.
            sheet.reset_dimensions()
            year = None
            identity = None
            columns = None
            entries = []
            from openpyxl.utils import get_column_letter
            for row_number, row in enumerate(sheet.iter_rows(max_col=MAX_COLS), 1):
                if row_number > MAX_ROWS:
                    raise ReaderError("El reporte supera el límite de filas.")
                values = [cell.value for cell in row]
                if columns is None:
                    first = header_label(values[0]) if values else ""
                    if len(values) > 2 and first == "ano al que se refiere la consulta:":
                        year = str(values[2]).strip() if values[2] is not None else None
                    if len(values) > 2 and first == "identificacion:":
                        identity = str(values[2]).strip() if values[2] is not None else None
                    columns = report_columns(values)
                    continue
                if columns["detalle"] >= len(values) or not values[columns["detalle"]]:
                    continue
                if report_columns(values):
                    raise ReaderError("El reporte contiene más de una tabla de registros.")
                fields = {key: str(values[index]) if index < len(values) and values[index] is not None else ""
                          for key, index in columns.items() if key != "valor"}
                limits = {"detalle": 1000, "informacion_adicional": 2000, "reportante": 500,
                          "reportante_nit": 120, "uso_sugerida": 1000}
                if any(len(value) > limits[key] for key, value in fields.items()):
                    raise ReaderError("El reporte contiene texto demasiado extenso.")
                if columns["valor"] >= len(row):
                    raise ReaderError("Hay un valor reportado que no se puede interpretar.")
                amount = row[columns["valor"]]
                if amount.data_type == "f" or isinstance(amount.value, bool):
                    raise ReaderError("El reporte contiene una fórmula o valor no admitido.")
                try:
                    value = Decimal(str(amount.value).strip())
                    if not value.is_finite() or value < 0:
                        raise ValueError
                except (InvalidOperation, ValueError):
                    raise ReaderError("Hay un valor reportado que no se puede interpretar.") from None
                try:
                    issuer = normalize("issuer_nit", fields["reportante_nit"])
                except ValueError:
                    issuer = None
                entries.append({**fields, "valor": str(value), "reportante_nit": issuer,
                                "informacion_adicional": fields.get("informacion_adicional", ""),
                                "fuente": {"hoja": "Reporte", "fila": row_number,
                                           **{key: f"{get_column_letter(index + 1)}{row_number}" for key, index in columns.items()}}})
            if columns is None or not year or not re.fullmatch(r"20\d{2}", year):
                raise ReaderError("No se reconoció el encabezado o año del reporte.")
            return {"esquema": REPORT_SCHEMA, "anio": year, "identificacion": identity, "registros": entries,
                    "advertencia": "Datos reportados por terceros; requieren cotejo y revisión humana."}
        finally:
            workbook.close()
    except (zipfile.BadZipFile, KeyError):
        raise ReaderError("El archivo no es un Excel compatible.") from None


if __name__ == "__main__":
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (18, 18))
        if sys.platform.startswith("linux"):
            resource.setrlimit(resource.RLIMIT_AS, (768 * 1024 * 1024, 768 * 1024 * 1024))
        raw = sys.stdin.buffer.read(MAX_ARCHIVE + 1)
        print(json.dumps(read_report(raw), ensure_ascii=False))
    except Exception as error:
        message = str(error) if type(error) is ReaderError and len(str(error)) < 230 else "Excel no legible o no compatible."
        print(json.dumps({"error": message}, ensure_ascii=False))
        sys.exit(1)
