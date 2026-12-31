"""Is an upload a Word (.docx) file? Decided from its content, never its name: a zip whose central directory lists
`[Content_Types].xml` and `word/document.xml`, declared as a Word document (not a template or a macro-enabled one) and with
no macro project. Only the directory is read (nothing is unpacked) and `[Content_Types].xml` only when it is small.
The ocr module reads the file and applies the size limits (modules/ocr_liteparse/word.py); the core may not import it."""
import io
import zipfile

ZIP = b"PK\x03\x04"
OLE = b"\xd0\xcf\x11\xe0"  # an old Word .doc, or any Office file that is password-protected
MAX_TYPES = 1024 * 1024
# The same ceilings as the ocr module's word.py defaults (OCR_MAX_DOCX_MB, OCR_MAX_DOCX_XML_MB, MAX_ENTRIES); keep them equal,
# the core may not import that module. The module still enforces its own (possibly lower) values.
MAX_UNZIPPED = 64 * 1024 * 1024
MAX_XML = 8 * 1024 * 1024
MAX_ENTRIES = 500


def word_kind(data: bytes) -> str | None:
    """`docx`, `too_big` (a docx that declares more unpacked bytes or parts than the ocr module reads), `macro` (a .docm),
    `legacy` (OLE: .doc or a locked Office file), or None."""
    if data.startswith(OLE):
        return "legacy"
    if not data.startswith(ZIP):
        return None
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        infos = z.infolist()
        names = {i.filename for i in infos}
        if "[Content_Types].xml" not in names or "word/document.xml" not in names or z.getinfo("[Content_Types].xml").file_size > MAX_TYPES:
            return None
        types = z.read("[Content_Types].xml")
    except Exception:  # not a readable zip: not a Word file (the usual 415)
        return None
    if b"macroEnabled" in types or any(n.lower().startswith("word/vbaproject") for n in names):
        return "macro"
    if b"wordprocessingml.document.main+xml" not in types:
        return None
    # A small file can unpack to far more than the upload limit: the declared sizes in the directory (Python reads no more
    # than an entry declares) are checked here, so a bomb is refused before it is stored or counted as a scan.
    too_big = len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_UNZIPPED or any(
        i.file_size > MAX_XML for i in infos if i.filename.endswith((".xml", ".rels")))
    return "too_big" if too_big else "docx"
