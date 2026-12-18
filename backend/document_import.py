"""Local text extraction for resume/JD imports; original uploads are not saved."""
from io import BytesIO
from pathlib import PurePath
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import re

MAX_UPLOAD = 10 * 1024 * 1024
MAX_TEXT = 200000
LIMITS = {"resume": 10_000, "job_description": 10_000}
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def check_length(size):
    if size > MAX_TEXT:
        raise ValueError("Extracted document is too long. Upload a shorter version.")


def extract_document(data, filename, kind):
    if kind not in LIMITS:
        raise ValueError("Choose resume or job_description")
    if not data or len(data) > MAX_UPLOAD:
        raise ValueError("Choose a nonempty document no larger than 10 MB")
    suffix = PurePath(filename).suffix.lower()
    warnings = []
    try:
        if suffix == ".pdf":
            from pypdf import PdfReader
            if not data.startswith(b"%PDF-"):
                raise ValueError("This file is not a valid PDF")
            reader = PdfReader(BytesIO(data))
            if reader.is_encrypted:
                raise ValueError("Password-protected PDFs are unsupported. Upload an unlocked copy")
            if len(reader.pages) > 50:
                raise ValueError("Please upload a document with at most 50 pages")
            pieces = []
            empty_pages = []
            characters = 0
            for number, page in enumerate(reader.pages, 1):
                content = page.get_contents()
                if content is not None and len(content.get_data()) > 8 * 1024 * 1024:
                    raise ValueError("PDF page is too complex. Export a simpler text PDF")
                text = page.extract_text() or ""
                characters += len(text)
                check_length(characters)
                pieces.append(text)
                if not text.strip():
                    empty_pages.append(number)
            if empty_pages:
                warnings.append("No text on PDF pages " + ", ".join(map(str, empty_pages)) + ". Scanned pages need OCR; review for missing content.")
            text = "\n\n".join(pieces)
        elif suffix == ".docx":
            with ZipFile(BytesIO(data)) as archive:
                entries = archive.infolist()
                if len(entries) > 500 or sum(i.file_size for i in entries) > 20 * 1024 * 1024:
                    raise ValueError("Word document expands beyond the supported size")
                names = archive.namelist()
                if "word/document.xml" not in names or len(set(names)) != len(names):
                    raise ValueError("This file is not a valid Word DOCX document")
                selected = ["word/document.xml"] + sorted(n for n in names if re.fullmatch(r"word/(?:header\d+|footer\d+|footnotes|endnotes)\.xml", n))
                paragraphs = []
                characters = 0
                for name in selected:
                    xml = archive.read(name)
                    # Check declarations in single-byte and UTF-16 encodings.
                    declarations = xml.replace(b"\x00", b"")
                    if b"<!DOCTYPE" in declarations or b"<!ENTITY" in declarations:
                        raise ValueError("Unsupported XML declarations in Word document")
                    root = ET.fromstring(xml)
                    for paragraph in root.iter(W + "p"):
                        parts = []
                        for node in paragraph.iter():
                            if node.tag == W + "t": parts.append(node.text or "")
                            elif node.tag == W + "tab": parts.append("\t")
                            elif node.tag in (W + "br", W + "cr"): parts.append("\n")
                        paragraph_text = "".join(parts)
                        characters += len(paragraph_text) + bool(paragraphs)
                        check_length(characters)
                        paragraphs.append(paragraph_text)
                text = "\n".join(paragraphs)
        elif suffix == ".txt":
            text = data.decode("utf-8-sig")
        elif suffix == ".doc":
            raise ValueError("Older .doc files must be saved as .docx or PDF in Word before upload")
        else:
            raise ValueError("Supported files: PDF, Word (.docx), and UTF-8 text (.txt)")
    except ImportError as error:
        raise RuntimeError("PDF support is not installed. Start the app using start.bat") from error
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("Could not read this document. Export a new PDF or DOCX and try again") from error
    text = text.replace("\x00", "").strip()
    if not text:
        raise ValueError("No readable text found. Scanned/image documents need OCR or a text-based PDF/DOCX")
    check_length(len(text))
    if len(text) > LIMITS[kind]:
        warnings.append(f"Extracted {len(text):,} characters. Shorten to {LIMITS[kind]:,} before starting; no text was silently removed.")
    return {"text": text, "characters": len(text), "limit": LIMITS[kind], "warnings": warnings,
            "filename": filename, "kind": kind}
