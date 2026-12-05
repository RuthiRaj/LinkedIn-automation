from __future__ import annotations

import pytest

from app.errors import AppError
from app.services.csv_import import (
    CsvParseResult,
    connection_dedupe_hash,
    normalise_linkedin_url,
    parse_connections_csv,
)

HEADER = "First Name,Last Name,URL,Email Address,Company,Position,Connected On\n"


def parse(
    data: bytes,
    *,
    filename: str = "Connections.csv",
    content_type: str | None = "text/csv",
    max_bytes: int = 2_097_152,
    max_rows: int = 5_000,
) -> CsvParseResult:
    return parse_connections_csv(
        data,
        filename=filename,
        content_type=content_type,
        max_bytes=max_bytes,
        max_rows=max_rows,
    )


def test_linkedin_preamble_is_skipped() -> None:
    data = (
        "Notes:\n"
        '"When exporting your connection data, some fields may be empty."\n'
        "\n" + HEADER + "Jane,Doe,,jane@example.test,Acme,Engineer,12 Mar 2021\n"
    ).encode()

    result = parse(data)

    assert result.total_rows == 1
    assert len(result.rows) == 1
    assert result.rows[0].first_name == "Jane"
    assert result.rows[0].connected_on is not None


def test_missing_required_columns_is_rejected() -> None:
    data = b"Name,Company\nJane,Acme\n"
    with pytest.raises(AppError) as raised:
        parse(data)
    assert raised.value.code == "invalid_csv"


def test_wrong_content_type_is_rejected() -> None:
    with pytest.raises(AppError) as raised:
        parse(HEADER.encode(), content_type="application/json")
    assert raised.value.status_code == 415
    assert raised.value.code == "invalid_file_type"


def test_wrong_extension_is_rejected() -> None:
    with pytest.raises(AppError) as raised:
        parse(HEADER.encode(), filename="connections.txt")
    assert raised.value.code == "invalid_file_type"


def test_empty_file_is_rejected() -> None:
    with pytest.raises(AppError) as raised:
        parse(b"")
    assert raised.value.code == "empty_file"


def test_non_utf8_is_rejected() -> None:
    with pytest.raises(AppError) as raised:
        parse(b"\xff\xfe\x00bad")
    assert raised.value.code == "invalid_encoding"


def test_nul_byte_is_rejected() -> None:
    with pytest.raises(AppError) as raised:
        parse(HEADER.encode() + b"Jane\x00,Doe\n")
    assert raised.value.code == "invalid_encoding"


def test_too_many_rows_is_rejected() -> None:
    data = HEADER.encode() + b"Jane,Doe\n" * 3
    with pytest.raises(AppError) as raised:
        parse(data, max_rows=2)
    assert raised.value.code == "too_many_rows"


def test_oversized_file_is_rejected() -> None:
    with pytest.raises(AppError) as raised:
        parse(HEADER.encode() + b"x" * 100, max_bytes=50)
    assert raised.value.status_code == 413
    assert raised.value.code == "import_too_large"


def test_duplicate_rows_inside_one_file_are_counted_once() -> None:
    data = HEADER.encode() + b"Jane,Doe,,,Acme,,12 Mar 2021\nJane,Doe,,,Acme,,12 Mar 2021\n"
    result = parse(data)
    assert result.total_rows == 2
    assert len(result.rows) == 1
    assert result.duplicate_rows == 1


def test_bad_url_and_email_are_dropped_not_the_row() -> None:
    data = HEADER.encode() + b"Jane,Doe,https://evil.example.test/x,not-an-email,Acme,,\n"
    result = parse(data)
    row = result.rows[0]
    assert row.linkedin_url is None
    assert row.email is None
    assert result.warning_count == 2


def test_row_without_a_name_is_skipped_with_a_reason() -> None:
    data = HEADER.encode() + b",, ,,Acme,,\nJane,Doe,,,Acme,,\n"
    result = parse(data)
    assert len(result.rows) == 1
    assert result.skipped_rows == 1
    assert result.errors[0]["reason"] == "missing_name"


def test_both_date_formats_are_accepted() -> None:
    data = HEADER.encode() + b"Jane,Doe,,,Acme,,2021-03-12\nJohn,Roe,,,Acme,,12 Mar 2021\n"
    result = parse(data)
    assert [row.connected_on.isoformat() for row in result.rows if row.connected_on] == [
        "2021-03-12",
        "2021-03-12",
    ]


def test_bad_date_is_a_warning_not_a_skip() -> None:
    data = HEADER.encode() + b"Jane,Doe,,,Acme,,not-a-date\n"
    result = parse(data)
    assert len(result.rows) == 1
    assert result.rows[0].connected_on is None
    assert result.warning_count == 1


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://www.linkedin.com/in/jane-doe/", "https://www.linkedin.com/in/jane-doe"),
        ("linkedin.com/in/jane-doe", "https://www.linkedin.com/in/jane-doe"),
        ("https://evil.example.test/in/jane", None),
        ("https://www.linkedin.com/company/acme", None),
        ("", None),
    ],
)
def test_url_normalisation(raw: str, expected: str | None) -> None:
    assert normalise_linkedin_url(raw) == expected


def test_dedupe_hash_is_case_and_whitespace_insensitive() -> None:
    assert connection_dedupe_hash("Jane", "Doe", "Acme") == connection_dedupe_hash(
        " jane ", "DOE", " acme "
    )
