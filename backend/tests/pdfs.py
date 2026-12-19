"""Test PDFs built in memory (never committed as binary files): `make_pdf(pages, password, algorithm)`."""
import io

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

ALGORITHMS = ("RC4-40", "RC4-128", "AES-128", "AES-256")


def make_pdf(pages: int = 1, password: str | None = None, algorithm: str = "AES-256", owner: str = "owner-secret-xyz") -> bytes:
    """A real PDF whose page n shows the text `Rent paid page n`; locked with `password` as the user password when given."""
    writer = PdfWriter()
    font = writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                                                NameObject("/BaseFont"): NameObject("/Helvetica")}))
    for n in range(1, pages + 1):
        page = writer.add_blank_page(width=300, height=200)
        content = DecodedStreamObject()
        content.set_data(f"BT /F1 18 Tf 20 100 Td (Rent paid page {n}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(content)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    if password is not None:
        writer.encrypt(password, owner, algorithm=algorithm)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def page_texts(data: bytes) -> list[str]:
    return [p.extract_text().strip() for p in PdfReader(io.BytesIO(data)).pages]
