"""Strict `Connections.csv` parsing and persistence.

The only accepted file is the one LinkedIn lets a member download themselves.
Nothing is scraped, and the raw bytes are discarded as soon as the rows are
parsed: `imports` stores counts and reason codes, never field values.

Validation happens before a single row is written, so a rejected file cannot
leave a half-import behind.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.db.models.network import Connection, Import
from app.db.models.user import User
from app.errors import AppError

ALLOWED_CONTENT_TYPES = frozenset({"text/csv", "application/csv", "application/vnd.ms-excel"})
REQUIRED_COLUMNS = ("first_name", "last_name")
MAX_COLUMNS = 15
PREAMBLE_SCAN_ROWS = 10
MAX_NAME_LENGTH = 128
MAX_TEXT_LENGTH = 256
MAX_EMAIL_LENGTH = 320

#: Header spellings in LinkedIn's export, mapped to our column names.
CANONICAL_COLUMNS = {
    "first name": "first_name",
    "last name": "last_name",
    "url": "linkedin_url",
    "email address": "email",
    "company": "company",
    "position": "position",
    "connected on": "connected_on",
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LINKEDIN_HOSTS = frozenset({"linkedin.com", "www.linkedin.com"})


@dataclass(frozen=True)
class ParsedConnection:
    first_name: str
    last_name: str
    company: str
    position: str
    linkedin_url: str | None
    email: str | None
    connected_on: date | None
    dedupe_hash: str


@dataclass(frozen=True)
class CsvParseResult:
    rows: tuple[ParsedConnection, ...]
    total_rows: int
    duplicate_rows: int
    skipped_rows: int
    warning_count: int
    errors: tuple[dict[str, str], ...]


@dataclass(frozen=True)
class _RowOutcome:
    connection: ParsedConnection | None
    skip_reason: str | None = None
    warnings: int = 0


def connection_dedupe_hash(first_name: str, last_name: str, company: str) -> str:
    key = "|".join(part.strip().casefold() for part in (first_name, last_name, company))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def normalise_linkedin_url(value: str) -> str | None:
    """Keep only a profile URL we can recognise; otherwise store nothing."""
    candidate = value.strip()
    if not candidate:
        return None
    if not candidate.startswith(("http://", "https://")):
        if candidate.startswith(("www.", "linkedin.com")):
            candidate = "https://" + candidate
        else:
            return None
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"}:
        return None
    host = (parsed.hostname or "").lower()
    if host not in LINKEDIN_HOSTS and not host.endswith(".linkedin.com"):
        return None
    path = parsed.path.rstrip("/")
    if not path.startswith("/in/"):
        return None
    return f"https://www.linkedin.com{path}"


def _validate_file(data: bytes, *, filename: str, content_type: str | None, max_bytes: int) -> None:
    safe_name = Path(filename).name.lower()
    if not safe_name.endswith(".csv"):
        raise AppError(415, "invalid_file_type", "Upload the Connections.csv file.")

    media_type = (content_type or "").split(";")[0].strip().lower()
    if media_type not in ALLOWED_CONTENT_TYPES:
        raise AppError(415, "invalid_file_type", "Upload the file as text/csv.")

    if not data:
        raise AppError(422, "empty_file", "The uploaded file is empty.")
    if len(data) > max_bytes:
        raise AppError(
            413,
            "import_too_large",
            f"The file is larger than the {max_bytes // 1024} KB import limit.",
        )


def _read_text(data: bytes) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError(422, "invalid_encoding", "The file must be UTF-8 encoded.") from exc
    if "\x00" in text:
        raise AppError(422, "invalid_encoding", "The file contains binary data.")
    return text


class _CsvReader(Protocol):
    line_num: int

    def __iter__(self) -> Iterator[list[str]]: ...


def _find_header(reader: _CsvReader) -> tuple[list[str], int]:
    """Skip LinkedIn's 'Notes:' preamble and return the real header."""
    scanned = 0
    for row in reader:
        if not row or not any(cell.strip() for cell in row):
            continue
        scanned += 1
        if scanned > PREAMBLE_SCAN_ROWS:
            break
        normalised = [cell.strip().casefold() for cell in row]
        if "first name" in normalised and "last name" in normalised:
            return [cell.strip() for cell in row], reader.line_num
    raise AppError(
        422,
        "invalid_csv",
        "The file is missing the First Name and Last Name columns.",
    )


