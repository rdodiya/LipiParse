import jsonschema
import pytest

KIND = "ocr"
PAGE = {"page": 1, "width": 1, "height": 1, "blocks": []}


def test_extract_returns_pages_with_blocks(http, validate, tiny_pdf):
    response = http.post("/extract", params={"lang": "en"}, content=tiny_pdf, headers={"content-type": "application/octet-stream"})
    assert response.status_code == 200, response.text[:200]
    result = response.json()
    validate("ExtractResult", result)
    assert [p["page"] for p in result["pages"]] == list(range(1, len(result["pages"]) + 1))


def test_extract_works_without_language_hint(http, tiny_pdf):
    assert http.post("/extract", content=tiny_pdf).status_code == 200


def test_not_a_document_is_corrupt_file_and_not_retryable(http, assert_error):
    """Review focus 3: a corrupt file is a specific error, never a 500."""
    body = assert_error(http.post("/extract", content=b"this is not a document"))
    assert body["code"] in {"corrupt_file", "unsupported_type"}
    assert body["retryable"] is False


def test_images_schema_accepts_a_picture(validate):
    validate("ExtractResult", {"pages": [PAGE], "images": [{"page": 1, "bbox": [0, 0, 1, 1], "format": "png", "data": "AA=="}], "images_skipped": 0})


def test_images_schema_rejects_page_0(validate):
    with pytest.raises(jsonschema.ValidationError):
        validate("ExtractResult", {"pages": [PAGE], "images": [{"page": 0, "bbox": [0, 0, 1, 1], "format": "png", "data": "AA=="}]})
