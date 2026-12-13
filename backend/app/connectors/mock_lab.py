"""Pretend food-testing lab booking (for a shelf-life or nutrition test).

Gives the next weekday at 10:00, at least two days ahead, so the slot looks plausible on any demo day.
"""
from datetime import date, datetime, time, timedelta

TESTS = {
    "shelf_life": "Shelf-life study (moisture, microbial count)",
    "nutrition": "Nutrition panel per 100 g",
}


def book(test: str, today: date | None = None) -> dict:
    if test not in TESTS:
        raise ValueError(f"Unknown test '{test}'. Choose one of: {', '.join(TESTS)}.")
    day = (today or date.today()) + timedelta(days=2)
    while day.weekday() >= 5:  # Saturday or Sunday
        day += timedelta(days=1)
    return {
        "mock": True,
        "test": test,
        "test_name": TESTS[test],
        "lab": "MOCK NABL-accredited lab, Tumakuru",
        "slot": datetime.combine(day, time(10, 0)).isoformat(),
        "booking_ref": f"MOCK-LAB-{test[:2].upper()}{day:%m%d}",
    }