def _column_map(header: list[str]) -> dict[str, int]:
    if len(header) > MAX_COLUMNS:
        raise AppError(422, "invalid_csv", "The file has too many columns.")
    normalised = [cell.strip().casefold() for cell in header]
    if len(set(normalised)) != len(normalised):
        raise AppError(422, "invalid_csv", "The file has duplicate column names.")

    mapping: dict[str, int] = {}
    for index, name in enumerate(normalised):
        canonical = CANONICAL_COLUMNS.get(name)
        if canonical and canonical not in mapping:
            mapping[canonical] = index
    missing = [name for name in REQUIRED_COLUMNS if name not in mapping]
    if missing:
        raise AppError(
            422,
            "invalid_csv",
            "The file is missing the First Name and Last Name columns.",
        )
    return mapping


def _cell(row: list[str], mapping: dict[str, int], key: str) -> str:
    index = mapping.get(key)
    if index is None or index >= len(row):
        return ""
    return row[index].strip()


def _parse_date(value: str) -> tuple[date | None, bool]:
    if not value:
        return None, False
    for fmt in ("%d %b %Y", "%Y-%m-%d"):
        try:
            # Date-only column; a timezone would be meaningless here.
            return datetime.strptime(value, fmt).date(), False  # noqa: DTZ007
        except ValueError:
            continue
    return None, True


def _parse_row(row: list[str], mapping: dict[str, int]) -> _RowOutcome:
    first = _cell(row, mapping, "first_name")
    last = _cell(row, mapping, "last_name")
    if len(first) > MAX_NAME_LENGTH or len(last) > MAX_NAME_LENGTH:
        return _RowOutcome(None, "name_too_long")
    if not first and not last:
        return _RowOutcome(None, "missing_name")

    warnings = 0
    company = _cell(row, mapping, "company")
    position = _cell(row, mapping, "position")
    if len(company) > MAX_TEXT_LENGTH:
        company = company[:MAX_TEXT_LENGTH]
        warnings += 1
    if len(position) > MAX_TEXT_LENGTH:
        position = position[:MAX_TEXT_LENGTH]
        warnings += 1

    linkedin_url = normalise_linkedin_url(_cell(row, mapping, "linkedin_url"))
    if _cell(row, mapping, "linkedin_url") and linkedin_url is None:
        warnings += 1

    email = _cell(row, mapping, "email")
    if email and (len(email) > MAX_EMAIL_LENGTH or not EMAIL_RE.match(email)):
        email = ""
        warnings += 1

    connected_on, bad_date = _parse_date(_cell(row, mapping, "connected_on"))
    if bad_date:
        warnings += 1

    return _RowOutcome(
        connection=ParsedConnection(
            first_name=first,
            last_name=last,
            company=company,
            position=position,
            linkedin_url=linkedin_url,
            email=email or None,
            connected_on=connected_on,
            dedupe_hash=connection_dedupe_hash(first, last, company),
        ),
        warnings=warnings,
    )


