# RRULE Expander — Code Olympics Winter 2026 (Precision)

A strict iCalendar RRULE expander in pure-standard-library Python:
parse an RRULE string plus a DTSTART, get the exact list of occurrence
datetimes — or a specific error. Built for hostile input: anything
malformed, unsupported, or unbounded fails loudly instead of silently
producing a wrong calendar.

## Run the tests (one command)

```
python3 -m unittest discover -s tests -v
```

No dependencies; Python 3.10+.

## See it run

```
python3 demo.py
```

Real output (abridged; full run prints 8 cases):

```
== Friday the 13th (BYDAY intersect BYMONTHDAY)
   DTSTART=2026-01-01T00:00:00  RRULE=FREQ=MONTHLY;COUNT=3;BYDAY=FR;BYMONTHDAY=13
   -> 3 occurrence(s):
      2026-02-13T00:00:00
      2026-03-13T00:00:00
      2026-11-13T00:00:00

== Hostile: unbounded rule must fail loudly
   DTSTART=2026-01-01T00:00:00  RRULE=FREQ=DAILY
   -> RRULEError: expansion exceeds cap 10000 (unbounded rule? add COUNT/UNTIL)
```

## Use

```python
from datetime import datetime
from rrule import expand

expand(datetime(1997, 9, 5, 9, 0), "FREQ=MONTHLY;COUNT=4;BYDAY=1FR")
# [1997-09-05 09:00, 1997-10-03 09:00, 1997-11-07 09:00, 1997-12-05 09:00]
```

## Supported subset (each item covered by tests)

- `FREQ=DAILY|WEEKLY|MONTHLY|YEARLY`, `INTERVAL`, `COUNT`, `UNTIL`
  (datetime form, inclusive; `Z` form for UTC DTSTART)
- `BYDAY` including ordinals (`2MO`, `-1FR`; yearly ordinals count
  within the year, or within each `BYMONTH` month when present)
- `BYMONTHDAY` including negatives, `BYMONTH`, `BYSETPOS`, `WKST`
- `BYDAY` + `BYMONTHDAY` together intersect (Friday-the-13th rule)
- Leap years and short months skip correctly (Feb 29 yearly,
  31st monthly); out-of-range `BYSETPOS` yields no day that period
- Expansion cap (default 10,000): unbounded or over-cap rules raise
  instead of running forever; impossible rules raise instead of hanging

## Explicitly unsupported (loud `RRULEError`, never silent)

- `BYHOUR` / `BYMINUTE` / `BYSECOND` expansion, `BYWEEKNO`,
  `BYYEARDAY`, `BYEASTER`
- Timezone-database conversion: DTSTART must be naive or UTC;
  every occurrence carries DTSTART's time-of-day
- Date-form `UNTIL` with a datetime DTSTART (RFC 5545 type rule),
  `COUNT` together with `UNTIL`, lowercase keys, whitespace,
  non-ASCII, duplicate keys/values, unknown keys

Semantics note: occurrences are the rule-matching instants at or after
DTSTART; DTSTART itself is included only if it matches the rule.

## Design decisions

- One module, no dependencies: the whole surface is auditable.
- Strictness over leniency: real calendar feeds contain broken RRULEs;
  a specific error beats a silently wrong schedule.
- Correctness anchored on RFC 5545 examples and calendar facts in the
  test suite; during development the implementation was also
  cross-checked against python-dateutil on generated rule combinations
  (dateutil is not a dependency).

## AI use

Written during the competition window with AI assistance (Muse):
design, implementation, and tests were produced with the model and
reviewed/verified by running the test suite and the dateutil
cross-check described above. The entrant can explain every part.
