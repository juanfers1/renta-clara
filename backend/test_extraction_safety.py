"""Focused extraction regressions, using only synthetic PDFs in temporary storage."""
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfWriter
from reportlab.pdfgen import canvas

from extraction import extract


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


if __name__ == '__main__':
    unittest.main()
