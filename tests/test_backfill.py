from datetime import datetime

import pytest

from app.backfill import start_date


def test_start_date_counts_back_in_kst() -> None:
    now = datetime(2026, 12, 10, 1, 0)
    assert start_date(0, now) == "20261210"
    assert start_date(29, now) == "20261111"


@pytest.mark.parametrize("days", [-1, 30, 365])
def test_days_outside_school_window_are_rejected(days: int) -> None:
    with pytest.raises(ValueError):
        start_date(days, datetime(2026, 12, 10))