def parse_connections_csv(
    data: bytes,
    *,
    filename: str,
    content_type: str | None,
    max_bytes: int,
    max_rows: int,
) -> CsvParseResult:
    """Parse and validate a whole file. Raises `AppError` before any write."""
    _validate_file(data, filename=filename, content_type=content_type, max_bytes=max_bytes)
    text = _read_text(data)

    reader = csv.reader(io.StringIO(text))
    header, _header_line = _find_header(reader)
    mapping = _column_map(header)

    rows: list[ParsedConnection] = []
    seen_urls: set[str] = set()
    seen_hashes: set[str] = set()
    total = duplicate = skipped = warnings = 0
    errors: list[dict[str, str]] = []

    for raw in reader:
        if not raw or not any(cell.strip() for cell in raw):
            continue
        total += 1
        if total > max_rows:
            raise AppError(
                422,
                "too_many_rows",
                f"The file has more than {max_rows} rows. Split the export and retry.",
            )

        outcome = _parse_row(raw, mapping)
        warnings += outcome.warnings
        if outcome.connection is None:
            skipped += 1
            if len(errors) < 50:
                errors.append(
                    {"row": str(reader.line_num), "reason": outcome.skip_reason or "invalid_row"}
                )
            continue

        connection = outcome.connection
        if connection.dedupe_hash in seen_hashes or (
            connection.linkedin_url and connection.linkedin_url in seen_urls
        ):
            duplicate += 1
            continue
        seen_hashes.add(connection.dedupe_hash)
        if connection.linkedin_url:
            seen_urls.add(connection.linkedin_url)
        rows.append(connection)

    if total == 0:
        raise AppError(422, "empty_file", "The file has no data rows.")

    return CsvParseResult(
        rows=tuple(rows),
        total_rows=total,
        duplicate_rows=duplicate,
        skipped_rows=skipped,
        warning_count=warnings,
        errors=tuple(errors),
    )


def _safe_filename(filename: str) -> str:
    name = Path(filename).name
    return name[:255] or "connections.csv"


def import_connections(
    db: DbSession,
    user: User,
    *,
    filename: str,
    content_type: str | None,
    data: bytes,
    max_bytes: int,
    max_rows: int,
) -> Import:
    """Parse a file and persist its new rows in one transaction."""
    parsed = parse_connections_csv(
        data,
        filename=filename,
        content_type=content_type,
        max_bytes=max_bytes,
        max_rows=max_rows,
    )

    existing_hashes = set(
        db.scalars(select(Connection.dedupe_hash).where(Connection.user_id == user.id))
    )
    existing_urls = {
        url
        for url in db.scalars(
            select(Connection.linkedin_url).where(
                Connection.user_id == user.id, Connection.linkedin_url.is_not(None)
            )
        )
        if url
    }

    record = Import(
        user_id=user.id,
        filename=_safe_filename(filename),
        byte_size=len(data),
        total_rows=parsed.total_rows,
    )
    db.add(record)
    db.flush()  # assigns record.id before the children reference it

    imported = 0
    duplicates = parsed.duplicate_rows
    for row in parsed.rows:
        if row.dedupe_hash in existing_hashes or (
            row.linkedin_url and row.linkedin_url in existing_urls
        ):
            duplicates += 1
            continue
        db.add(
            Connection(
                user_id=user.id,
                import_id=record.id,
                first_name=row.first_name,
                last_name=row.last_name,
                company=row.company,
                position=row.position,
                linkedin_url=row.linkedin_url,
                email=row.email,
                connected_on=row.connected_on,
                dedupe_hash=row.dedupe_hash,
            )
        )
        existing_hashes.add(row.dedupe_hash)
        if row.linkedin_url:
            existing_urls.add(row.linkedin_url)
        imported += 1

    record.imported_count = imported
    record.duplicate_count = duplicates
    record.skipped_count = parsed.skipped_rows
    record.error_summary = {
        "errors": list(parsed.errors),
        "warning_count": parsed.warning_count,
    }
    db.commit()
    db.refresh(record)
    return record


def import_out_dict(record: Import) -> dict[str, object]:
    """Shape an import row for the API without leaking anything else."""
    summary = record.error_summary or {}
    return {
        "id": record.id,
        "filename": record.filename,
        "byte_size": record.byte_size,
        "total_rows": record.total_rows,
        "imported_count": record.imported_count,
        "duplicate_count": record.duplicate_count,
        "skipped_count": record.skipped_count,
        "errors": summary.get("errors", []),
        "warning_count": summary.get("warning_count", 0),
        "created_at": record.created_at,
    }
