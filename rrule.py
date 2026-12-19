"""iCalendar RRULE expander (RFC 5545 subset), pure standard library.

Supported: FREQ=DAILY|WEEKLY|MONTHLY|YEARLY, INTERVAL, COUNT, UNTIL,
BYDAY (incl. ordinals like 2MO / -1FR), BYMONTHDAY (incl. negatives),
BYMONTH, BYSETPOS, WKST.

Explicitly unsupported (loud failure, never silent): BYHOUR, BYMINUTE,
BYSECOND, BYWEEKNO, BYYEARDAY, BYEASTER, timezone-database conversion.
DTSTART must be naive or UTC-aware; every occurrence carries DTSTART's
time-of-day. Occurrences are the rule-matching instants >= DTSTART
(DTSTART itself is included only if it matches the rule).

All malformed or hostile input raises ValueError with a specific message.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

__all__ = ["Rule", "parse_rrule", "expand", "RRULEError"]

MAX_INPUT_LEN = 4096
DEFAULT_CAP = 10_000
_WEEKDAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
_SUPPORTED = {"FREQ", "INTERVAL", "COUNT", "UNTIL", "BYDAY", "BYMONTHDAY",
              "BYMONTH", "BYSETPOS", "WKST"}
_UNSUPPORTED = {"BYHOUR", "BYMINUTE", "BYSECOND", "BYWEEKNO", "BYYEARDAY",
                "BYEASTER"}
_FREQS = {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}
_INT_RE = re.compile(r"^[+-]?\d+$")
_BYDAY_RE = re.compile(r"^([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)$")


class RRULEError(ValueError):
    """Raised for any malformed, unsupported, or unbounded RRULE."""


@dataclass(frozen=True)
class Rule:
    freq: str
    interval: int = 1
    count: int | None = None
    until: date | datetime | None = None  # date = inclusive whole day
    byday: tuple[tuple[int | None, int], ...] = ()  # (ordinal, weekday)
    bymonthday: tuple[int, ...] = ()
    bymonth: tuple[int, ...] = ()
    bysetpos: tuple[int, ...] = ()
    wkst: int = 0  # Monday, RFC default


def _parse_int_list(value: str, key: str, lo: int, hi: int) -> tuple[int, ...]:
    out = []
    for part in value.split(","):
        if not _INT_RE.match(part):
            raise RRULEError(f"{key}: not an integer: {part!r}")
        n = int(part)
        if n == 0 or not lo <= n <= hi:
            raise RRULEError(f"{key}: value {n} out of range [{lo},{hi}] excl. 0")
        out.append(n)
    if len(set(out)) != len(out):
        raise RRULEError(f"{key}: duplicate values")
    return tuple(out)


def _parse_until(value: str) -> date | datetime:
    if re.fullmatch(r"\d{8}", value):
        try:
            return datetime.strptime(value, "%Y%m%d").date()
        except ValueError as e:
            raise RRULEError(f"UNTIL: invalid date {value!r}") from e
    m = re.fullmatch(r"(\d{8}T\d{6})(Z)?", value)
    if not m:
        raise RRULEError(f"UNTIL: malformed {value!r} (want YYYYMMDD or YYYYMMDDTHHMMSS[Z])")
    try:
        dt = datetime.strptime(m.group(1), "%Y%m%dT%H%M%S")
    except ValueError as e:
        raise RRULEError(f"UNTIL: invalid datetime {value!r}") from e
    return dt.replace(tzinfo=timezone.utc) if m.group(2) else dt


def parse_rrule(text: str) -> Rule:
    """Parse an RRULE value (the part after 'RRULE:') into a Rule."""
    if not isinstance(text, str):
        raise RRULEError("RRULE must be a string")
    if not text:
        raise RRULEError("RRULE is empty")
    if len(text) > MAX_INPUT_LEN:
        raise RRULEError(f"RRULE longer than {MAX_INPUT_LEN} characters")
    if any(ord(c) > 127 for c in text):
        raise RRULEError("RRULE contains non-ASCII characters")
    if any(c.isspace() for c in text):
        raise RRULEError("RRULE contains whitespace")
    if text.upper().startswith("RRULE:"):
        raise RRULEError("pass the RRULE value only, without the 'RRULE:' prefix")

    parts: dict[str, str] = {}
    for chunk in text.split(";"):
        if not chunk or "=" not in chunk:
            raise RRULEError(f"malformed RRULE part: {chunk!r}")
        key, _, value = chunk.partition("=")
        if key != key.upper() or not re.fullmatch(r"[A-Z]+", key):
            raise RRULEError(f"RRULE key must be uppercase A-Z: {key!r}")
        if key in parts:
            raise RRULEError(f"duplicate RRULE key: {key}")
        if key in _UNSUPPORTED:
            raise RRULEError(f"unsupported RRULE part: {key}")
        if key not in _SUPPORTED:
            raise RRULEError(f"unknown RRULE key: {key}")
        if not value:
            raise RRULEError(f"{key}: empty value")
        parts[key] = value

    if "FREQ" not in parts:
        raise RRULEError("RRULE missing FREQ")
    freq = parts["FREQ"]
    if freq not in _FREQS:
        raise RRULEError(f"unsupported FREQ: {freq!r} (supported: {sorted(_FREQS)})")

    def positive_int(key: str) -> int | None:
        if key not in parts:
            return None
        v = parts[key]
        if not _INT_RE.match(v) or int(v) < 1:
            raise RRULEError(f"{key} must be a positive integer, got {v!r}")
        return int(v)

    interval = positive_int("INTERVAL") or 1
    count = positive_int("COUNT")
    until = _parse_until(parts["UNTIL"]) if "UNTIL" in parts else None
    if count is not None and until is not None:
        raise RRULEError("COUNT and UNTIL must not both be present (RFC 5545)")

    byday: list[tuple[int | None, int]] = []
    if "BYDAY" in parts:
        for part in parts["BYDAY"].split(","):
            m = _BYDAY_RE.match(part)
            if not m:
                raise RRULEError(f"BYDAY: malformed entry {part!r}")
            ordinal = int(m.group(1)) if m.group(1) else None
            if ordinal is not None:
                if ordinal == 0 or abs(ordinal) > 53:
                    raise RRULEError(f"BYDAY: ordinal out of range in {part!r}")
                if freq in ("DAILY", "WEEKLY"):
                    raise RRULEError(f"BYDAY ordinal not allowed with FREQ={freq}: {part!r}")
                if freq == "MONTHLY" and abs(ordinal) > 5:
                    raise RRULEError(f"BYDAY: monthly ordinal beyond 5 in {part!r}")
            byday.append((ordinal, _WEEKDAYS[m.group(2)]))
        if len(set(byday)) != len(byday):
            raise RRULEError("BYDAY: duplicate values")

    wkst = 0
    if "WKST" in parts:
        if parts["WKST"] not in _WEEKDAYS:
            raise RRULEError(f"WKST: invalid weekday {parts['WKST']!r}")
        wkst = _WEEKDAYS[parts["WKST"]]

    return Rule(
        freq=freq, interval=interval, count=count, until=until,
        byday=tuple(byday),
        bymonthday=_parse_int_list(parts["BYMONTHDAY"], "BYMONTHDAY", -31, 31)
        if "BYMONTHDAY" in parts else (),
        bymonth=_parse_int_list(parts["BYMONTH"], "BYMONTH", 1, 12)
        if "BYMONTH" in parts else (),
        bysetpos=_parse_int_list(parts["BYSETPOS"], "BYSETPOS", -366, 366)
        if "BYSETPOS" in parts else (),
        wkst=wkst,
    )


# ---------- candidate-day helpers ----------

def _month_days(year: int, month: int, rule: Rule,
                default_day: int | None) -> list[date]:
    """Days of one month selected by BYMONTHDAY/BYDAY (intersection if both)."""
    ndays = calendar.monthrange(year, month)[1]
    by_md: set[int] | None = None
    if rule.bymonthday:
        by_md = set()
        for md in rule.bymonthday:
            d = md if md > 0 else ndays + md + 1
            if 1 <= d <= ndays:
                by_md.add(d)
    by_wd: set[int] | None = None
    if rule.byday:
        by_wd = set()
        for ordinal, wd in rule.byday:
            hits = [d for d in range(1, ndays + 1)
                    if date(year, month, d).weekday() == wd]
            if ordinal is None:
                by_wd.update(hits)
            elif abs(ordinal) <= 5:
                idx = ordinal - 1 if ordinal > 0 else ordinal
                if -len(hits) <= idx < len(hits):
                    by_wd.add(hits[idx])
            # |ordinal|>5 only meaningful yearly-without-BYMONTH; handled there
    if by_md is not None and by_wd is not None:
        days = by_md & by_wd
    elif by_md is not None:
        days = by_md
    elif by_wd is not None:
        days = by_wd
    elif default_day is not None and default_day <= ndays:
        days = {default_day}
    else:
        days = set()
    return [date(year, month, d) for d in sorted(days)]


def _apply_bysetpos(days: list[date], rule: Rule) -> list[date]:
    if not rule.bysetpos:
        return days
    out = []
    for pos in rule.bysetpos:
        idx = pos - 1 if pos > 0 else pos
        if -len(days) <= idx < len(days):  # out-of-range position: no day
            out.append(days[idx])
    return sorted(set(out))


def _periods(rule: Rule, start: date):
    """Yield candidate day-lists, one per period, in chronological order."""
    if rule.freq == "DAILY":
        d = start
        while True:
            days = [d]
            if rule.bymonth and d.month not in rule.bymonth:
                days = []
            if rule.bymonthday:
                nd = calendar.monthrange(d.year, d.month)[1]
                if d.day not in {md if md > 0 else nd + md + 1
                                 for md in rule.bymonthday}:
                    days = []
            if rule.byday and d.weekday() not in {wd for _, wd in rule.byday}:
                days = []
            yield _apply_bysetpos(days, rule)
            d += timedelta(days=rule.interval)
    elif rule.freq == "WEEKLY":
        offset = (start.weekday() - rule.wkst) % 7
        week = start - timedelta(days=offset)
        weekdays = sorted({wd for _, wd in rule.byday} or {start.weekday()})
        while True:
            days = []
            for wd in weekdays:
                d = week + timedelta(days=(wd - rule.wkst) % 7)
                if rule.bymonth and d.month not in rule.bymonth:
                    continue
                if rule.bymonthday:
                    nd = calendar.monthrange(d.year, d.month)[1]
                    if d.day not in {md if md > 0 else nd + md + 1
                                     for md in rule.bymonthday}:
                        continue
                days.append(d)
            yield _apply_bysetpos(sorted(days), rule)
            week += timedelta(weeks=rule.interval)
    elif rule.freq == "MONTHLY":
        year, month = start.year, start.month
        while True:
            if rule.bymonth and month not in rule.bymonth:
                yield []
            else:
                yield _apply_bysetpos(
                    _month_days(year, month, rule, start.day), rule)
            month += rule.interval
            year, month = year + (month - 1) // 12, (month - 1) % 12 + 1
    else:  # YEARLY
        year = start.year
        while True:
            days: list[date] = []
            if not rule.byday and not rule.bymonthday:
                for month in (rule.bymonth or (start.month,)):
                    if start.day <= calendar.monthrange(year, month)[1]:
                        days.append(date(year, month, start.day))
            else:
                months = rule.bymonth or range(1, 13)
                by_md: set[date] | None = None
                if rule.bymonthday:
                    by_md = set()
                    for month in months:
                        nd = calendar.monthrange(year, month)[1]
                        for md in rule.bymonthday:
                            d = md if md > 0 else nd + md + 1
                            if 1 <= d <= nd:
                                by_md.add(date(year, month, d))
                by_wd: set[date] | None = None
                if rule.byday:
                    by_wd = set()
                    if rule.bymonth:
                        # ordinal counts within each selected month
                        for month in months:
                            by_wd.update(_month_days(
                                year, month,
                                Rule(freq="YEARLY", byday=rule.byday), None))
                    else:
                        # ordinal counts within the whole year, e.g. 20MO, -1SU
                        jan1 = date(year, 1, 1)
                        ndays = 366 if calendar.isleap(year) else 365
                        for ordinal, wd in rule.byday:
                            hits = [jan1 + timedelta(days=i)
                                    for i in range(ndays)
                                    if (jan1 + timedelta(days=i)).weekday() == wd]
                            if ordinal is None:
                                by_wd.update(hits)
                            else:
                                idx = ordinal - 1 if ordinal > 0 else ordinal
                                if -len(hits) <= idx < len(hits):
                                    by_wd.add(hits[idx])
                if by_md is not None and by_wd is not None:
                    days = sorted(by_md & by_wd)
                elif by_md is not None:
                    days = sorted(by_md)
                elif by_wd is not None:
                    days = sorted(by_wd)
            yield _apply_bysetpos(sorted(set(days)), rule)
            year += rule.interval


def expand(dtstart: datetime, rrule: str | Rule,
           cap: int = DEFAULT_CAP) -> list[datetime]:
    """Expand `rrule` from `dtstart`; raise RRULEError on any problem.

    `cap` bounds the result: a rule that would produce more than `cap`
    occurrences (including unbounded rules with no COUNT/UNTIL) raises
    instead of running forever.
    """
    if not isinstance(dtstart, datetime):
        raise RRULEError("DTSTART must be a datetime")
    if cap < 1:
        raise RRULEError("cap must be positive")
    rule = parse_rrule(rrule) if isinstance(rrule, str) else rrule
    if rule.count is not None and rule.count > cap:
        raise RRULEError(f"COUNT={rule.count} exceeds cap {cap}")

    aware = dtstart.tzinfo is not None
    if aware and dtstart.utcoffset() != timedelta(0):
        raise RRULEError("only naive or UTC DTSTART supported (no tz database)")
    if isinstance(rule.until, datetime):
        if aware != (rule.until.tzinfo is not None):
            raise RRULEError("UNTIL/DTSTART timezone mismatch "
                             "(UTC DTSTART needs UNTIL with Z, naive needs no Z)")
        if rule.until < dtstart:
            raise RRULEError("UNTIL is before DTSTART")
    elif isinstance(rule.until, date):
        # RFC 5545: UNTIL must have the same value type as DTSTART.
        raise RRULEError("UNTIL is a date but DTSTART is a datetime; "
                         "use UNTIL=YYYYMMDDTHHMMSS[Z]")

    out: list[datetime] = []
    empty_periods = 0
    periods = _periods(rule, dtstart.date())
    while True:
        try:
            days = next(periods)
        except (OverflowError, ValueError) as e:
            raise RRULEError("expansion runs beyond year 9999") from e
        produced = False
        for d in days:
            occ = datetime(d.year, d.month, d.day, dtstart.hour,
                           dtstart.minute, dtstart.second,
                           dtstart.microsecond, tzinfo=dtstart.tzinfo)
            if occ < dtstart:
                continue
            if isinstance(rule.until, datetime) and occ > rule.until:
                return out
            out.append(occ)
            produced = True
            if rule.count is not None and len(out) >= rule.count:
                return out
            if len(out) > cap:
                raise RRULEError(
                    f"expansion exceeds cap {cap} (unbounded rule? add COUNT/UNTIL)")
        # Termination guards for rules that can never / no longer produce.
        empty_periods = 0 if produced or days else empty_periods + 1
        if empty_periods > 4000:
            raise RRULEError("rule produces no occurrences (4000 empty periods)")
        if rule.count is None and rule.until is None and len(out) >= cap:
            raise RRULEError(
                f"expansion exceeds cap {cap} (unbounded rule? add COUNT/UNTIL)")
    return out  # pragma: no cover - _periods is infinite
