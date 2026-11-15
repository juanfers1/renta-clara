"""A bounded AG 2025 worksheet for a first return with ordinary employment income."""
from decimal import Decimal, ROUND_HALF_UP
import operator

from extraction import cents

UVT = 49_799 * 100
STATUTE = "https://normograma.dian.gov.co/dian/compilacion/docs/estatuto_tributario.htm"
FORM_210 = "https://www.dian.gov.co/atencionciudadano/formulariosinstructivos/Formularios/2026/Formulario_210_2026.pdf"
FORM_210_RESOLUTION = "https://normograma.dian.gov.co/dian/compilacion/docs/resolucion_dian_0044_2024.htm"
RESOLUTION_UNICA_227 = "https://normograma.dian.gov.co/dian/compilacion/docs/resolucion_dian_0227_2025.htm"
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


def _money_cop(minor_str):
    value = int(minor_str)
    whole, cents_part = divmod(abs(value), 100)
    sign = "-" if value < 0 else ""
    formatted = f"{whole:,}".replace(",", ".")
    return f"{sign}$ {formatted}" + (f",{cents_part:02d}" if cents_part else "")


def filing_screen(facts, gross, intake=None):
    reported_topes = (intake or {}).get("topes") or {}
    tests = (
        ("gross", gross, limit(1400), operator.ge, "Ingresos brutos del año"),
        ("assets", facts.get("assets"), limit(4500), operator.gt, "Bienes y saldos al 31 de diciembre"),
        ("card", facts.get("card"), limit(1400), operator.gt, "Consumos con tarjeta de crédito"),
        ("spend", facts.get("spend"), limit(1400), operator.gt, "Compras y consumos"),
        ("deposits", facts.get("deposits"), limit(1400), operator.gt, "Consignaciones, depósitos e inversiones"),
    )
    criteria = []
    for key, value, bound, compare, label in tests:
        entry = {"key": key, "label": label, "value": value, "limit": str(bound),
                 "met": compare(int(value), bound) if value is not None else None}
        if reported_topes.get(key) is not None:
            entry["reported"] = reported_topes[key]
            entry["reported_met"] = compare(int(reported_topes[key]), bound)
        criteria.append(entry)
    vat = facts.get("iva")
    criteria.append({"key": "iva", "label": "Responsable de IVA al cierre del año",
                     "met": None if vat in (None, "unknown") else vat == "yes"})
    status = "pendiente"
    if facts.get("resident") == "yes":
        if any(rule["met"] is True for rule in criteria):
            status = "criterio_identificado"
        elif all(rule["met"] is False for rule in criteria):
            status = "sin_criterio_identificado"
    exogena_met = facts.get("resident") == "yes" and any(rule.get("reported_met") is True for rule in criteria)
    return {"status": status, "exogena_met": exogena_met, "criteria": criteria}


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


