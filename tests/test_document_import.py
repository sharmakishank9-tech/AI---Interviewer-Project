import json
import tempfile
import threading
import unittest
import urllib.request
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from http.server import ThreadingHTTPServer
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
from backend.document_import import extract_document, MAX_UPLOAD
from backend.live_interviewer import Store, handler_class, validate_config


def pdf_fixture(text="Build Python APIs and automated tests.", encrypted=False):
    writer = PdfWriter()
    page = writer.add_blank_page(600, 800)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
    stream = DecodedStreamObject()
    stream.set_data(f'BT /F1 12 Tf 50 700 Td ({text}) Tj ET'.encode())
    page[NameObject('/Contents')] = writer._add_object(stream)
    if encrypted: writer.encrypt('secret')
    output = BytesIO(); writer.write(output)
    return output.getvalue()


def docx_fixture():
    output = BytesIO()
    with ZipFile(output, 'w') as archive:
        archive.writestr('word/document.xml', '''<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Built inventory APIs.</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>Python testing</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>''')
    return output.getvalue()


class DocumentImportTests(unittest.TestCase):
    def test_real_pdf_text(self):
        self.assertIn('automated tests', extract_document(pdf_fixture(), 'JD.PDF', 'job_description')['text'])

    def test_word_paragraphs_and_tables(self):
        text = extract_document(docx_fixture(), 'resume.docx', 'resume')['text']
        self.assertIn('Built inventory APIs.', text)
        self.assertIn('Python testing', text)

    def test_invalid_encrypted_and_image_only_files(self):
        for data, name in [(b'bad', 'a.pdf'), (b'bad', 'a.docx'), (b'bad', 'a.exe'), (b'old', 'a.doc'),
                           (pdf_fixture(encrypted=True), 'a.pdf'), (pdf_fixture(''), 'scan.pdf')]:
            with self.subTest(name=name):
                with self.assertRaises(ValueError): extract_document(data, name, 'resume')

    def test_limits_and_no_silent_truncation(self):
        with self.assertRaises(ValueError): extract_document(b'x' * (MAX_UPLOAD + 1), 'a.txt', 'resume')
        for kind in ('resume', 'job_description'):
            with self.subTest(kind=kind):
                result = extract_document(b'x' * 10_001, 'a.txt', kind)
                self.assertEqual(len(result['text']), 10_001)
                self.assertIn('10,000', result['warnings'][0])
                config = dict(role='Developer', resume='Developer', job_description='Write tests')
                config[kind] = result['text']
                with self.assertRaisesRegex(ValueError, kind):
                    validate_config(config)
        with self.assertRaises(ValueError): extract_document(b'text', 'a.txt', 'wrong')

    def test_docx_expansion_limit(self):
        output = BytesIO()
        with ZipFile(output, 'w') as archive:
            for index in range(501): archive.writestr(str(index), '')
        with self.assertRaises(ValueError): extract_document(output.getvalue(), 'large.docx', 'resume')

    def test_word_text_budget_and_unsupported_declarations(self):
        for document in ('<!DOCTYPE document><document/>'.encode('utf-16'),
                         ('<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                          '<w:t>' + 'd'*200001 + '</w:t></w:p>').encode()):
            output = BytesIO()
            with ZipFile(output,'w') as archive:
                archive.writestr('word/document.xml',document)
            with self.assertRaisesRegex(ValueError,'Unsupported XML|too long'):
                extract_document(output.getvalue(),'review.docx','resume')

    def test_http_upload_both_documents_then_start_interview(self):
        with tempfile.TemporaryDirectory() as directory:
            server = ThreadingHTTPServer(('127.0.0.1', 0), handler_class(Store(Path(directory)/'test.db')))
            worker = threading.Thread(target=server.serve_forever, daemon=True); worker.start()
            base = f'http://127.0.0.1:{server.server_port}'
            def post(path, body):
                with urllib.request.urlopen(urllib.request.Request(base+path, data=body), timeout=5) as response:
                    return json.load(response)
            try:
                resume = post('/api/documents/extract?kind=resume&filename=resume.docx', docx_fixture())
                jd = post('/api/documents/extract?kind=job_description&filename=jd.pdf', pdf_fixture())
                session = post('/api/sessions', json.dumps(dict(role='Python developer', experience='2', target_level='mid', resume=resume['text'], job_description=jd['text'], question_limit=4)).encode())
                self.assertEqual(session['resume'], resume['text'])
                self.assertEqual(session['job_description'], jd['text'])
                self.assertEqual(session['status'], 'active')
                # Both documents can reach the limit in the same session,
                # even when JSON encodes non-ASCII characters as escapes.
                text = 'Write tests. ' * 7 + 'Developer' + '工程師。' * 2475
                self.assertEqual(len(text), 10_000)
                documents = {}
                for kind in ('resume', 'job_description'):
                    imported = post(f'/api/documents/extract?kind={kind}&filename=file.txt', text.encode())
                    self.assertEqual(imported['limit'], 10_000)
                    self.assertEqual(imported['warnings'], [])
                    documents[kind] = imported['text']
                session = post('/api/sessions', json.dumps(dict(role='Developer', experience='0', target_level='entry', **documents)).encode())
                for kind in documents:
                    self.assertEqual(session[kind], text)
            finally:
                server.shutdown(); server.server_close(); worker.join()
