import unittest

import renta_2025 as tax


class Renta2025Tests(unittest.TestCase):
    def test_obligation_exact_limits_and_unknown_are_distinct(self):
        income = tax.limit(1400)
        assets = tax.limit(4500)
        self.assertEqual((income, assets), (6_971_900_000, 22_409_600_000))
        facts = {"resident": "yes", "iva": "no", "assets": str(assets),
                 "card": str(income), "spend": str(income), "deposits": str(income)}
        self.assertEqual(tax.filing_screen(facts, str(income - 1))["status"], "sin_criterio_identificado")
        self.assertEqual(tax.filing_screen(facts, str(income))["status"], "criterio_identificado")
        for key, amount in (("card", income), ("spend", income), ("deposits", income), ("assets", assets)):
            with self.subTest(key=key):
                self.assertEqual(tax.filing_screen({**facts, key: str(amount + 1)}, None)["status"], "criterio_identificado")
                self.assertEqual(tax.filing_screen({**facts, key: None}, str(income - 1))["status"], "pendiente")
        self.assertEqual(tax.filing_screen({**facts, "resident": "unknown"}, str(income))["status"], "pendiente")

    def test_first_return_example_applies_advance_and_retention_in_their_own_lines(self):
        result = tax.calculate(12_000_000_000, 480_000_000, 480_000_000, 100_000_000, 5_000_000_000, 0)
        self.assertEqual(result["kind"], "a_pagar")
        self.assertEqual(result["lines"]["33"], "960000000")
        self.assertEqual(result["lines"]["36"], "2760000000")
        self.assertEqual(result["lines"]["111"], "8280000000")
        self.assertEqual(result["lines"]["129"], "541862710")
        self.assertEqual(result["lines"]["133"], "35465678")
        self.assertEqual(result["amount"], "477328388")
        self.assertNotIn("136", result["lines"])

    def test_bracket_boundary_and_annual_exemption_cap(self):
        self.assertEqual(tax.income_tax(1090 * tax.UVT), 0)
        self.assertEqual(tax.income_tax(1090 * tax.UVT + 100), 19)
        self.assertEqual(tax.income_tax(1700 * tax.UVT), 577_170_410)
        self.assertEqual(tax.income_tax(1700 * tax.UVT + 100), 116 * tax.UVT + 28)
        result = tax.calculate(30_000_000_000, 0, 0, 0, 0, 0)
        self.assertEqual(result["lines"]["36"], str(tax.limit(790)))

    def test_empty_amounts_are_not_replaced_with_zero(self):
        self.assertEqual(tax.validate_answers("bienes", {"assets": "", "debts": "0"}), {"assets": None, "debts": "0"})
        with self.assertRaises(ValueError):
            tax.validate_answers("movimientos", {"card": "", "spend": "0", "deposits": 0})

    def test_obligation_can_be_reviewed_before_contributions_are_known(self):
        facts = {"resident": "yes", "iva": "no", "first": "yes", "other": "no", "assets": "0",
                 "debts": "0", "card": "0", "spend": "0", "deposits": "0"}
        totals = {"wages": "4500000000"}
        certificate = {"confirmed": {"gross": {"value": totals["wages"]}}}
        self.assertEqual(tax.project(facts, [certificate], totals, [])["step"], "sin_criterio")
        with_conflict = tax.project(facts, [certificate], totals, ["Hay evidencia por aclarar."])
        self.assertEqual(with_conflict["screening"]["status"], "pendiente")
        certificate["confirmed"]["gross"]["value"] = "7000000000"
        needs_contributions = tax.project(facts, [certificate], totals, [])
        self.assertEqual(needs_contributions["screening"]["status"], "criterio_identificado")
        self.assertEqual(needs_contributions["step"], "certificados")
        self.assertIsNone(needs_contributions["estimate"])

    def test_all_unknown_contexto_returns_all_where_guides_and_pending_kinds(self):
        facts = {"resident": "unknown", "iva": "unknown", "first": "unknown", "other": "unknown"}
        totals = {"wages": "4500000000"}
        certificate = {"confirmed": {"gross": {"value": totals["wages"]}}}
        projected = tax.project(facts, [certificate], totals, [])
        self.assertEqual(projected["step"], "revisar")
        self.assertEqual([item["key"] for item in projected["guidance"]], ["resident", "iva", "first", "other"])
        self.assertTrue(all(item["kind"] == "por_confirmar" for item in projected["guidance"]))
        self.assertIn("casilla 53", next(item for item in projected["guidance"] if item["key"] == "iva")["where"])

    def test_mixed_boundaries_blockers_and_empty_amounts_attach_guidance(self):
        facts = {"resident": "unknown", "iva": "no", "first": "no", "other": "unknown"}
        totals = {"wages": "4500000000"}
        certificate = {"confirmed": {"gross": {"value": totals["wages"]}}}
        projected = tax.project(
            facts,
            [certificate],
            totals,
            ["Los pagos por salarios del Excel y los certificados necesitan una aclaración antes de calcular."],
        )
        self.assertEqual(projected["step"], "revisar")
        by_key = {item["key"]: item for item in projected["guidance"]}
        self.assertEqual(by_key["resident"]["kind"], "por_confirmar")
        self.assertEqual(by_key["first"]["kind"], "fuera_de_alcance")
        self.assertEqual(by_key["wages_mismatch"]["kind"], "aclarar")
        self.assertIn("miles", by_key["wages_mismatch"]["where"])

        ready_context = {"resident": "yes", "iva": "no", "first": "yes", "other": "no"}
        needs_assets = tax.project(ready_context, [certificate], totals, [])
        self.assertEqual(needs_assets["step"], "bienes")
        self.assertEqual(needs_assets["guidance"][0]["route"], "bienes")

        needs_movs = tax.project({**ready_context, "assets": "1000000"}, [certificate], totals, [])
        self.assertEqual(needs_movs["step"], "movimientos")
        self.assertEqual(needs_movs["guidance"][0]["route"], "movimientos")

    def test_exogena_signals_and_thousand_rounding_produce_concrete_nonblocking_guidance(self):
        import annual
        facts = {"resident": "yes", "iva": "no", "first": "no", "other": "yes"}
        preview = {
            "state": "disponible",
            "report_id": "r1",
            "payroll": [{"nit": "900111222", "name": "Empresa Ejemplo", "rows": [{"value": "12500397", "cents": "1250039700", "cell": "F36"}]}],
            "additional": [],
            "topes": {"gross": "1450039700", "deposits": "15500000000"},
            "signals": {"prior_assets": "9500000000", "prior_refund": "1500000", "third_party_payables": "420088700", "electronic_benefit": "1500000000"},
            "bank_rows": 1,
        }
        certs = [{"extracted": {}, "confirmed": {"issuer_nit": {"value": "900111222"}, "wages": {"value": "1250000000"}, "gross": {"value": "1450000000"}}}]
        blockers, rounding = annual._collect_tax_blockers(preview, certs, facts, {"comparable": False})
        self.assertEqual(blockers, [])
        self.assertEqual(rounding["gap"], "39700")

        projected = tax.project(facts, certs, {"wages": "1250000000"}, blockers, intake={**preview, "rounding_note": rounding})
        self.assertTrue(projected["screening"]["exogena_met"])
        by_key = {item["key"]: item for item in projected["guidance"]}
        self.assertIn("deposits_gap", by_key)
        self.assertIn("155.000.000", by_key["deposits_gap"]["title"])
        self.assertIn("95.000.000", by_key["first"]["where"])
        self.assertIn("15.000.000", by_key["other"]["where"])
        self.assertEqual(by_key["wages_rounding"]["kind"], "nota")

        # True material discrepancies (>= 1,000 pesos) still block calculation.
        big_preview = {**preview, "payroll": [{"nit": "900111222", "name": "Empresa Ejemplo", "rows": [{"value": "19500000", "cents": "1950000000", "cell": "F36"}]}]}
        big_blockers, big_rounding = annual._collect_tax_blockers(big_preview, certs, facts, {"comparable": False})
        self.assertEqual(len(big_blockers), 1)
        self.assertIsNone(big_rounding)

    def test_self_filing_draft_guide_populates_concrete_casillas_and_handles_missing_fields(self):
        import annual
        facts = {"resident": "yes", "iva": "no", "first": "no", "other": "yes"}
        intake = {
            "state": "disponible",
            "report_id": "r_synth",
            "payroll": [],
            "additional": [{"detail": "Rendimientos financieros", "cell": "F25"}],
            "topes": {"gross": "2400000000", "deposits": "9500000000"},
            "signals": {"prior_assets": "8500000000", "prior_refund": "1500000", "third_party_payables": "320000000", "electronic_benefit": "1000000000"},
            "bank_rows": 1,
        }
        # Cuentas por pagar reportadas por terceros en Exógena nunca se asumen como deuda confirmada.
        preview = annual.exogena_preview({"workflow": "exogena", "year": "2025"}, {
            "id": "r_exp", "extracted": {"titular_coincide": True, "anio": "2025", "registros": [
                {"detalle": "Cuentas por pagar de clientes (Concepto: 1009)", "valor": "3200000", "fuente": {"fila": 17, "valor": "F17"}}
            ]}
        })
        self.assertEqual(preview["signals"].get("third_party_payables"), "320000000")
        self.assertNotIn("debts", preview["signals"])

        partial_cert = [{"extracted": {}, "confirmed": {"issuer_nit": {"value": "900111222"}, "wages": {"value": "2000000000"}, "gross": {"value": "2400000000"}}}]
        missing_guide = tax.project(facts, partial_cert, {"wages": "2000000000"}, [], intake=intake)["draft_guide"]
        self.assertEqual(missing_guide["status"], "needs_cert_fields")
        self.assertEqual(missing_guide["route"], "certificados")

        full_cert = [{
            "id": "d1", "kind": "employment_first", "name": "f220.pdf", "extracted": {},
            "confirmed": {
                "issuer_nit": {"value": "900111222", "page": 1},
                "wages": {"value": "2000000000", "page": 1},
                "gross": {"value": "2400000000", "page": 1},
                "health": {"value": "80000000", "page": 1},
                "pension": {"value": "80000000", "page": 1},
                "withholding": {"value": "50000000", "page": 1},
            },
        }]
        projected = tax.project(facts, full_cert, {"wages": "2000000000", "withholding": "50000000"}, [], intake=intake)
        self.assertEqual(projected["step"], "revisar")
        self.assertIsNone(projected["estimate"])
        draft = projected["draft_guide"]
        self.assertEqual(draft["status"], "ready")
        by_line = {item["casilla"]: item for item in draft["lines"]}
        # Campo vacío sigue pendiente: ni patrimonio previo, ni $ 0 base ni anticipo posterior se rellenan sin confirmar.
        self.assertIsNone(by_line["29"]["value"])
        self.assertIn("85.000.000", by_line["29"]["note"])
        self.assertIsNone(by_line["30"]["value"])
        self.assertIn("3.200.000", by_line["30"]["note"])
        self.assertIsNone(by_line["31"]["value"])
        self.assertIsNone(by_line["133"]["value"])
        self.assertIn("50 %", by_line["133"]["note"])
        self.assertEqual(by_line["32"]["value"], "2400000000")
        self.assertEqual(by_line["33"]["value"], "160000000")
        self.assertEqual(by_line["129"]["value"], "0")
        self.assertEqual(by_line["131"]["value"], "1500000")
        self.assertEqual(by_line["132"]["value"], "50000000")

        confirmed_projected = tax.project(
            {**facts, "first": "yes", "assets": "9000000000", "debts": "1200000000"},
            [{**full_cert[0], "confirmed": {**full_cert[0]["confirmed"], "gross": {"value": "12000000000", "page": 1}, "withholding": {"value": "100000000", "page": 1}}}],
            {"wages": "12000000000", "withholding": "100000000"}, [], intake=intake,
        )
        confirmed_lines = {item["casilla"]: item for item in confirmed_projected["draft_guide"]["lines"]}
        self.assertEqual(confirmed_lines["29"]["value"], "9000000000")
        self.assertEqual(confirmed_lines["30"]["value"], "1200000000")
        self.assertEqual(confirmed_lines["31"]["value"], "7800000000")
        self.assertIsNotNone(confirmed_lines["133"]["value"])

        repeat_taxed = tax.project(
            {**facts, "first": "no"},
            [{**full_cert[0], "confirmed": {**full_cert[0]["confirmed"], "gross": {"value": "12000000000", "page": 1}, "withholding": {"value": "100000000", "page": 1}}}],
            {"wages": "12000000000", "withholding": "100000000"}, [], intake=intake,
        )
        repeat_lines = {item["casilla"]: item for item in repeat_taxed["draft_guide"]["lines"]}
        self.assertNotEqual(repeat_lines["129"]["value"], "0")
        self.assertIsNone(repeat_lines["133"]["value"])

        adj_by_casilla = {item["casillas"]: item for item in draft["adjustments"]}
        self.assertEqual(adj_by_casilla["28"]["value"], "10000000")
        self.assertEqual(adj_by_casilla["28"]["base"], "1000000000")
        self.assertIn("299", adj_by_casilla["28"]["detail"])
        self.assertIn("58 / 59", adj_by_casilla)
        self.assertIn("32 vs. 112–115", adj_by_casilla)

        snap = {
            "case": {"year": "2025"},
            "exogena_comparison": {"comparable": False, "difference": "0"},
            "annual": {"profile": "one", "totals": {"wages": "2000000000", "withholding": "50000000"},
                       "certificates": full_cert, "intake": intake, "tax": projected},
        }
        html_doc = annual.report(snap, lambda raw: f"$ {int(raw) // 100}").decode("utf-8")
        self.assertIn("Borrador base laboral del Formulario 210", html_doc)
        self.assertIn("<td>29</td><td>Por confirmar</td>", html_doc)
        self.assertIn("Casilla 28", html_doc)

        blocked = tax.project(facts, full_cert, {"wages": "2000000000", "withholding": "50000000"},
                              ["El Excel guardado corresponde a otro titular o año."], intake=intake)
        self.assertIsNone(blocked["draft_guide"])
