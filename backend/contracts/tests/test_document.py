import jsonschema
import pytest

KIND = "document"

OCR_SAMPLE = {
    "pages": [
        {
            "page": 1, "width": 200, "height": 200,
            "blocks": [
                {"text": "Date", "bbox": [10, 10, 40, 20]}, {"text": "Amount", "bbox": [60, 10, 100, 20]},
                {"text": "2026-04-01", "bbox": [10, 30, 40, 40]}, {"text": "100", "bbox": [60, 30, 100, 40]},
            ],
        }
    ]
}


@pytest.fixture
def document_type(http):
    return http.get("/manifest").json()["capabilities"][0]


def test_parse_returns_columns_and_rows(http, document_type, validate):
    response = http.post("/parse", json={"ocr": OCR_SAMPLE, "document_type": document_type})
    assert response.status_code == 200, response.text[:200]
    result = response.json()
    validate("ParseResult", result)
    fields = {c["field"] for c in result["columns"]}
    assert all(set(row) <= fields for row in result["rows"]), "row keys must be column fields"


def test_validate_returns_checks(http, document_type, validate):
    parsed = http.post("/parse", json={"ocr": OCR_SAMPLE, "document_type": document_type}).json()
    response = http.post("/validate", json={**parsed, "document_type": document_type})
    assert response.status_code == 200, response.text[:200]
    validate("ValidateResult", response.json())


def test_validate_rejects_missing_rows_with_error_shape(http, assert_error):
    assert_error(http.post("/validate", json={"columns": []}))


def test_unknown_document_type_is_an_error(http, assert_error):
    body = assert_error(http.post("/parse", json={"ocr": OCR_SAMPLE, "document_type": "no-such-type"}))
    assert body["retryable"] is False


def test_details_schema_accepts_a_detail(validate):
    validate("ParseResult", {"columns": [], "rows": [], "details": [{"label": "IFSC Code", "value": "ABCD0000000", "place": "before"}]})


def test_details_schema_rejects_an_unknown_place(validate):
    with pytest.raises(jsonschema.ValidationError):
        validate("ParseResult", {"columns": [], "rows": [], "details": [{"label": "a", "value": "", "place": "middle"}]})