CONTEXT_GUIDANCE = {
    "resident": {
        "unknown": {
            "kind": "por_confirmar",
            "title": "Confirma tu residencia fiscal en 2025",
            "where": "Eres residente fiscal si permaneciste en Colombia más de 183 días continuos o discontinuos en un periodo de 365 días, o si cumples las reglas de vínculo familiar o económico del artículo 10 del Estatuto Tributario.",
            "action": "Si viviste y trabajaste en Colombia durante el año, vuelve a «Mi situación» y marca Sí.",
            "route": "contexto",
        },
        "boundary": {
            "kind": "fuera_de_alcance",
            "title": "Residencia fiscal fuera de Colombia",
            "where": "Esta estimación guiada solo aplica a residentes fiscales en Colombia (Formulario 210); quienes no son residentes usan reglas y el Formulario 110.",
            "action": "Si confirmas que no eres residente fiscal, descarga tu resumen con soportes para presentarlo en el Formulario 110 (o revisarlo con un contador).",
            "route": "contexto",
        },
    },
    "iva": {
        "unknown": {
            "kind": "por_confirmar",
            "title": "Verifica si eras responsable de IVA al 31 de diciembre",
            "where": "Descarga copia de tu RUT en el portal de la DIAN (Usuario registrado → Obtener copia RUT) y mira la casilla 53 (Responsabilidades): el código 48 indica responsable de IVA y el 49 no responsable.",
            "action": "Revisa tu RUT y vuelve a «Mi situación» para marcar Sí o No.",
            "route": "contexto",
        },
        "boundary": {
            "kind": "fuera_de_alcance",
            "title": "Responsabilidad de IVA registrada",
            "where": "El cálculo automático actual cubre únicamente asalariados no responsables de IVA.",
            "action": "Descarga tu resumen con soportes junto con tu RUT y certificados para trabajarlo directamente en MUISCA (o revisarlo con un contador).",
            "route": "contexto",
        },
    },
    "first": {
        "unknown": {
            "kind": "por_confirmar",
            "title": "Confirma si ya declaraste renta antes",
            "where": "Entra al portal transaccional de la DIAN (Diligenciar y presentar / Consultar declaraciones) para revisar si presentaste declaraciones en años anteriores. También es pista si tu Exógena muestra saldo a favor previo o patrimonio declarado anterior.",
            "action": "Confírmalo en la DIAN o en tu Exógena y vuelve a «Mi situación» para responder Sí o No.",
            "route": "contexto",
        },
        "boundary": {
            "kind": "fuera_de_alcance",
            "title": "Ya declaraste renta en un año anterior",
            "where": "Cuando ya existe una declaración previa, el saldo a favor anterior, el anticipo del año pasado y el patrimonio declarado anterior modifican las casillas 29, 130, 131 y 133 del Formulario 210.",
            "action": "Descarga tu declaración anterior en la DIAN (Diligenciar y presentar / Consultar declaraciones) para cotejar patrimonio, saldo a favor y anticipos frente al borrador base de abajo antes de firmar en MUISCA.",
            "route": "contexto",
        },
    },
    "other": {
        "unknown": {
            "kind": "por_confirmar",
            "title": "Revisa si tuviste otros ingresos o beneficios en 2025",
            "where": "Consulta tu Excel de Exógena y tus extractos bancarios o de fondos para verificar si recibiste cesantías, intereses bancarios, honorarios o arriendos, o si tienes dependientes, crédito de vivienda, medicina prepagada o compras con factura electrónica.",
            "action": "Si solo recibiste salarios sin otros conceptos ni deducciones adicionales, vuelve a «Mi situación» y marca No.",
            "route": "contexto",
        },
        "boundary": {
            "kind": "fuera_de_alcance",
            "title": "Otros ingresos, deducciones o beneficios por revisar",
            "where": "Conceptos como cesantías, intereses, honorarios, arriendos, dependientes o el beneficio del 1 % por compras ajustan casillas específicas del Formulario 210 más allá de tu parte salarial base.",
            "action": "Usa el borrador base de abajo como punto de partida con tus cifras del Formulario 220 y ajusta directamente en MUISCA las casillas adicionales con tus extractos y facturas electrónicas.",
            "route": "contexto",
        },
    },
}

STEP_GUIDANCE = {
    "assets": {
        "key": "assets",
        "kind": "por_confirmar",
        "title": "Dónde consultar tus bienes y saldos al 31 de diciembre",
        "where": "Descarga el certificado tributario (para declaración de renta) o el extracto de diciembre de 2025 de cada banco, billetera digital o fondo donde tengas cuentas, CDTs o inversiones, además del valor de inmuebles o vehículos si aplica. Si subiste tu Excel de Exógena, también puedes mirar los saldos reportados allí como referencia inicial.",
        "action": "Escribe el total en pesos (usa 0 solo si confirmaste que fue cero) y guarda para continuar.",
        "route": "bienes",
    },
    "debts": {
        "key": "debts",
        "kind": "por_confirmar",
        "title": "Falta confirmar tus deudas al 31 de diciembre",
        "where": "Consulta el certificado tributario 2025 o el extracto de diciembre de tus créditos, préstamos, hipotecas o tarjetas de crédito para ver el saldo pendiente al cierre del año (si un tercero reportó saldos en tu Exógena, verifica también allí quién es el acreedor).",
        "action": "Ingresa el saldo total de tus deudas en pesos (o 0 si no tenías obligaciones al cierre) para completar el cálculo.",
        "route": "bienes",
    },
    "movimientos": {
        "key": "movimientos",
        "kind": "por_confirmar",
        "title": "Dónde consultar consumos, compras y consignaciones del año",
        "where": "Descarga el certificado tributario 2025 o los extractos anuales de tus cuentas y tarjetas en cada banco o billetera digital para ver consumos con tarjeta y total de consignaciones o depósitos. Para compras también puedes consultar tus facturas electrónicas recibidas en la DIAN y tomar tu Excel de Exógena como guía inicial.",
        "action": "Completa los tres totales en pesos (usa 0 si confirmaste que no hubo valor) y guarda para evaluar los topes.",
        "route": "movimientos",
    },
}

