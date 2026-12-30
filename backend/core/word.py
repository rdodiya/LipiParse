"""Is an upload a Word (.docx) file? Decided from its content, never its name: a zip whose central directory lists
`[Content_Types].xml` and `word/document.xml`, declared as a Word document (not a template or a macro-enabled one) and with
no macro project. Only the directory is read (nothing is unpacked) and `[Content_Types].xml` only when it is small.
The ocr module reads the file and applies the size limits (modules/ocr_liteparse/word.py); the core may not import it."""
import io
import zipfile

ZIP = b"PK\x03\x04"
OLE = b"\xd0\xcf\x11\xe0"  # an old Word .doc, or any Office file that is password-protected
MAX_TYPES = 1024 * 1024


def word_kind(data: bytes) -> str | None:
    """`docx`, `macro` (a .docm), `legacy` (OLE: .doc or a locked Office file), or None."""
    if data.startswith(OLE):
        return "legacy"
    if not data.startswith(ZIP):
        return None
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        names = {i.filename for i in z.infolist()}
        if "[Content_Types].xml" not in names or "word/document.xml" not in names or z.getinfo("[Content_Types].xml").file_size > MAX_TYPES:
            return None
        types = z.read("[Content_Types].xml")
    except Exception:  # not a readable zip: not a Word file (the usual 415)
        return None
    if b"macroEnabled" in types or any(n.lower().startswith("word/vbaproject") for n in names):
        return "macro"
    return "docx" if b"wordprocessingml.document.main+xml" in types else None
