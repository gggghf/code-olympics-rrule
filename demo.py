"""Demo: see the RRULE expander work, including hostile input.

Run: python3 demo.py
No dependencies. Prints real output from rrule.expand.
"""
from datetime import datetime

from rrule import RRULEError, expand

CASES = [
    ("RFC 5545 monthly first-Friday",
     datetime(1997, 9, 5, 9, 0), "FREQ=MONTHLY;COUNT=4;BYDAY=1FR"),
    ("Leap day yearly (skips non-leap years)",
     datetime(2024, 2, 29, 8, 30), "FREQ=YEARLY;COUNT=3"),
    ("Friday the 13th (BYDAY intersect BYMONTHDAY)",
     datetime(2026, 1, 1, 0, 0), "FREQ=MONTHLY;COUNT=3;BYDAY=FR;BYMONTHDAY=13"),
    ("Last weekday via BYSETPOS",
     datetime(2026, 12, 1, 17, 0),
     "FREQ=MONTHLY;COUNT=3;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1"),
    ("Hostile: unbounded rule must fail loudly",
     datetime(2026, 1, 1, 0, 0), "FREQ=DAILY"),
    ("Hostile: COUNT+UNTIL together must fail loudly",
     datetime(2026, 1, 1, 0, 0), "FREQ=DAILY;COUNT=3;UNTIL=20260110T000000"),
    ("Hostile: unsupported BYWEEKNO must fail loudly",
     datetime(2026, 1, 1, 0, 0), "FREQ=YEARLY;COUNT=2;BYWEEKNO=20"),
    ("Hostile: duplicate key must fail loudly",
     datetime(2026, 1, 1, 0, 0), "FREQ=DAILY;FREQ=WEEKLY;COUNT=2"),
]


def main():
    for title, dtstart, rule in CASES:
        print(f"== {title}")
        print(f"   DTSTART={dtstart.isoformat()}  RRULE={rule}")
        try:
            occ = expand(dtstart, rule)
            print(f"   -> {len(occ)} occurrence(s):")
            for o in occ:
                print(f"      {o.isoformat()}")
        except RRULEError as e:
            print(f"   -> RRULEError: {e}")
        print()


if __name__ == "__main__":
    main()
