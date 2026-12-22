"""Vérifications communes aux PDF importés et au corpus administré."""
from contextlib import contextmanager

import pymupdf

MAX_PDF_BYTES = 100 * 1024 * 1024
MAX_PDF_PAGES = 1000


class PDFError(ValueError):
    pass


@contextmanager
def checked_pdf(raw):
    if len(raw) > MAX_PDF_BYTES or not raw.startswith(b"%PDF-"):
        raise PDFError("Fichier PDF attendu, 100 Mo maximum.")
    try:
        pdf = pymupdf.open(stream=raw, filetype="pdf")
    except (pymupdf.FileDataError, ValueError, RuntimeError):
        raise PDFError("PDF illisible.") from None
    with pdf:
        if not pdf.is_pdf or pdf.needs_pass or not 1 <= pdf.page_count <= MAX_PDF_PAGES:
            raise PDFError("PDF non chiffré de 1 à 1 000 pages requis.")
        if pdf.embfile_count():
            raise PDFError("Les pièces jointes intégrées au PDF ne sont pas acceptées.")
        yield pdf
