"""Focused extraction regressions, using only synthetic PDFs in temporary storage."""
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfWriter
from reportlab.pdfgen import canvas

from extraction import cents, extract, extract_f210_preliminar


class ExtractionSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='renta-extraction-synthetic-')
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def pdf(self, pages):
        path = self.root / 'synthetic.pdf'
        doc = canvas.Canvas(str(path), pagesize=(612, 792))
        for lines in pages:
            for i, line in enumerate(lines):
                doc.drawString(44, 700 - 25 * i, line)
            doc.showPage()
        doc.save()
        return path

    def test_blank_label_never_borrows_number_from_next_line(self):
        path = self.pdf([['Saldo de la cuenta:', '42.850.000,00']])
        result = extract(path, self.root)
        self.assertEqual(result['state'], 'requiere_transcripcion')
        self.assertIsNone(result['fields']['balance']['value'])
        self.assertIsNone(result['fields']['balance']['page'])

    def test_single_valid_value_has_original_page_and_bounds(self):
        path = self.pdf([['Sin saldo en esta página'], ['Saldo de la cuenta: 42.850.000,00']])
        field = extract(path, self.root)['fields']['balance']
        self.assertEqual(field['value'], '4285000000')
        self.assertEqual(field['page'], 2)
        self.assertEqual(len(field['bbox']), 4)

    def test_grouped_identity_is_extracted_without_losing_original_text(self):
        path = self.pdf([['Identificación: 1.000.000.001']])
        field = extract(path, self.root)['fields']['identity']
        self.assertEqual(field['raw'], '1.000.000.001')
        self.assertEqual(field['value'], '1000000001')
        self.assertEqual(field['page'], 1)

    def test_repeated_label_on_different_pages_is_ambiguous(self):
        path = self.pdf([['Saldo de la cuenta: 10.000,00'], ['Saldo de la cuenta: 20.000,00']])
        field = extract(path, self.root)['fields']['balance']
        self.assertEqual(field['method'], 'ambiguo')
        self.assertIsNone(field['value'])
        self.assertIsNone(field['page'])

    def test_permission_encryption_is_rejected_without_claiming_password(self):
        path = self.root / 'permission-encrypted.pdf'
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        writer.encrypt(user_password='', owner_password='synthetic-owner-password')
        with path.open('wb') as out:
            writer.write(out)
        with self.assertRaisesRegex(ValueError, 'cifrado o con restricciones') as error:
            extract(path, self.root)
        self.assertNotIn('contraseña', str(error.exception))

    def test_deep_graph_fails_closed_instead_of_skipping_nested_actions(self):
        from pypdf.generic import DictionaryObject, NameObject, TextStringObject
        path = self.root / 'deep.pdf'
        writer = PdfWriter(); writer.add_blank_page(width=612, height=792)
        node = DictionaryObject({NameObject('/JS'): TextStringObject('synthetic')})
        for _ in range(70):
            node = DictionaryObject({NameObject('/Nested'): node})
        writer._root_object[NameObject('/SyntheticTree')] = node
        with path.open('wb') as out:
            writer.write(out)
        with self.assertRaisesRegex(ValueError, 'demasiado complejo'):
            extract(path, self.root)

    def test_nested_action_below_depth_limit_is_still_rejected(self):
        from pypdf.generic import DictionaryObject, NameObject, TextStringObject
        path = self.root / 'nested.pdf'
        writer = PdfWriter(); writer.add_blank_page(width=612, height=792)
        node = DictionaryObject({NameObject('/JS'): TextStringObject('synthetic')})
        for _ in range(18):
            node = DictionaryObject({NameObject('/Nested'): node})
        writer._root_object[NameObject('/SyntheticTree')] = node
        with path.open('wb') as out:
            writer.write(out)
        with self.assertRaisesRegex(ValueError, 'acciones'):
            extract(path, self.root)

    def test_eight_level_tagged_pdf_without_active_content_is_accepted(self):
        from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject
        path = self.root / 'tagged.pdf'
        writer = PdfWriter(); writer.add_blank_page(width=612, height=792)
        node = DictionaryObject({NameObject('/S'): NameObject('/P'), NameObject('/T'): TextStringObject('Celda')})
        for tag in ('/TD', '/TR', '/TBody', '/Table', '/Sect', '/Part', '/Document'):
            node = DictionaryObject({NameObject('/S'): NameObject(tag), NameObject('/K'): ArrayObject([node])})
        writer._root_object[NameObject('/StructTreeRoot')] = DictionaryObject({NameObject('/K'): ArrayObject([node])})
        with path.open('wb') as out:
            writer.write(out)
        self.assertEqual(extract(path, self.root)['state'], 'requiere_transcripcion')

    def test_external_uri_action_is_rejected(self):
        from pypdf.generic import DictionaryObject, NameObject, TextStringObject
        path = self.root / 'external.pdf'
        writer = PdfWriter(); writer.add_blank_page(width=612, height=792)
        writer._root_object[NameObject('/SyntheticLink')] = DictionaryObject({NameObject('/S'): NameObject('/URI'), NameObject('/URI'): TextStringObject('https://example.test')})
        with path.open('wb') as out:
            writer.write(out)
        with self.assertRaisesRegex(ValueError, 'acciones'):
            extract(path, self.root)

    def test_parent_named_branch_cannot_hide_an_action(self):
        from pypdf.generic import DictionaryObject, NameObject, TextStringObject
        path = self.root / 'parent-action.pdf'
        writer = PdfWriter(); writer.add_blank_page(width=612, height=792)
        branch = DictionaryObject({NameObject('/JS'): TextStringObject('synthetic')})
        writer._root_object[NameObject('/SyntheticTree')] = DictionaryObject({NameObject('/Parent'): branch})
        with path.open('wb') as out:
            writer.write(out)
        with self.assertRaisesRegex(ValueError, 'acciones'):
            extract(path, self.root)

    def test_viewer_fit_open_action_array_passes_while_dict_open_action_fails(self):
        from pypdf.generic import ArrayObject, DictionaryObject, NameObject
        safe_path = self.root / 'viewer-fit.pdf'
        writer = PdfWriter()
        page = writer.add_blank_page(width=612, height=792)
        writer._root_object[NameObject('/OpenAction')] = ArrayObject([page.indirect_reference, NameObject('/Fit')])
        with safe_path.open('wb') as out:
            writer.write(out)
        self.assertEqual(extract(safe_path, self.root)['state'], 'requiere_transcripcion')

        unsafe_path = self.root / 'named-open-action.pdf'
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        writer._root_object[NameObject('/OpenAction')] = DictionaryObject({NameObject('/S'): NameObject('/Named'), NameObject('/N'): NameObject('/Print')})
        with unsafe_path.open('wb') as out:
            writer.write(out)
        with self.assertRaisesRegex(ValueError, 'acciones'):
            extract(unsafe_path, self.root)

    def test_f210_preliminar_reads_synthetic_muisca_layout_and_rejects_unfamiliar(self):
        muisca = self.root / 'f210-muisca.pdf'
        doc = canvas.Canvas(str(muisca), pagesize=(612, 792))
        doc.setFont('Helvetica', 8)
        def put_right(x1, y_top, text):
            doc.drawRightString(x1, 792 - y_top - 6.0, text)
        doc.drawString(392.0, 792 - 32.7 - 6.0, 'PRIVADA')
        doc.drawString(33.8, 792 - 78.8 - 6.0, 'Espacio reservado para la DIAN')
        for x, ch in ((67.9, '2'), (78.6, '0'), (89.4, '2'), (100.1, '5')):
            doc.drawString(x, 792 - 63.1 - 6.0, ch)
        doc.drawString(480.7, 792 - 73.6 - 6.0, '20259990001112')
        for i, ch in enumerate('1000000001'):
            doc.drawString(86.7 + i * 10.9, 792 - 170.1 - 6.0, ch)
        put_right(252.0, 192.2, '90,000,000')
        put_right(411.0, 192.2, '5,000,000')
        put_right(590.0, 192.2, '85,000,000')
        put_right(230.0, 216.2, '70,000,000')
        put_right(590.0, 216.2, '0')
        put_right(230.0, 240.2, '5,600,000')
        put_right(590.0, 252.2, '0')
        put_right(590.0, 576.2, '0')
        put_right(590.0, 600.2, '0')
        put_right(590.0, 612.2, '1,200,000')
        put_right(451.0, 648.2, '0')
        put_right(590.0, 648.2, '1,200,000')
        doc.save()

        parsed = extract_f210_preliminar(muisca)
        self.assertEqual(parsed['state'], 'datos_extraidos')
        self.assertEqual(parsed['anio'], '2025')
        self.assertEqual(parsed['formulario'], '20259990001112')
        self.assertEqual(parsed['identificacion'], '1000000001')
        self.assertEqual(parsed['values']['assets'], '9000000000')
        self.assertEqual(parsed['values']['debts'], '500000000')
        self.assertEqual(parsed['values']['gross'], '7000000000')
        self.assertEqual(parsed['values']['contributions'], '560000000')
        self.assertEqual(parsed['values']['withholding'], '120000000')
        self.assertEqual(parsed['values']['balance_kind'], 'a_favor')
        self.assertEqual(parsed['values']['balance'], '120000000')

        custom = self.root / 'f210-custom.pdf'
        doc2 = canvas.Canvas(str(custom), pagesize=(500, 700))
        doc2.drawString(40, 650, 'PRIVADA')
        doc2.save()
        fallback = extract_f210_preliminar(custom)
        self.assertEqual(fallback['state'], 'requiere_manual')
        self.assertEqual(fallback['values'], {})

    def test_anglo_bank_decimals_with_thousands_parse_while_ambiguous_fail(self):
        self.assertEqual(cents('250,420.55'), '25042055')
        self.assertEqual(cents('4,120,310.99'), '412031099')
        for invalid in ('42,850,000', '1.23', '-1.000,00'):
            with self.assertRaises(ValueError):
                cents(invalid)

    def test_sap_f220_positional_layout_extracts_fields_and_rejects_mismatched_sum(self):
        def build_sap_f220(filename, total_override=None):
            pdf_path = self.root / filename
            doc = canvas.Canvas(str(pdf_path), pagesize=(609, 791))
            doc.setFont('Helvetica', 12)
            doc.drawString(301.3, 791 - 44.0, '2025')
            doc.setFont('Helvetica', 9)
            for idx, digit in enumerate('900000001'):
                doc.drawString(25.6 + idx * 10.5, 791 - 94.0, digit)
            doc.drawString(178.6, 791 - 94.0, '2')
            doc.setFont('Helvetica', 8)
            doc.drawString(36.5, 791 - 133.0, '13')
            doc.drawString(67.8, 791 - 133.0, '1000000001')
            doc.drawString(229.3, 791 - 133.0, 'APELLIDO')
            doc.drawString(320.0, 791 - 133.0, 'SINTETICO')

            block1 = ['0,00'] * 17
            block1[0] = '12.000.000,00'   # casilla 36 salarios
            block1[6] = '1.500.000,00'    # casilla 42 prestaciones
            block1[11] = '600.000,00'     # casilla 47 cesantias pagadas -> otros_conceptos
            block1[16] = total_override or '14.100.000,00'  # casilla 52 total bruto
            for i, val in enumerate(block1):
                doc.drawRightString(587.1, 791 - (178.0 + i * 12.05), val)

            block2 = ['0,00'] * 8
            block2[0] = '480.000,00'      # casilla 53 salud
            block2[1] = '480.000,00'      # casilla 54 pension
            block2[6] = '2.000.000,00'    # casilla 59 promedio 6 meses (no entra a scope)
            block2[7] = '0,00'            # casilla 60 retencion
            for i, val in enumerate(block2):
                doc.drawRightString(587.1, 791 - (393.0 + i * 12.05), val)

            doc.drawString(143.7, 791 - 494.0, 'De acuerdo con el artículo 10 del Decreto Reglamentario 836 de 1991, este Certificado es válido sin la firma autógrafa.')
            doc.showPage()
            doc.save()
            return pdf_path

        valid = build_sap_f220('sap-f220-valid.pdf')
        parsed = extract(valid, self.root, employment=True)
        self.assertEqual(parsed['state'], 'datos_extraidos')
        self.assertEqual(parsed['fields']['identity']['value'], '1000000001')
        self.assertEqual(parsed['fields']['year']['value'], '2025')
        self.assertEqual(parsed['fields']['issuer_nit']['value'], '900000001')
        self.assertEqual(parsed['fields']['wages']['value'], '1200000000')
        self.assertEqual(parsed['fields']['gross']['value'], '1410000000')
        self.assertEqual(parsed['fields']['health']['value'], '48000000')
        self.assertEqual(parsed['fields']['pension']['value'], '48000000')
        self.assertEqual(parsed['fields']['withholding']['value'], '0')
        self.assertEqual([item['line'] for item in parsed['otros_conceptos']], ['47'])

        invalid = build_sap_f220('sap-f220-bad-sum.pdf', total_override='99.000.000,00')
        rejected = extract(invalid, self.root, employment=True)
        self.assertEqual(rejected['state'], 'requiere_transcripcion')
        self.assertEqual(rejected['fields']['gross']['method'], 'no_detectado')

        two_row_nit = self.root / 'sap-f220-two-row-nit.pdf'
        doc2 = canvas.Canvas(str(two_row_nit), pagesize=(609, 791))
        doc2.setFont('Helvetica', 12)
        doc2.drawString(301.3, 791 - 44.0, '2025')
        doc2.setFont('Helvetica', 9)
        for idx, digit in enumerate('1234'):
            doc2.drawString(30.0 + idx * 12.0, 791 - 76.0, digit)
        for idx, digit in enumerate('900000001'):
            doc2.drawString(25.6 + idx * 10.5, 791 - 94.0, digit)
        doc2.drawString(178.6, 791 - 94.0, '2')
        doc2.setFont('Helvetica', 8)
        doc2.drawString(67.8, 791 - 133.0, '1000000001')
        block1 = ['0,00'] * 17
        block1[0] = '12.000.000,00'
        block1[16] = '12.000.000,00'
        for i, val in enumerate(block1):
            doc2.drawRightString(587.1, 791 - (178.0 + i * 12.05), val)
        block2 = ['0,00'] * 8
        block2[0] = '480.000,00'
        block2[1] = '480.000,00'
        for i, val in enumerate(block2):
            doc2.drawRightString(587.1, 791 - (393.0 + i * 12.05), val)
        doc2.drawString(143.7, 791 - 494.0, 'De acuerdo con el artículo 10 del Decreto Reglamentario 836 de 1991, este Certificado es válido sin la firma autógrafa.')
        doc2.showPage()
        doc2.save()
        split_nit_res = extract(two_row_nit, self.root, employment=True)
        self.assertEqual(split_nit_res['state'], 'requiere_transcripcion')
        self.assertIsNone(split_nit_res['fields']['issuer_nit']['value'])
        self.assertEqual(split_nit_res['fields']['issuer_nit']['method'], 'no_detectado')

    def test_bank_annual_certificate_and_savings_extracto_keep_absent_fields_undetected(self):
        cert = self.root / 'bank-annual-cert.pdf'
        c = canvas.Canvas(str(cert), pagesize=(612, 792))
        c.setFont('Helvetica', 10)
        c.drawString(382, 792 - 78, 'CERTIFICADO ANUAL DE RETENCIÓN EN LA')
        c.drawString(398, 792 - 90, 'FUENTE E INFORMACIÓN ADICIONAL')
        c.drawString(500, 792 - 110, 'Año Gravable')
        c.setFont('Helvetica', 12)
        c.drawString(520, 792 - 140, '2025')
        c.setFont('Helvetica', 9)
        c.drawString(450, 792 - 145, '2026')
        c.drawString(104, 792 - 183, 'Agente Retenedor')
        c.drawString(344, 792 - 183, 'NIT')
        c.drawString(518, 792 - 183, 'D.V')
        c.drawString(106, 792 - 200, 'Entidad Sintética S.A.')
        c.drawString(330, 792 - 200, '900000001')
        c.drawString(523, 792 - 200, '2')
        c.drawString(477, 792 - 318, 'Número de Identificación')
        c.drawString(503, 792 - 335, '1000000001')
        c.drawString(105, 792 - 360, 'Saldo Disponible')
        c.drawString(530, 792 - 360, 'A Diciembre 31')
        c.drawString(29, 792 - 380, 'Saldo Cuenta Ahorros / Depósito de Bajo Monto*')
        c.drawString(545, 792 - 380, '$ 42,850,000.00')
        c.drawString(29, 792 - 420, 'Saldo Tarjeta De Crédito')
        c.drawString(545, 792 - 420, '$ 1,200,000.00')
        c.showPage()
        c.save()

        cert_res = extract(cert, self.root)
        self.assertEqual(cert_res['state'], 'requiere_transcripcion')
        self.assertEqual(cert_res['fields']['identity']['value'], '1000000001')
        self.assertEqual(cert_res['fields']['year']['value'], '2025')
        self.assertEqual(cert_res['fields']['issuer_nit']['value'], '900000001')
        self.assertEqual(cert_res['fields']['date']['value'], '2025-12-31')
        self.assertEqual(cert_res['fields']['balance']['value'], '4285000000')
        for missing in ('account', 'currency', 'ownership', 'concept'):
            self.assertEqual(cert_res['fields'][missing]['method'], 'no_detectado')

        stmt = self.root / 'bank-savings-stmt.pdf'
        s = canvas.Canvas(str(stmt), pagesize=(612, 792))
        for page_num in (1, 2):
            s.setFont('Helvetica', 9)
            s.drawString(407, 792 - 75, 'ESTADO DE CUENTA')
            s.drawString(332, 792 - 93, 'DESDE: 2025/09/30 HASTA: 2025/12/31')
            s.drawString(332, 792 - 110, 'CUENTA DE AHORROS')
            s.drawString(332, 792 - 127, 'NÚMERO 8000003812')
            if page_num == 1:
                s.drawString(288, 792 - 308, 'RESUMEN')
                s.drawString(45, 792 - 366, 'SALDO ACTUAL')
                s.drawString(220, 792 - 366, '$ 42,850,000.00')
                s.drawString(330, 792 - 366, 'RETEFUENTE $ .00')
            s.showPage()
        s.save()

        stmt_res = extract(stmt, self.root)
        self.assertEqual(stmt_res['state'], 'requiere_transcripcion')
        self.assertEqual(stmt_res['fields']['year']['value'], '2025')
        self.assertEqual(stmt_res['fields']['date']['value'], '2025-12-31')
        self.assertEqual(stmt_res['fields']['account']['value'], '8000003812')
        self.assertEqual(stmt_res['fields']['balance']['value'], '4285000000')
        for missing in ('identity', 'currency', 'ownership', 'concept'):
            self.assertEqual(stmt_res['fields'][missing]['method'], 'no_detectado')

        client_nit_cert = self.root / 'bank-client-nit-only.pdf'
        cn = canvas.Canvas(str(client_nit_cert), pagesize=(612, 792))
        cn.setFont('Helvetica', 10)
        cn.drawString(382, 792 - 78, 'CERTIFICADO ANUAL DE RETENCIÓN EN LA')
        cn.drawString(398, 792 - 90, 'FUENTE E INFORMACIÓN ADICIONAL')
        cn.drawString(500, 792 - 110, 'Año Gravable')
        cn.setFont('Helvetica', 12)
        cn.drawString(520, 792 - 140, '2025')
        cn.setFont('Helvetica', 9)
        cn.drawString(104, 792 - 165, 'Titular Cliente')
        cn.drawString(200, 792 - 165, 'NIT')
        cn.drawString(230, 792 - 165, '800123456')
        cn.drawString(104, 792 - 183, 'Agente Retenedor')
        cn.drawString(240, 792 - 183, 'Cliente')
        cn.drawString(344, 792 - 183, 'NIT')
        cn.drawString(106, 792 - 200, 'Entidad Sintética S.A.')
        cn.drawString(330, 792 - 200, '1000000001')
        cn.drawString(477, 792 - 318, 'Número de Identificación')
        cn.drawString(503, 792 - 335, '1000000001')
        cn.drawString(105, 792 - 360, 'Saldo Disponible')
        cn.drawString(530, 792 - 360, 'A Diciembre 31')
        cn.drawString(29, 792 - 380, 'Saldo Cuenta Ahorros')
        cn.drawString(545, 792 - 380, '$ 42,850,000.00')
        cn.showPage()
        cn.save()

        client_nit_res = extract(client_nit_cert, self.root)
        self.assertEqual(client_nit_res['state'], 'requiere_transcripcion')
        self.assertNotIn('issuer_nit', client_nit_res['fields'])
        self.assertEqual(client_nit_res['fields']['identity']['value'], '1000000001')
        self.assertEqual(client_nit_res['fields']['balance']['value'], '4285000000')


if __name__ == '__main__':
    unittest.main()
