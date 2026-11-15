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


if __name__ == '__main__':
    unittest.main()