BLOCKER_PATTERNS = (
    ("otro titular o año", {
        "key": "exogena_incompatible",
        "kind": "aclarar",
        "title": "El Excel de Exógena no coincide con este caso",
        "where": "El archivo guardado pertenece a otro número de documento o a un año gravable distinto.",
        "action": "Descarga desde la DIAN la Exógena de 2025 para este titular y reemplázala en Soportes → Información exógena.",
        "route": None,
    }),
    ("menor que el saldo del certificado bancario", {
        "key": "assets_vs_bank",
        "kind": "aclarar",
        "title": "Tus bienes registrados son menores que el saldo bancario",
        "where": "El total que escribiste en «Bienes y deudas» está por debajo del saldo confirmado en tu certificado bancario.",
        "action": "Revisa tus extractos o certificado bancario al 31 de diciembre y corrige el total en «Bienes y deudas».",
        "route": "bienes",
    }),
    ("salarios del Excel y los certificados", {
        "key": "wages_mismatch",
        "kind": "aclarar",
        "title": "Diferencia entre salarios del Excel y tu certificado",
        "where": "El valor del Formulario 220 y el reportado en Exógena pueden diferir por aproximación a miles en uno de los documentos, por otro pago laboral faltante o por un error del empleador.",
        "action": "Compara tu Formulario 220 contra la fila de salarios en tu Excel de Exógena: si la diferencia es solo un ajuste menor a $ 1.000 por aproximación a miles, tenlo presente al diligenciar en la DIAN (art. 577 E.T.); si es mayor, solicita corrección al pagador.",
        "route": None,
    }),
    ("falta cotejar con un certificado", {
        "key": "missing_employer_cert",
        "kind": "aclarar",
        "title": "Hay un empleador en tu Exógena sin certificado confirmado",
        "where": "Tu Excel de la DIAN reporta pagos laborales de un empleador para el que aún no hay Formulario 220 confirmado aquí.",
        "action": "Pide el Formulario 220 en el portal de nómina de ese empleador y actualiza cuántas empresas te pagaron en «Mi año».",
        "route": None,
    }),
    ("otros conceptos que pueden cambiar el cálculo", {
        "key": "additional_exogena",
        "kind": "aclarar",
        "title": "Tu Exógena muestra conceptos adicionales al salario",
        "where": "Además de salarios, el Excel reporta saldos de cuentas, movimientos, tarjetas, compras, cesantías o deducciones.",
        "action": "Revisa las filas de tu Excel en Soportes, descarga los certificados bancarios correspondientes y contrasta esas casillas sobre el borrador base antes de firmar en MUISCA.",
        "route": None,
    }),
)


def _blocker_guidance(blocker):
    """Map a source blocker string into structured guidance."""
    for needle, item in BLOCKER_PATTERNS:
        if needle in blocker:
            return dict(item)
    return {
        "key": "source_blocker",
        "kind": "aclarar",
        "title": "Hay un punto por revisar en tus soportes",
        "where": blocker,
        "action": "Abre tus soportes y tu Excel de Exógena para contrastar las cifras directamente antes de presentar en MUISCA.",
        "route": None,
    }


