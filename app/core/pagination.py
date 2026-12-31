"""Reusable request parsing helpers for pagination and sorting."""

from enum import StrEnum
from typing import Optional

from fastapi import Query

from app.core.errors import APIError


class SortOrder(StrEnum):
    ASC = "asc"
    DESC = "desc"


def parse_pagination(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)) -> tuple[int, int]:
    return page, page_size


def build_page_response(items: list, total: int, page: int, page_size: int) -> dict:
    pages = (total + page_size - 1) // page_size if total else 0
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


def validate_sort(sort_by: str, allowed: set[str], sort_order: str | SortOrder) -> tuple[str, str]:
    if sort_by not in allowed:
        raise APIError(
            422,
            "validation_error",
            "Invalid sort field.",
            [{"field": "sort_by", "message": f"Allowed values: {', '.join(sorted(allowed))}"}],
        )
    order = sort_order.value if isinstance(sort_order, SortOrder) else sort_order
    if order not in {"asc", "desc"}:
        raise APIError(
            422,
            "validation_error",
            "Invalid sort order.",
            [{"field": "sort_order", "message": "Allowed values: asc, desc"}],
        )
    return sort_by, order


def parse_csv_filter(value: Optional[str]) -> Optional[list[str]]:
    """Parse a comma-separated filter into trimmed, non-empty values."""
    if value is None:
        return None
    values = [part.strip() for part in value.split(",") if part.strip()]
    return values or None
