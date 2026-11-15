import tempfile
import unittest
import zipfile
import io
import os
import subprocess
import sys
from pathlib import Path
from openpyxl import Workbook
from defusedxml.common import EntitiesForbidden
from exogena_reader import read_report


class ReportReaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "reporte.xlsx"
        self.w = Workbook()
        self.s = self.w.active
        self.s.title = "Reporte"
        self.s["A4"] = "Año al que se refiere la consulta:"
        self.s["C4"] = "2025"
        self.s.append([])
        for cell, value in {"A14": "NIT", "B14": "Nombre / Razón Social", "E14": "Detalle", "F14": "Valor"}.items():
            self.s[cell] = value
        self.s["E15"] = "Tope 1 - Ingresos"
        self.s["F15"] = 100
        self.s["E20"] = "Saldo cuentas bancarias (Titular Principal)"
        self.s["F20"] = 200
        self.s["H20"] = "Cuenta de prueba 123456"

    def tearDown(self):
        self.tmp.cleanup()

    def save_with_wrong_dimension(self):
        self.w.save(self.path)
        with zipfile.ZipFile(self.path) as source:
            contents = [(x, source.read(x.filename)) for x in source.infolist()]
        with zipfile.ZipFile(self.path, "w") as target:
            for info, data in contents:
                if info.filename == "xl/worksheets/sheet1.xml":
                    data = data.replace(b'<dimension ref="A4:H20"', b'<dimension ref="A1:H15"')
                target.writestr(info, data)

    def test_false_sheet_dimension_does_not_hide_later_rows(self):
        self.save_with_wrong_dimension()
        report = read_report(self.path)
        self.assertEqual(len(report["registros"]), 2)
        self.assertEqual(report["registros"][1]["fuente"]["valor"], "F20")
        self.assertEqual(report["registros"][1]["valor"], "200")

    def test_formula_is_not_presented_as_a_reported_value(self):
        self.s["F20"] = "=100+100"
        self.w.save(self.path)
        with self.assertRaisesRegex(ValueError, "fórmula"):
            read_report(self.path)

    def test_unknown_structure_fails_closed(self):
        self.s["E14"] = "Otro"
        self.w.save(self.path)
        with self.assertRaisesRegex(ValueError, "encabezado"):
            read_report(self.path)

    def test_columns_follow_headings_and_preserve_original_cells(self):
        self.s.delete_rows(14, 7)
        for cell, value in {
            "B14": "Detalle", "C14": "Valor", "D14": "Nombre / Razón Social",
            "E14": "NIT", "H14": "Uso en la declaración sugerida", "I14": "Información adicional",
            "B17": "Saldo cuentas bancarias (Titular Principal)", "C17": 42850000,
            "D17": "Entidad ficticia", "E17": "900.000.001-0", "H17": "Casilla 29",
            "I17": "Número de Cuenta / Documento: 00000000381 | Ahorros",
        }.items():
            self.s[cell] = value
        self.w.save(self.path)
        row = read_report(self.path)["registros"][0]
        self.assertEqual(row["reportante_nit"], "900000001")
        self.assertEqual(row["uso_sugerida"], "Casilla 29")
        self.assertIn("00000000381", row["informacion_adicional"])
        self.assertEqual(row["fuente"], {"hoja": "Reporte", "fila": 17, "detalle": "B17",
                                         "valor": "C17", "reportante": "D17", "reportante_nit": "E17",
                                         "uso_sugerida": "H17", "informacion_adicional": "I17"})

    def test_rejects_ambiguous_duplicate_header(self):
        self.s["I14"] = "  valor  "
        self.w.save(self.path)
        with self.assertRaisesRegex(ValueError, "encabezados duplicados"):
            read_report(self.path)

    def test_accepts_dian_dual_nit_layout_and_uso_declaracion_sugerida(self):
        self.s.delete_rows(14, 7)
        for cell, value in {
            "A7": "Identificación:", "C7": "1000000001",
            "A13": "Persona que reporta", "C13": "Información reportada",
            "A14": "NIT", "B14": "Nombre / Razón Social", "C14": "NIT",
            "D14": "Nombre/Razón Social reportada por el tercero", "E14": "Detalle",
            "F14": "Valor", "G14": "Uso declaración Sugerida", "H14": "Información  Adicional ",
            "E15": "Tope 1 - Ingresos", "F15": 15000000,
            "A16": "900000011", "B16": "Bosque Ejemplo SAS", "C16": "1000000001",
            "D16": "PERSONA DE PRUEBA", "E16": "Pagos por salarios (Concepto: 2276)",
            "F16": 12000000, "G16": "Tope 1: Ingresos brutos | R32 Ingresos brutos por rentas de trabajo",
            "A17": "900000001", "B17": "Entidad Ejemplo SA", "C17": "1000000001",
            "D17": "PERSONA DE PRUEBA", "E17": "Saldo cuentas bancarias (Titular Principal)",
            "F17": 500000, "G17": "Tope 2: Patrimonio | R29 Patrimonio Bruto",
            "H17": "Número de Cuenta / Documento: 00000000382 | Concepto Códigos Tributaria: *1* Cuenta de ahorro",
        }.items():
            self.s[cell] = value
        self.w.save(self.path)
        report = read_report(self.path)
        self.assertEqual(report["identificacion"], "1000000001")
        self.assertEqual(len(report["registros"]), 3)
        self.assertIsNone(report["registros"][0]["reportante_nit"])
        payroll, bank = report["registros"][1], report["registros"][2]
        self.assertEqual(payroll["reportante_nit"], "900000011")
        self.assertEqual(payroll["fuente"]["reportante_nit"], "A16")
        self.assertEqual(payroll["uso_sugerida"], "Tope 1: Ingresos brutos | R32 Ingresos brutos por rentas de trabajo")
        self.assertEqual(bank["reportante_nit"], "900000001")
        self.assertEqual(bank["fuente"]["informacion_adicional"], "H17")

    def test_rejects_duplicate_reporter_nit_without_third_party_header(self):
        self.s["C14"] = "NIT"
        self.s["D14"] = "Otro encabezado"
        self.w.save(self.path)
        with self.assertRaisesRegex(ValueError, "encabezados duplicados"):
            read_report(self.path)

    def test_xml_entity_expansion_is_rejected(self):
        self.s["E20"] = "SYNTHETIC_MARKER"
        self.w.save(self.path)
        with zipfile.ZipFile(self.path) as source:
            contents = [(x, source.read(x.filename)) for x in source.infolist()]
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as target:
            for info, data in contents:
                if info.filename == "xl/worksheets/sheet1.xml":
                    data = b'<!DOCTYPE worksheet [<!ENTITY injected "SYNTHETIC_EXPANSION">]>' + data.replace(b"SYNTHETIC_MARKER", b"&injected;")
                target.writestr(info, data)
        with self.assertRaises(EntitiesForbidden):
            read_report(output.getvalue())

    def test_refuses_to_read_when_xml_protection_disabled(self):
        self.w.save(self.path)
        env = {**os.environ, "OPENPYXL_DEFUSEDXML": "False", "PYTHONPATH": str(Path(__file__).parent)}
        code = "from exogena_reader import read_report; read_report(%r)" % str(self.path)
        result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("protección XML no está activa", result.stderr)

    def test_rejects_mixed_case_embedded_macro(self):
        self.w.save(self.path)
        with zipfile.ZipFile(self.path, "a") as target:
            target.writestr("xl/VbaPROJECT.Bin", b"not a real macro")
        with self.assertRaisesRegex(ValueError, "macros"):
            read_report(self.path)

    def test_rejects_formula_in_non_displayed_column(self):
        self.s["AZ20"] = '=1+1'
        self.w.save(self.path)
        with self.assertRaisesRegex(ValueError, "fórmula"):
            read_report(self.path)


if __name__ == "__main__":
    unittest.main()
