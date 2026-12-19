"""Shared validation helpers for dates, trip types, currencies, and trip statuses."""

from datetime import date, datetime
from typing import Optional


def parse_iso_date(value: str) -> date:
    """Parse YYYY-MM-DD date string or raise ValueError."""
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid date '{value}'. Expected YYYY-MM-DD.") from exc


def validate_date_range(start_date: str, end_date: Optional[str]) -> tuple[date, Optional[date]]:
    """Validate that end_date (when provided) is strictly after or on start_date."""
    start = parse_iso_date(start_date)
    if not end_date:
        return start, None
    end = parse_iso_date(end_date)
    if end < start:
        raise ValueError("Return date must be on or after departure date.")
    return start, end


def validate_trip_dates(
    trip_type: str,
    departure_date: str,
    return_date: Optional[str] = None,
) -> tuple[date, Optional[date]]:
    """Validate departure and return dates according to journey type (one_way vs round_trip)."""
    dep = parse_iso_date(departure_date)
    if trip_type == "one_way":
        return dep, None

    if not return_date:
        raise ValueError("Return date is required for round trips.")
    ret = parse_iso_date(return_date)
    if ret <= dep:
        raise ValueError("Return date must be later than departure date for round trips.")
    return dep, ret


def compute_trip_status(
    start_date: str,
    end_date: Optional[str] = None,
    today: date | None = None,
) -> str:
    """Derive Upcoming, Ongoing, or Completed status from dates (supports one-way null end_date)."""
    start, end = validate_date_range(start_date, end_date)
    effective_end = end or start
    ref = today or date.today()
    if ref < start:
        return "Upcoming"
    if ref > effective_end:
        return "Completed"
    return "Ongoing"


def compute_trip_days(
    start_date: str,
    end_date: Optional[str] = None,
    today: date | None = None,
) -> tuple[int, int]:
    """Return (total_days, days_travelled) inclusive of departure date."""
    start, end = validate_date_range(start_date, end_date)
    effective_end = end or start
    total_days = max(1, (effective_end - start).days + 1)
    ref = today or date.today()
    if ref < start:
        days_travelled = 0
    elif ref > effective_end:
        days_travelled = total_days
    else:
        days_travelled = (ref - start).days + 1
    return total_days, days_travelled


def safe_compute_trip_days(
    start_date: Optional[str],
    end_date: Optional[str] = None,
    today: Optional[date] = None,
) -> tuple[int, int, str, Optional[str]]:
    """Safely return (total_days, days_travelled, trip_phase, date_error) without raising."""
    if not start_date:
        return 0, 0, "invalid_dates", "Trip start date is missing."
    try:
        start = parse_iso_date(str(start_date).strip())
    except ValueError:
        return 0, 0, "invalid_dates", "Trip start date is invalid."

    end: Optional[date] = None
    if end_date:
        try:
            end = parse_iso_date(str(end_date).strip())
        except ValueError:
            return 0, 0, "invalid_dates", "Trip end date is invalid."
        if end < start:
            return 0, 0, "invalid_dates", "Trip end date is earlier than start date."

    effective_end = end or start
    total_days = max(1, (effective_end - start).days + 1)
    ref = today or date.today()
    if ref < start:
        return total_days, 0, "future", None
    if ref > effective_end:
        return total_days, total_days, "completed", None
    return total_days, (ref - start).days + 1, "ongoing", None
