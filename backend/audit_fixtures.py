"""In-memory synthetic evidence for the milestone audit; never bank-issued."""
import io
from reportlab.pdfgen import canvas


def bank_replacement():
    output = io.BytesIO()
    page = canvas.Canvas(output, pagesize=(612, 792))
    page.drawString(44, 730, "RENTA CLARA / REEMPLAZO SINTÉTICO DE AUDITORÍA")
    page.drawString(44, 680, "Datos inventados. No válido para trámites ni emitido por un banco.")
    page.drawString(44, 630, "El detalle de la cuenta aparece en la página 2.")
    page.showPage()
    rows = ["REEMPLAZO SINTÉTICO / SALDO EN PÁGINA 2", "Identificación: 1000000001",
            "Año gravable: 2025", "Cuenta: 8000003812", "Moneda: COP", "Fecha de corte: 2025-12-31",
            "Titularidad: 100%", "Concepto: saldo_cuenta", "Saldo de la cuenta: 42.000.000,00", "NIT emisor: 900.000.001-0"]
    for i, line in enumerate(rows):
        page.drawString(44, 730 - i * 45, line)
    page.save()
    return output.getvalue()
