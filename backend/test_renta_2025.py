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
