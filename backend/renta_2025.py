"""A bounded AG 2025 worksheet for a first return with ordinary employment income."""
from decimal import Decimal, ROUND_HALF_UP
import operator

from extraction import cents

UVT = 49_799 * 100
STATUTE = "https://normograma.dian.gov.co/dian/compilacion/docs/estatuto_tributario.htm"
THRESHOLDS = "https://micrositios.dian.gov.co/renta-personas-naturales-ag-2025/todo-lo-que-usted-debe-saber-sobre-renta/"
FILING = "https://micrositios.dian.gov.co/renta-personas-naturales-ag-2025/como-hacer-su-declaracion/"

QUESTION_GROUPS = {
    "contexto": ("resident", "iva", "first", "other"),
    "bienes": ("assets", "debts"),
    "movimientos": ("card", "spend", "deposits"),
}
AMOUNT_FIELDS = ("gross", "health", "pension")


def validate_answers(group, answers):
    keys = QUESTION_GROUPS.get(group) if isinstance(group, str) else None
    if not keys or not isinstance(answers, dict) or set(answers) != set(keys):
        raise ValueError("Revisa los datos de este paso.")
    clean = {}
    for key in keys:
        value = answers[key]
        if group == "contexto":
            if value not in ("yes", "no", "unknown"):
                raise ValueError("Elige una respuesta para cada pregunta.")
            clean[key] = value
        else:
            if not isinstance(value, str) or len(value) > 32:
                raise ValueError("Ingresa el importe en pesos o deja el campo vacío si aún te falta el soporte.")
            clean[key] = cents(value) if value.strip() else None
    return clean


def limit(uvt):
    # Art. 868, conversion of large statutory UVT amounts to the nearest $1,000.
    return ((uvt * UVT + 50_000) // 100_000) * 100_000


def filing_screen(facts, gross):
    tests = (
        ("gross", gross, limit(1400), operator.ge, "Ingresos brutos del año"),
        ("assets", facts.get("assets"), limit(4500), operator.gt, "Bienes y saldos al 31 de diciembre"),
        ("card", facts.get("card"), limit(1400), operator.gt, "Consumos con tarjeta de crédito"),
        ("spend", facts.get("spend"), limit(1400), operator.gt, "Compras y consumos"),
        ("deposits", facts.get("deposits"), limit(1400), operator.gt, "Consignaciones, depósitos e inversiones"),
    )
    criteria = [{"key": key, "label": label, "value": value, "limit": str(bound),
                 "met": compare(int(value), bound) if value is not None else None}
                for key, value, bound, compare, label in tests]
    vat = facts.get("iva")
    criteria.append({"key": "iva", "label": "Responsable de IVA al cierre del año",
                     "met": None if vat in (None, "unknown") else vat == "yes"})
    status = "pendiente"
    if facts.get("resident") == "yes":
        if any(rule["met"] is True for rule in criteria):
            status = "criterio_identificado"
        elif all(rule["met"] is False for rule in criteria):
            status = "sin_criterio_identificado"
    return {"status": status, "criteria": criteria}


def nearest_cent(value):
    return int(Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def income_tax(base):
    brackets = (
        (31000, "0.39", 10352), (18970, "0.37", 5901), (8670, "0.35", 2296),
        (4100, "0.33", 788), (1700, "0.28", 116), (1090, "0.19", 0),
    )
    for lower, rate, fixed in brackets:
        if base > lower * UVT:
            return nearest_cent(Decimal(base - lower * UVT) * Decimal(rate) + fixed * UVT)
    return 0


def calculate(gross, health, pension, withholding, assets, debts):
    contributions = health + pension
    net = gross - contributions
    exemption = min(nearest_cent(Decimal(net) / 4), limit(790),
                    nearest_cent(Decimal(net) * Decimal("0.40")), limit(1340))
    taxable = net - exemption
    tax = income_tax(taxable)
    advance = max(0, nearest_cent(Decimal(tax) / 4) - withholding)
    balance = tax + advance - withholding
    lines = {
        "29": assets, "30": debts, "31": assets - debts, "32": gross, "33": contributions,
        "34": net, "36": exemption, "37": exemption, "41": exemption, "42": taxable,
        "91": net, "92": exemption, "93": taxable, "97": taxable, "111": taxable,
        "129": tax, "130": 0, "131": 0, "132": withholding, "133": advance, "134": max(0, balance),
    }
    return {"lines": {key: str(value) for key, value in lines.items()},
            "amount": str(abs(balance)),
            "kind": "a_pagar" if balance > 0 else "a_favor" if balance < 0 else "sin_saldo"}


def project(facts, certificates, totals, source_blockers):
    # An old confirmation remains valid for the labor summary. Tax calculations
    # require the three additional fields on every current certificate.
    entries = [doc["confirmed"] for doc in certificates] if totals else []
    has_gross = bool(entries) and all("gross" in entry for entry in entries)
    gross = str(sum(int(entry["gross"]["value"]) for entry in entries)) if has_gross else None
    screening = filing_screen(facts, gross if facts.get("other") == "no" else None)
    if source_blockers and screening["status"] == "sin_criterio_identificado":
        screening["status"] = "pendiente"
    result = {"facts": facts, "screening": screening, "estimate": None, "step": "contexto", "reason": None}
    if not totals:
        return result
    if not all(key in facts for key in QUESTION_GROUPS["contexto"]):
        return result
    boundaries = (
        ("resident", "yes", "Confirma tu residencia fiscal. Esta estimación cubre personas residentes fiscales en Colombia."),
        ("iva", "no", "Revisa en el RUT si eras responsable de IVA. Este cálculo cubre asalariados sin esa responsabilidad."),
        ("first", "yes", "Una declaración anterior puede cambiar los saldos y el anticipo. Lleva el resumen y la declaración anterior a revisión."),
        ("other", "no", "Revisa los otros ingresos, beneficios o situaciones que marcaste. El resumen laboral ya está disponible."),
    )
    for key, expected, reason in boundaries:
        if facts[key] != expected:
            return {**result, "step": "revisar", "reason": reason}
    if source_blockers:
        return {**result, "step": "revisar", "reason": source_blockers[0]}
    if not has_gross:
        return {**result, "step": "certificados", "reason": "Confirma los ingresos brutos de cada certificado para revisar la obligación."}
    if facts.get("assets") is None:
        return {**result, "step": "bienes"}
    if screening["status"] == "pendiente":
        return {**result, "step": "movimientos"}
    if screening["status"] == "sin_criterio_identificado":
        return {**result, "step": "sin_criterio"}
    if not all(key in entry for entry in entries for key in AMOUNT_FIELDS):
        return {**result, "step": "certificados", "reason": "Confirma los aportes de salud y pensión de cada certificado para estimar el impuesto."}
    if facts.get("debts") is None:
        return {**result, "step": "bienes"}
    amounts = {key: sum(int(entry[key]["value"]) for entry in entries) for key in (*AMOUNT_FIELDS, "withholding")}
    assets, debts = int(facts["assets"]), int(facts["debts"])
    if amounts["health"] + amounts["pension"] > amounts["gross"]:
        return {**result, "step": "certificados", "reason": "Los aportes obligatorios superan los ingresos brutos. Revisa los certificados."}
    if debts > assets:
        return {**result, "step": "revisar", "reason": "Tus deudas superan tus bienes. Este cálculo necesita revisión para ese caso."}
    return {**result, "step": "resultado", "estimate": calculate(**amounts, assets=assets, debts=debts)}
