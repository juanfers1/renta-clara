"""Generate explicitly synthetic documents for the two local workflows."""
from pathlib import Path
from openpyxl import Workbook
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor

ROOT = Path(__file__).resolve().parent


def header(c, title, page):
    c.setFillColor(HexColor("#173f3d"))
    c.rect(0, 680, 612, 112, fill=1, stroke=0)
    c.setFillColor(HexColor("#9de66f"))
    c.setFont("Helvetica-Bold", 13)
    c.drawString(44, 746, "RENTA CLARA / DOCUMENTO SINTÉTICO")
    c.setFillColor(HexColor("#ffffff"))
    c.setFont("Helvetica-Bold", 20)
    c.drawString(44, 706, title)
    c.setFillColor(HexColor("#173f3d"))
    c.setFont("Helvetica", 11)
    c.drawString(44, 38, f"No válido para trámites. Datos inventados. Página {page}.")


def generate(kind):
    c = canvas.Canvas(str(ROOT / f"{kind}.pdf"), pagesize=(612, 792))
    c.setTitle("Renta Clara · muestra sintética · " + kind)
    title = "Anexo al borrador — cuenta individual" if kind == "draft" else "Certificado bancario — muestra"
    if kind == "draft":
        header(c, title, 1)
        c.setFont("Helvetica", 13)
        c.drawString(44, 610, "Caso de prueba: Laura Ejemplo. Año 2025.")
        c.drawString(44, 575, "El saldo individual se encuentra en la página 2.")
        c.drawString(44, 540, "Esto no es un formulario DIAN 210 ni una declaración.")
        c.showPage()
    page = 2 if kind == "draft" else 1
    header(c, "Detalle del saldo al cierre", page)
    rows = ["Identificación: 1000000001", "Año gravable: 2025", "Cuenta: 8000003812",
            "Moneda: COP", "Fecha de corte: 2025-12-31", "Titularidad: 100%", "Concepto: saldo_cuenta",
            "Saldo de la cuenta: " + ("44.120.000,00" if kind == "draft" else "42.850.000,00"),
            "NIT emisor: 900.000.001-0"]
    for i, row in enumerate(rows):
        c.setFont("Helvetica-Bold" if i == 7 else "Helvetica", 14)
        c.drawString(44, 615 - i * 42, row)
    c.setFont("Helvetica", 11)
    c.drawString(44, 208, "Una diferencia no demuestra un error tributario.")
    c.drawString(44, 186, "Ningún banco real ha emitido o verificado este documento.")
    c.save()


def generate_exogena(employment=False):
    book = Workbook()
    sheet = book.active
    sheet.title = "Reporte"
    for cell, value in {
        "A1": "MUESTRA SINTÉTICA · NO EMITIDA POR LA DIAN",
        "A4": "Año al que se refiere la consulta:", "C4": "2025",
        "A7": "Identificación:", "C7": "1000000001",
        "A14": "NIT", "B14": "Nombre / Razón Social", "E14": "Detalle", "F14": "Valor",
        "H14": "Uso en la declaración sugerida", "I14": "Información adicional",
        "A20": "900.000.001-0", "B20": "Entidad bancaria ficticia",
        "E20": "Saldo cuentas bancarias (Titular Principal)", "F20": 42805000,
        "H20": "Casilla 29 (ejemplo)", "I20": "Número de Cuenta / Documento: 8000003812 | Cuenta ficticia",
    }.items():
        sheet[cell] = value
    if employment:
        for number, nit, employer, wages in (
            (21, "900.000.011-2", "Bosque Ejemplo SAS", 38_400_000),
            (22, "900.000.012-3", "Nube Ejemplo SAS", 31_600_000),
        ):
            for col, value in {"A": nit, "B": employer, "E": "Pagos por salarios", "F": wages, "H": "Casilla 32 (ejemplo)"}.items():
                sheet[f"{col}{number}"] = value
    book.save(ROOT / ("exogena-mi-anio-sintetica.xlsx" if employment else "exogena-sintetica.xlsx"))


def generate_employment():
    for number, employer, nit, wages, contribution, withholding in (
        (1, "Bosque Ejemplo SAS", "900.000.011-2", "38.400.000", "1.536.000", "1.200.000"),
        (2, "Nube Ejemplo SAS", "900.000.012-3", "31.600.000", "1.264.000", "800.000"),
    ):
        page = canvas.Canvas(str(ROOT / f"empleo-{number}-sintetico.pdf"), pagesize=(612, 792))
        header(page, "Certificado laboral de ejemplo", 1)
        page.setFont("Helvetica", 13)
        lines = [employer, "Identificación: 1000000001", "Año gravable: 2025", f"NIT emisor: {nit}"]
        for index, line in enumerate(lines):
            page.drawString(44, 615 - index * 32, line)
        page.setFont("Helvetica", 9)
        rows = (
            ("Pagos por salarios", "36", wages),
            ("Total de ingresos brutos (Sume 36 a 51)", "52", wages),
            ("Aportes obligatorios por salud a cargo del trabajador", "53", contribution),
            ("Aportes obligatorios a fondos de pensiones y solidaridad pensional a cargo del trabajador", "54", contribution),
            ("Valor de la retención en la fuente por ingresos laborales y de pensiones", "60", withholding),
        )
        for index, (label, field, value) in enumerate(rows):
            y = 466 - index * 36
            page.drawString(44, y, label)
            page.drawString(466, y, field)
            page.drawRightString(565, y, value)
        page.save()


def generate_receipt():
    page = canvas.Canvas(str(ROOT / "constancia-sintetica.pdf"), pagesize=(612, 792))
    header(page, "Constancia de ejemplo", 1)
    page.setFont("Helvetica", 15)
    page.drawString(44, 610, "Año de prueba: 2025")
    page.drawString(44, 573, "Este PDF es una muestra para probar la carga de archivos.")
    page.drawString(44, 536, "No fue emitido por la DIAN y no acredita una presentación.")
    page.save()


if __name__ == "__main__":
    for kind in ("draft", "bank"):
        generate(kind)
    generate_exogena()
    generate_exogena(employment=True)
    generate_employment()
    generate_receipt()
