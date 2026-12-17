from __future__ import annotations

import csv
import datetime
import io
from typing import Any

OPTIONAL_INT_COLUMNS = ("shares", "reach", "impressions")
REQUIRED_COLUMNS = ("post_type", "topic", "likes", "comments", "date")


class CSVValidationError(ValueError):
    """Raised when imported CSV content fails schema or row validation."""


def _parse_non_negative_int(raw: Any, field: str, row_num: int) -> int:
    text = ("" if raw is None else str(raw)).strip()
    if not text:
        raise CSVValidationError(f"Row {row_num}: '{field}' is required and must be an integer.")
    try:
        value = int(text)
    except ValueError as exc:
        raise CSVValidationError(f"Row {row_num}: '{field}' must be an integer, got '{text}'.") from exc
    if value < 0:
        raise CSVValidationError(f"Row {row_num}: '{field}' must be 0 or greater.")
    return value


def parse_csv(content: str) -> list[dict[str, Any]]:
    text = (content or "").lstrip("\ufeff").strip()
    if not text:
        raise CSVValidationError("CSV content is empty. Provide a header row and at least one post.")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise CSVValidationError("CSV header row is missing. Expected: post_type, topic, likes, comments, date.")

    normalized_fields = {name.strip(): name for name in reader.fieldnames if name is not None}
    missing = [col for col in REQUIRED_COLUMNS if col not in normalized_fields]
    if missing:
        raise CSVValidationError(
            f"Missing required column(s): {', '.join(missing)}. Expected: post_type, topic, likes, comments, date."
        )

    rows: list[dict[str, Any]] = []
    for row_num, raw_row in enumerate(reader, start=2):
        # Remap keys in case header had surrounding whitespace
        row = {k.strip(): v for k, v in raw_row.items() if k is not None}
        if all(not (v or "").strip() for v in row.values()):
            continue

        post_type = (row.get("post_type") or "").strip()
        topic = (row.get("topic") or "").strip()
        date_str = (row.get("date") or "").strip()

        if not post_type:
            raise CSVValidationError(f"Row {row_num}: 'post_type' is required.")
        if not topic:
            raise CSVValidationError(f"Row {row_num}: 'topic' is required.")
        if not date_str:
            raise CSVValidationError(f"Row {row_num}: 'date' is required (YYYY-MM-DD).")
        try:
            datetime.date.fromisoformat(date_str)
        except ValueError as exc:
            raise CSVValidationError(f"Row {row_num}: 'date' must be YYYY-MM-DD, got '{date_str}'.") from exc

        likes = _parse_non_negative_int(row.get("likes"), "likes", row_num)
        comments = _parse_non_negative_int(row.get("comments"), "comments", row_num)

        item: dict[str, Any] = {
            "post_type": post_type,
            "topic": topic,
            "likes": likes,
            "comments": comments,
            "date": date_str,
        }
        for opt_col in OPTIONAL_INT_COLUMNS:
            raw_opt = row.get(opt_col)
            if raw_opt is not None and str(raw_opt).strip() != "":
                item[opt_col] = _parse_non_negative_int(raw_opt, opt_col, row_num)
        rows.append(item)

    if not rows:
        raise CSVValidationError("CSV has a header but no data rows.")
    return rows


def normalize(row: dict[str, Any], business_id: int) -> tuple[Any, ...]:
    likes, comments = int(row["likes"]), int(row["comments"])
    return business_id, row["post_type"], row["topic"], likes, comments, likes + comments, row["date"]


def integration_notes() -> dict[str, str]:
    return {"default": "CSV import", "youtube": "OAuth adapter placeholder", "instagram": "Instagram Graph API requires a business account and app review"}
