"""No personal invoices are used in these tests."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import pymupdf

from services.invoice_extractor import extract_invoice_text
from services.field_extractor import extract_invoice_fields

class InvoiceServiceTests(unittest.TestCase):
    def test_digital_pdf_extraction(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'test.pdf'
            doc = pymupdf.open()
            page = doc.new_page()
            page.insert_text((40, 40), 'Invoice Number: TEST-123\nPurchase Date: 18/11/2026\nSeller: Example Store\nProduct: Sample Headphones', fontsize=12)
            doc.save(path)
            doc.close()
            extracted = extract_invoice_text(path)
            self.assertIn('TEST-123', extracted)
            fields = extract_invoice_fields(extracted)
            self.assertEqual(fields['invoice_number'], 'TEST-123')
            self.assertEqual(fields['purchase_date'], '2026-11-18')

    def test_rejects_unsupported_file(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'invoice.txt'
            path.write_text('Invoice text')
            with self.assertRaises(ValueError):
                extract_invoice_text(path)

    def test_empty_pdf_does_not_invent_fields(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'empty.pdf'
            doc = pymupdf.open(); doc.new_page(); doc.save(path); doc.close()
            with self.assertRaises((ValueError, RuntimeError)):
                extract_invoice_text(path)

if __name__ == '__main__':
    unittest.main()
