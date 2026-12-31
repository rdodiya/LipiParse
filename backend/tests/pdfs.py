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


def objstm_bomb_pdf(inflated_mb: int = 40) -> bytes:
    """A small PDF 1.5 file (about 40 KB) whose catalog and page tree sit in an object stream that inflates to `inflated_mb` MB."""
    import zlib

    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 10 10] >>"]
    offsets, body = [], b""
    for o in objects:
        offsets.append(len(body))
        body += o + b"\n"
    header = b" ".join(b"%d %d" % (i + 1, off) for i, off in enumerate(offsets)) + b"\n"
    packed = zlib.compress(header + body + b" " * (inflated_mb * 1024 * 1024), 9)
    out = io.BytesIO(b"%PDF-1.5\n")
    out.seek(0, 2)
    stream_at = out.tell()
    out.write(b"4 0 obj\n<< /Type /ObjStm /N 3 /First %d /Filter /FlateDecode /Length %d >>\nstream\n%s\nendstream\nendobj\n"
              % (len(header), len(packed), packed))
    xref_at = out.tell()
    rows = [(0, 0, 65535), (2, 4, 0), (2, 4, 1), (2, 4, 2), (1, stream_at, 0), (1, xref_at, 0)]
    table = zlib.compress(b"".join(t.to_bytes(1, "big") + a.to_bytes(4, "big") + b.to_bytes(2, "big") for t, a, b in rows))
    out.write(b"5 0 obj\n<< /Type /XRef /Size 6 /W [1 4 2] /Root 1 0 R /Filter /FlateDecode /Length %d >>\nstream\n%s\nendstream\nendobj\n"
              % (len(table), table))
    out.write(b"startxref\n%d\n%%%%EOF\n" % xref_at)
    return out.getvalue()


def page_texts(data: bytes) -> list[str]:
    return [p.extract_text().strip() for p in PdfReader(io.BytesIO(data)).pages]
