"""PDF formatting challenges. Every name, account and amount here is fictional.

These are stress cases, not reproductions of bank-issued certificates, a measured
real-world accuracy score, or a validation of Colombian tax rules.
"""
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfWriter
from reportlab.pdfgen import canvas

from extraction import extract


def generated_pdf(path, pages):
    doc = canvas.Canvas(str(path), pagesize=(612, 792))
    for page in pages:
        doc.setFont('Helvetica', 12)
        for x, y, text in page:
            doc.drawString(x, y, text)
        doc.showPage()
    doc.save()


def single_line(text):
    return [[(44, 700, text)]]


class SyntheticCorpusTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='renta-corpus-')
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def extract_case(self, pages):
        pdf = self.root / 'only-synthetic.pdf'
        generated_pdf(pdf, pages)
        result = extract(pdf, self.root)
        return result, result['fields']['balance']

    def test_supported_amounts_and_punctuation(self):
        for text, expected in [
            ('Saldo de la cuenta: 42.850.000,00', '4285000000'),
            ('SALDO DE LA CUENTA: 42.850.000,01', '4285000001'),
            ('Saldo de la cuenta : $ 42.850.000,00', '4285000000'),
            ('Saldo de la cuenta: COP 0', '0'),
            ('Saldo de la cuenta: 1000,1', '100010'),
        ]:
            with self.subTest(text=text):
                result, field = self.extract_case(single_line(text))
                self.assertEqual(field['value'], expected)
                self.assertEqual(field['page'], 1)
                self.assertEqual(field['method'], 'texto_pdf')
                # The rest of the required fields are not present.
                self.assertEqual(result['state'], 'requiere_transcripcion')

    def test_different_bank_wordings_are_not_silently_guessed(self):
        for text in ['Saldo al 31 de diciembre: $ 42.850.000,00',
                     'Saldo final: 42.850.000,00',
                     'Patrimonio bruto: 42.850.000,00',
                     'Saldo cuenta ahorros: 42.850.000,00']:
            with self.subTest(text=text):
                _, field = self.extract_case(single_line(text))
                self.assertIsNone(field['value'])
                self.assertEqual(field['method'], 'no_detectado')

    def test_ambiguous_or_invalid_amounts_never_become_valid_numbers(self):
        for text in ['Saldo de la cuenta: 42,850,000',
                     'Saldo de la cuenta: 1.23',
                     'Saldo de la cuenta: -1.000,00',
                     'Saldo de la cuenta: no disponible',
                     'Saldo de la cuenta: 1e8']:
            with self.subTest(text=text):
                _, field = self.extract_case(single_line(text))
                self.assertIsNone(field['value'])

    def test_repeated_amount_even_when_identical_is_not_auto_selected(self):
        _, field = self.extract_case([[(44, 700, 'Saldo de la cuenta: 100,00'),
                                       (44, 670, 'Saldo de la cuenta: 100,00')]])
        self.assertEqual(field['method'], 'ambiguo')
        self.assertIsNone(field['value'])

    def test_separate_line_and_two_column_layout_do_not_invent_a_balance(self):
        examples = [
            [[(44, 700, 'Saldo de la cuenta:'), (44, 670, '42.850.000,00')]],
            [[(44, 700, 'Saldo de la cuenta:'), (360, 670, '42.850.000,00')]],
            [[(44, 700, 'Saldo de la cuenta:'), (44, 670, 'Otra cifra: 42.850.000,00')]],
        ]
        for pages in examples:
            with self.subTest(pages=pages):
                _, field = self.extract_case(pages)
                self.assertIsNone(field['value'])

    def test_page_number_and_bounds_follow_the_actual_pdf_page(self):
        _, field = self.extract_case([[(44, 700, 'Documento ficticio')],
                                      [(44, 700, 'Sin saldo')],
                                      [(130, 560, 'Saldo de la cuenta: 1.000,00')]])
        self.assertEqual(field['page'], 3)
        self.assertEqual(field['value'], '100000')
        self.assertEqual(len(field['bbox']), 4)
        self.assertTrue(all(isinstance(point, (int, float)) for point in field['bbox']))

    def test_empty_and_corrupted_pdf_do_not_create_a_balance(self):
        empty = self.root / 'empty.pdf'
        writer = PdfWriter(); writer.add_blank_page(width=612, height=792)
        with empty.open('wb') as stream:
            writer.write(stream)
        result = extract(empty, self.root)
        self.assertEqual(result['state'], 'requiere_transcripcion')
        self.assertIsNone(result['fields']['balance']['value'])
        self.assertIn('Sin OCR', result['notice'])
        damaged = self.root / 'damaged.pdf'; damaged.write_bytes(b'%PDF-1.7 broken')
        with self.assertRaises(Exception):
            extract(damaged, self.root)


if __name__ == '__main__':
    unittest.main()