def _format_list(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " y " + items[-1]


def _contextual_item(key, variant, intake):
    item = {"key": key, **CONTEXT_GUIDANCE[key][variant]}
    signals = (intake or {}).get("signals") or {}
    if key == "first" and variant == "boundary":
        clues = []
        if signals.get("prior_assets"):
            clues.append(f"patrimonio declarado anterior de {_money_cop(signals['prior_assets'])}")
        if signals.get("prior_refund"):
            clues.append(f"saldo a favor previo de {_money_cop(signals['prior_refund'])}")
        if clues:
            item["title"] = "Descarga tu declaración de renta anterior"
            item["where"] = f"Tu Exógena reporta {_format_list(clues)} (en DIAN → Diligenciar y presentar / Consultar declaraciones)."
            item["action"] = "Descarga ese Formulario 210 previo para verificar el patrimonio inicial, anticipos y saldo a favor; abajo ya dejamos ubicadas esas referencias para que las ajustes directamente en MUISCA."
    elif key == "other" and variant == "boundary":
        concepts = []
        if signals.get("electronic_benefit"):
            concepts.append(f"compras con factura electrónica susceptibles de beneficio ({_money_cop(signals['electronic_benefit'])})")
        payables = signals.get("third_party_payables") or signals.get("debts")
        if payables:
            concepts.append(f"saldos de cuentas por pagar reportados por terceros ({_money_cop(payables)}; verifica si corresponden a dinero a tu favor o a deudas)")
        if (intake or {}).get("additional"):
            concepts.append("rendimientos o conceptos adicionales en la Exógena")
        if concepts:
            item["where"] = f"En tu Exógena detectamos {_format_list(concepts)}, fuera del cálculo salarial simple."
            item["action"] = "Reúne los certificados tributarios de bancos y tarjetas, y parte del borrador base de abajo para completar o ajustar esas casillas directamente en MUISCA antes de firmar."
    return item


def _collect_context_guidance(facts, intake=None):
    """Collect actionable guidance and the first boundary reason from contexto answers."""
    boundaries = (
        ("resident", "yes", "Confirma tu residencia fiscal. Esta estimación cubre personas residentes fiscales en Colombia."),
        ("iva", "no", "Revisa en el RUT si eras responsable de IVA. Este cálculo cubre asalariados sin esa responsabilidad."),
        ("first", "yes", "Una declaración anterior cambia patrimonio inicial, saldo a favor y anticipo; abajo tienes el borrador base para ajustarlo en MUISCA."),
        ("other", "no", "Tus otros ingresos o beneficios ajustan casillas puntuales; abajo tienes el borrador base calculado con tus certificados laborales."),
    )
    first_reason = None
    guidance = []
    for key, expected, reason in boundaries:
        if facts[key] != expected:
            if first_reason is None:
                first_reason = reason
            variant = "unknown" if facts[key] == "unknown" else "boundary"
            guidance.append(_contextual_item(key, variant, intake))
    return first_reason, guidance


def _exogena_guidance(intake, gross, source_blockers):
    items = []
    if not intake:
        return items
    topes = intake.get("topes") or {}
    deposits = topes.get("deposits")
    ref_income = max(int(gross or 0), int(topes.get("gross") or 0))
    if deposits is not None and int(deposits) > limit(1400) and (ref_income == 0 or int(deposits) >= ref_income * 2):
        income_txt = f" frente a ingresos laborales de {_money_cop(str(ref_income))}" if ref_income else ""
        items.append({
            "key": "deposits_gap",
            "kind": "aclarar",
            "title": f"Justifica el origen de tus movimientos bancarios ({_money_cop(deposits)})",
            "where": f"Tu Exógena supera el tope de consignaciones ({_money_cop(str(limit(1400)))}){income_txt}. Eso obliga a declarar, pero no causa impuesto si demuestras que no fueron ingresos gravados propios.",
            "action": "Guarda los extractos de todo 2025 y los comprobantes de origen y destino (p. ej. envíos familiares, arriendo o gastos del hogar) para respaldar por escrito que no son ingresos propios antes de declarar en MUISCA.",
            "route": None,
        })
    rounding = intake.get("rounding_note")
    if rounding and not any("salarios del Excel" in blocker for blocker in source_blockers):
        items.append({
            "key": "wages_rounding",
            "kind": "nota",
            "title": "Diferencia menor a $ 1.000 entre Exógena y Formulario 220",
            "where": f"La Exógena reporta {_money_cop(rounding['reported'])} y tu certificado registra {_money_cop(rounding['certified'])} (diferencia de {_money_cop(rounding['gap'])}).",
            "action": "Corresponde a un ajuste menor a un millar que no bloquea la estimación; tenlo presente como respaldo al revisar la casilla 32.",
            "route": None,
        })
    return items


_CERT_INVALIDATING_BLOCKERS = ("otro titular o año", "salarios del Excel", "falta cotejar con un certificado")


def _draft_adjustments(facts, intake):
    signals = (intake or {}).get("signals") or {}
    topes = (intake or {}).get("topes") or {}
    items = []
    electronic_base = signals.get("electronic_benefit")
    if electronic_base:
        deduction = min(nearest_cent(Decimal(electronic_base) * Decimal("0.01")), 240 * UVT)
        items.append({
            "casillas": "28",
            "title": "Deducción del 1 % por compras con factura electrónica (base en casilla 299 de MUISCA)",
            "value": str(deduction),
            "base": str(electronic_base),
            "detail": (
                f"En MUISCA ingresas el total de compras elegibles en la casilla auxiliar 299 "
                f"(base reportada en Exógena: {_money_cop(electronic_base)}) y el sistema diligencia "
                f"automáticamente la casilla 28 con el 1 % ({_money_cop(str(deduction))}, tope 240 UVT = "
                f"{_money_cop(str(240 * UVT))}). Aplica solo por compras con factura electrónica pagadas "
                "por medio electrónico sin doble deducción (art. 336 num. 5 E.T.)."
            ),
        })
    if (intake or {}).get("additional") or facts.get("other") in ("yes", "unknown"):
        items.append({
            "casillas": "58 / 59",
            "title": "Intereses, rendimientos o cesantías (cédula general)",
            "value": None,
            "detail": (
                "Revisa tus certificados tributarios anuales de cuentas, CDTs o billeteras digitales: "
                "los rendimientos van en casilla 58 y el componente inflacionario no gravado autorizado para 2025 "
                "se descuenta como INCRNGO en casilla 59. Las cesantías consignadas o pagadas van según certificado del fondo."
            ),
        })
    deposits = topes.get("deposits")
    if (deposits is not None and int(deposits) > limit(1400)) or facts.get("other") in ("yes", "unknown"):
        items.append({
            "casillas": "32 vs. 112–115",
            "title": "Consignaciones o giros de terceros en tus cuentas",
            "value": None,
            "detail": (
                "Si recibiste dinero por cuenta de un tercero o envíos familiares destinados al arriendo y manutención del hogar "
                "(no salario ni ingreso propio), no suman en ingresos gravados de casilla 32; conserva extractos y comprobantes "
                "de origen y destino. Si hubo donaciones de capital, herencias o premios, revísalos en Ganancias Ocasionales (casillas 112–115)."
            ),
        })
    return items


def _draft_guide(facts, entries, source_blockers, intake):
    """Build a self-filing Formulario 210 baseline (Res. 000044/2024 y Res. Única 000227/2025) without prefilling unconfirmed fields."""
    if facts.get("resident") != "yes" or facts.get("iva") != "no" or not entries:
        return None
    if any(needle in blocker for blocker in source_blockers for needle in _CERT_INVALIDATING_BLOCKERS):
        return None
    if not all(key in entry for entry in entries for key in (*AMOUNT_FIELDS, "withholding")):
        return {
            "status": "needs_cert_fields",
            "route": "certificados",
            "title": "Confirma ingresos brutos, salud y pensión para ver tu borrador base",
            "summary": "Ya confirmaste tus salarios, pero falta confirmar ingresos brutos y aportes en el Formulario 220 para calcular las casillas base del Formulario 210.",
            "disclaimer": None,
            "lines": [],
            "adjustments": [],
        }
    amounts = {key: sum(int(entry[key]["value"]) for entry in entries) for key in (*AMOUNT_FIELDS, "withholding")}
    if amounts["health"] + amounts["pension"] > amounts["gross"]:
        return None
    signals = (intake or {}).get("signals") or {}
    topes = (intake or {}).get("topes") or {}
    rounding = (intake or {}).get("rounding_note")
    assets_confirmed = facts.get("assets")
    assets_reported = topes.get("assets") or signals.get("prior_assets")
    debts_confirmed = facts.get("debts")
    payables_signal = signals.get("third_party_payables") or signals.get("debts")
    calc_assets = int(assets_confirmed or 0)
    calc_debts = int(debts_confirmed or 0)
    base = calculate(**amounts, assets=calc_assets, debts=calc_debts)
    base_lines = base["lines"]
    has_patrimony = assets_confirmed is not None and debts_confirmed is not None
    liquid_value = str(max(0, calc_assets - calc_debts)) if has_patrimony else None
    missing_pat = [casilla for casilla, val in (("29", assets_confirmed), ("30", debts_confirmed)) if val is None]
    liquid_source = (
        "Calculado base"
        if has_patrimony
        else ("Pendiente casillas " + " y ".join(missing_pat) if len(missing_pat) > 1 else f"Pendiente casilla {missing_pat[0]}")
    )
    threshold_cop = _money_cop(str(1090 * UVT))
    rounding_txt = f" (en Exógena los salarios figuran en {_money_cop(rounding['reported'])} frente a {_money_cop(rounding['certified'])} del certificado)" if rounding else ""
    is_first_return = facts.get("first") == "yes"
    if is_first_return:
        advance_note = "25 % del impuesto neto (art. 807 E.T. para primera declaración), menos retenciones de casilla 132."
    elif facts.get("first") == "no":
        advance_note = (
            "Art. 807 E.T.: si declaras por segunda vez es 50 % y desde el tercer año 75 % del impuesto neto "
            "(o del promedio de los dos últimos años, a tu opción), menos retenciones de casilla 132."
            + (" Con impuesto base laboral en $ 0, al optar por este año el anticipo parte de $ 0." if base_lines["129"] == "0" else "")
        )
    else:
        advance_note = "Confirma en «Mi situación» si ya declaraste antes para determinar el porcentaje del art. 807 E.T. (25 %, 50 % o 75 %)."
    lines = [
        {
            "casilla": "29",
            "label": "Patrimonio bruto al 31 de diciembre",
            "value": assets_confirmed,
            "source": "Confirmado por ti" if assets_confirmed is not None else "Por confirmar",
            "note": (
                "Saldo patrimonial confirmado en «Bienes y deudas»."
                if assets_confirmed is not None
                else (
                    f"Referencia en Exógena / año anterior: {_money_cop(assets_reported)}. Verifica el saldo real de tus cuentas, bienes e inversiones al 31-12-2025 en «Bienes y deudas»."
                    if assets_reported
                    else "Suma tus cuentas bancarias, inmuebles, vehículos e inversiones al 31-12-2025 en «Bienes y deudas»."
                )
            ),
        },
        {
            "casilla": "30",
            "label": "Deudas al 31 de diciembre",
            "value": debts_confirmed,
            "source": "Confirmado por ti" if debts_confirmed is not None else "Por confirmar",
            "note": (
                "Deudas confirmadas en «Bienes y deudas»."
                if debts_confirmed is not None
                else (
                    f"La Exógena registra cuentas por pagar reportadas por terceros ({_money_cop(payables_signal)}); verifica en el archivo si corresponden a dinero que te deben (activo en casilla 29) o a una deuda tuya certificada al 31-12-2025."
                    if payables_signal
                    else "Confirma en «Bienes y deudas» el saldo vigente de créditos, hipotecas o tarjetas al 31-12-2025 (o $ 0 si no tenías)."
                )
            ),
        },
        {
            "casilla": "31",
            "label": "Total patrimonio líquido",
            "value": liquid_value,
            "source": liquid_source,
            "note": "Casilla 29 menos casilla 30 (mínimo $ 0).",
        },
        {
            "casilla": "32",
            "label": "Ingresos brutos por rentas de trabajo",
            "value": base_lines["32"],
            "source": "Confirmado F220",
            "note": f"Salarios y prestaciones confirmados en el Formulario 220{rounding_txt}.",
        },
        {
            "casilla": "33",
            "label": "INCRNGO · aportes obligatorios a salud y pensión",
            "value": base_lines["33"],
            "source": "Confirmado F220",
            "note": "Suma de aportes obligatorios de salud y pensión del trabajador.",
        },
        {
            "casilla": "36",
            "label": "Renta exenta laboral del 25 %",
            "value": base_lines["36"],
            "source": "Calculado base",
            "note": "25 % sobre el ingreso neto laboral (art. 206 num. 10 E.T., sujeto a topes legales).",
        },
        {
            "casilla": "111",
            "label": "Base gravable laboral (cédula general)",
            "value": base_lines["111"],
            "source": "Calculado base",
            "note": f"Si al sumar tus demás rentas la cédula general no supera 1.090 UVT ({threshold_cop}), el impuesto queda en $ 0.",
        },
        {
            "casilla": "129",
            "label": "Impuesto laboral base (antes de otros conceptos)",
            "value": base_lines["129"],
            "source": "Calculado base",
            "note": "Liquidado solo sobre tus certificados laborales confirmados.",
        },
    ]
    if signals.get("prior_refund") or facts.get("first") == "no":
        lines.append({
            "casilla": "131",
            "label": "Saldo a favor año anterior sin solicitud de devolución",
            "value": signals.get("prior_refund"),
            "source": "Reportado en Exógena" if signals.get("prior_refund") else "Verificar F210 previo",
            "note": (
                "Coteja tu Formulario 210 de 2024: puedes arrastrarlo aquí únicamente si no pediste devolución ni compensación."
                if signals.get("prior_refund") else "Si en 2024 tuviste saldo a favor y no solicitaste devolución, trasládalo desde el F210 anterior."
            ),
        })
    lines.extend([
        {
            "casilla": "132",
            "label": "Total retenciones en la fuente año gravable",
            "value": base_lines["132"],
            "source": "Confirmado F220",
            "note": "Retenciones practicadas en tus certificados laborales (agrega otras si tuviste rendimientos o servicios).",
        },
        {
            "casilla": "133",
            "label": "Anticipo para el año siguiente (base laboral)",
            "value": base_lines["133"] if is_first_return else None,
            "source": "Calculado base" if is_first_return else "Por confirmar",
            "note": advance_note,
        },
    ])
    summary = (
        f"Impuesto laboral base (casilla 129): {_money_cop(base_lines['129'])}"
        + (f" — tus ingresos laborales quedan por debajo de 1.090 UVT ({threshold_cop})" if base_lines["129"] == "0" else "")
        + f" · retenciones confirmadas (casilla 132): {_money_cop(base_lines['132'])}."
    )
    return {
        "status": "ready",
        "route": None,
        "title": "Tu borrador base para el Formulario 210 (para llenar en MUISCA)",
        "summary": summary,
        "disclaimer": (
            "Es un borrador de trabajo armado solo con lo confirmado en tu Formulario 220 y las pistas de tu Exógena; "
            "no liquida automáticamente intereses bancarios, patrimonio real al cierre ni beneficios adicionales."
        ),
        "lines": lines,
        "adjustments": _draft_adjustments(facts, intake),
    }


def project(facts, certificates, totals, source_blockers, intake=None):
    """Project the current AG 2025 step, obligation screen, estimate, and actionable guidance."""
    # An old confirmation remains valid for the labor summary. Tax calculations
    # require the three additional fields on every current certificate.
    entries = [doc["confirmed"] for doc in certificates] if totals else []
    has_gross = bool(entries) and all("gross" in entry for entry in entries)
    gross = str(sum(int(entry["gross"]["value"]) for entry in entries)) if has_gross else None
    screening = filing_screen(facts, gross if facts.get("other") == "no" else None, intake=intake)
    if source_blockers and screening["status"] == "sin_criterio_identificado":
        screening["status"] = "pendiente"
    result = {"facts": facts, "screening": screening, "estimate": None, "draft_guide": None,
              "step": "contexto", "reason": None, "guidance": []}
    if not totals:
        return result
    if not all(key in facts for key in QUESTION_GROUPS["contexto"]):
        return result
    first_reason, context_items = _collect_context_guidance(facts, intake=intake)
    blocker_items = [_blocker_guidance(item) for item in source_blockers]
    extra_items = _exogena_guidance(intake, gross, source_blockers)
    notes = [item for item in extra_items if item["kind"] == "nota"]
    priority = [item for item in extra_items if item["kind"] != "nota"]
    # Keep pending 'No sé' prompts first, followed by highest-impact action items, context boundaries, blockers, and minor notes.
    pending_ctx = [item for item in context_items if item["kind"] == "por_confirmar"]
    boundary_ctx = [item for item in context_items if item["kind"] != "por_confirmar"]
    all_guidance = [*pending_ctx, *priority, *boundary_ctx, *blocker_items, *notes]
    if first_reason is not None:
        return {**result, "step": "revisar", "reason": first_reason, "guidance": all_guidance,
                "draft_guide": _draft_guide(facts, entries, source_blockers, intake)}
    if source_blockers:
        return {**result, "step": "revisar", "reason": source_blockers[0],
                "guidance": [*priority, *blocker_items, *notes],
                "draft_guide": _draft_guide(facts, entries, source_blockers, intake)}
    if not has_gross:
        return {**result, "step": "certificados", "reason": "Confirma los ingresos brutos de cada certificado para revisar la obligación."}
    if facts.get("assets") is None:
        return {**result, "step": "bienes", "guidance": [dict(STEP_GUIDANCE["assets"])]}
    if screening["status"] == "pendiente":
        return {**result, "step": "movimientos", "guidance": [dict(STEP_GUIDANCE["movimientos"])]}
    if screening["status"] == "sin_criterio_identificado":
        return {**result, "step": "sin_criterio"}
    if not all(key in entry for entry in entries for key in AMOUNT_FIELDS):
        return {**result, "step": "certificados", "reason": "Confirma los aportes de salud y pensión de cada certificado para estimar el impuesto."}
    if facts.get("debts") is None:
        return {**result, "step": "bienes", "guidance": [dict(STEP_GUIDANCE["debts"])]}
    amounts = {key: sum(int(entry[key]["value"]) for entry in entries) for key in (*AMOUNT_FIELDS, "withholding")}
    assets, debts = int(facts["assets"]), int(facts["debts"])
    if amounts["health"] + amounts["pension"] > amounts["gross"]:
        return {**result, "step": "certificados", "reason": "Los aportes obligatorios superan los ingresos brutos. Revisa los certificados."}
    if debts > assets:
        return {
            **result,
            "step": "revisar",
            "reason": "Tus deudas superan tus bienes. Este cálculo necesita revisión para ese caso.",
            "guidance": [{
                "key": "debts_gt_assets",
                "kind": "fuera_de_alcance",
                "title": "Tus deudas superan el valor de tus bienes",
                "where": "Verifica con certificados tributarios al 31 de diciembre de 2025 los saldos de tus cuentas, bienes e inversiones y el saldo real de tus deudas.",
                "action": "Si hubo un error de cifra vuelve a «Bienes y deudas» para corregirlo; si realmente tus deudas superan tus bienes, lleva tus soportes y el resumen a revisión con un contador.",
                "route": "bienes",
            }],
        }
    return {**result, "step": "resultado", "estimate": calculate(**amounts, assets=assets, debts=debts)}
