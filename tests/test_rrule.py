"""Tests for rrule.py. Run from repo root:  python3 -m unittest discover -v

Expected values are RFC 5545 examples or hand-derived calendar facts,
cross-checked during development against python-dateutil (not a runtime
or test dependency).
"""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rrule import RRULEError, expand, parse_rrule  # noqa: E402

DT = datetime(1997, 9, 2, 9, 0)  # a Tuesday


def dates(dtstart, rule, **kw):
    return [d.strftime("%Y-%m-%d") for d in expand(dtstart, rule, **kw)]


class TestExpansion(unittest.TestCase):
    def test_daily_count(self):
        self.assertEqual(dates(DT, "FREQ=DAILY;COUNT=5"),
                         ["1997-09-02", "1997-09-03", "1997-09-04",
                          "1997-09-05", "1997-09-06"])

    def test_daily_interval_until_inclusive(self):
        self.assertEqual(
            dates(DT, "FREQ=DAILY;INTERVAL=2;UNTIL=19970908T090000"),
            ["1997-09-02", "1997-09-04", "1997-09-06", "1997-09-08"])

    def test_daily_weekday_filter(self):
        self.assertEqual(dates(DT, "FREQ=DAILY;COUNT=5;BYDAY=MO,TU,WE,TH,FR"),
                         ["1997-09-02", "1997-09-03", "1997-09-04",
                          "1997-09-05", "1997-09-08"])

    def test_weekly_byday(self):
        self.assertEqual(dates(DT, "FREQ=WEEKLY;COUNT=4;BYDAY=TU,TH"),
                         ["1997-09-02", "1997-09-04", "1997-09-09",
                          "1997-09-11"])

    def test_weekly_default_weekday_and_interval(self):
        self.assertEqual(dates(DT, "FREQ=WEEKLY;INTERVAL=2;COUNT=3"),
                         ["1997-09-02", "1997-09-16", "1997-09-30"])

    def test_weekly_wkst_changes_interval_anchor(self):
        # DTSTART Wed 1997-09-03; every 2nd week on Sunday.
        start = datetime(1997, 9, 3, 9, 0)
        self.assertEqual(
            dates(start, "FREQ=WEEKLY;INTERVAL=2;COUNT=3;BYDAY=SU;WKST=MO"),
            ["1997-09-07", "1997-09-21", "1997-10-05"])
        self.assertEqual(
            dates(start, "FREQ=WEEKLY;INTERVAL=2;COUNT=3;BYDAY=SU;WKST=SU"),
            ["1997-09-14", "1997-09-28", "1997-10-12"])

    def test_monthly_first_friday(self):
        self.assertEqual(
            dates(datetime(1997, 9, 5, 9), "FREQ=MONTHLY;COUNT=4;BYDAY=1FR"),
            ["1997-09-05", "1997-10-03", "1997-11-07", "1997-12-05"])

    def test_monthly_last_friday(self):
        self.assertEqual(dates(DT, "FREQ=MONTHLY;COUNT=3;BYDAY=-1FR"),
                         ["1997-09-26", "1997-10-31", "1997-11-28"])

    def test_monthly_negative_monthday(self):
        self.assertEqual(dates(DT, "FREQ=MONTHLY;COUNT=3;BYMONTHDAY=-3"),
                         ["1997-09-28", "1997-10-29", "1997-11-28"])

    def test_monthly_31st_skips_short_months(self):
        self.assertEqual(
            dates(datetime(2026, 1, 31, 9), "FREQ=MONTHLY;COUNT=4"),
            ["2026-01-31", "2026-03-31", "2026-05-31", "2026-07-31"])

    def test_monthly_friday_the_13th_intersection(self):
        self.assertEqual(
            dates(DT, "FREQ=MONTHLY;COUNT=3;BYDAY=FR;BYMONTHDAY=13"),
            ["1998-02-13", "1998-03-13", "1998-11-13"])

    def test_monthly_bysetpos_last_weekday(self):
        self.assertEqual(
            dates(DT, "FREQ=MONTHLY;COUNT=3;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1"),
            ["1997-09-30", "1997-10-31", "1997-11-28"])

    def test_bysetpos_out_of_range_yields_nothing_that_period(self):
        # Only one candidate day per month; position 2 never exists, so the
        # rule can never produce -> loud failure, not an infinite loop.
        with self.assertRaises(RRULEError):
            expand(DT, "FREQ=MONTHLY;COUNT=1;BYMONTHDAY=15;BYSETPOS=2")

    def test_yearly_leap_day_skips_non_leap(self):
        self.assertEqual(dates(datetime(2020, 2, 29, 9), "FREQ=YEARLY;COUNT=3"),
                         ["2020-02-29", "2024-02-29", "2028-02-29"])

    def test_yearly_bymonth_byday(self):
        self.assertEqual(
            dates(DT, "FREQ=YEARLY;COUNT=3;BYMONTH=1;BYDAY=SU,MO,TU,WE,TH,FR,SA"),
            ["1998-01-01", "1998-01-02", "1998-01-03"])

    def test_yearly_ordinal_byday_counts_within_year(self):
        self.assertEqual(dates(DT, "FREQ=YEARLY;COUNT=3;BYDAY=20MO"),
                         ["1998-05-18", "1999-05-17", "2000-05-15"])
        self.assertEqual(dates(DT, "FREQ=YEARLY;COUNT=2;BYDAY=1MO"),
                         ["1998-01-05", "1999-01-04"])
        self.assertEqual(dates(DT, "FREQ=YEARLY;COUNT=2;BYDAY=-1SU"),
                         ["1997-12-28", "1998-12-27"])

    def test_yearly_us_election_day(self):
        self.assertEqual(
            dates(datetime(1996, 11, 5, 9),
                  "FREQ=YEARLY;INTERVAL=4;COUNT=3;BYMONTH=11;BYDAY=TU;"
                  "BYMONTHDAY=2,3,4,5,6,7,8"),
            ["1996-11-05", "2000-11-07", "2004-11-02"])

    def test_dtstart_not_matching_rule_is_not_forced_in(self):
        self.assertEqual(dates(DT, "FREQ=WEEKLY;COUNT=2;BYDAY=TH"),
                         ["1997-09-04", "1997-09-11"])

    def test_time_of_day_preserved_and_utc(self):
        start = datetime(2026, 12, 19, 8, 47, 30, tzinfo=timezone.utc)
        out = expand(start, "FREQ=DAILY;COUNT=2;UNTIL=20261225T000000Z"
                     .replace(";UNTIL=20261225T000000Z", ""))
        self.assertEqual([d.isoformat() for d in out],
                         ["2026-12-19T08:47:30+00:00",
                          "2026-12-20T08:47:30+00:00"])
        out = expand(start, "FREQ=DAILY;UNTIL=20261220T084730Z")
        self.assertEqual(len(out), 2)


class TestHostileInput(unittest.TestCase):
    def assert_bad(self, rule, dtstart=DT):
        with self.assertRaises(RRULEError, msg=rule):
            expand(dtstart, rule)

    def test_structure(self):
        for rule in ["", "COUNT=3", "FREQ=DAILY;FREQ=WEEKLY",
                     "FREQ=DAILY;FOO=1", "freq=daily;count=3",
                     "FREQ=daily;COUNT=3", "FREQ=HOURLY;COUNT=3",
                     "FREQ=DAILY;", ";FREQ=DAILY", "FREQ", "FREQ=",
                     "RRULE:FREQ=DAILY;COUNT=3", "FREQ=DAILY;COUNT",
                     "FREQ =DAILY;COUNT=3", "FREQ=DAILY; COUNT=3",
                     "FREQ=DAILY;\nCOUNT=3", "FREQ=DAILY;COUNT=3\r\nX:Y",
                     "FREQ=DAILY;COUNT=３", "FREQ=DAILY;COUNT=3;BYDAY=MO,MO"]:
            self.assert_bad(rule)

    def test_overlong_input(self):
        self.assert_bad("FREQ=DAILY;COUNT=3;BYDAY=" + "MO," * 2000 + "TU")

    def test_unsupported_parts_fail_loudly(self):
        for key in ["BYHOUR=9", "BYMINUTE=30", "BYSECOND=0", "BYWEEKNO=20",
                    "BYYEARDAY=100", "BYEASTER=0"]:
            self.assert_bad(f"FREQ=DAILY;COUNT=3;{key}")

    def test_numeric_ranges(self):
        for rule in ["FREQ=DAILY;INTERVAL=0;COUNT=3",
                     "FREQ=DAILY;INTERVAL=-1;COUNT=3",
                     "FREQ=DAILY;INTERVAL=1.5;COUNT=3",
                     "FREQ=DAILY;COUNT=0", "FREQ=DAILY;COUNT=-3",
                     "FREQ=DAILY;COUNT=three",
                     "FREQ=MONTHLY;COUNT=3;BYMONTHDAY=0",
                     "FREQ=MONTHLY;COUNT=3;BYMONTHDAY=32",
                     "FREQ=MONTHLY;COUNT=3;BYMONTHDAY=-32",
                     "FREQ=YEARLY;COUNT=3;BYMONTH=0",
                     "FREQ=YEARLY;COUNT=3;BYMONTH=13",
                     "FREQ=MONTHLY;COUNT=3;BYSETPOS=0",
                     "FREQ=MONTHLY;COUNT=3;BYSETPOS=367",
                     "FREQ=MONTHLY;COUNT=3;BYDAY=0MO",
                     "FREQ=MONTHLY;COUNT=3;BYDAY=6MO",
                     "FREQ=YEARLY;COUNT=3;BYDAY=54MO",
                     "FREQ=WEEKLY;COUNT=3;BYDAY=1MO",
                     "FREQ=DAILY;COUNT=3;BYDAY=-1FR",
                     "FREQ=DAILY;COUNT=3;BYDAY=XX",
                     "FREQ=WEEKLY;COUNT=3;WKST=XX"]:
            self.assert_bad(rule)

    def test_count_and_until_together(self):
        self.assert_bad("FREQ=DAILY;COUNT=3;UNTIL=19970910T090000")

    def test_until_problems(self):
        for rule in ["FREQ=DAILY;UNTIL=1997-09-10",
                     "FREQ=DAILY;UNTIL=19971301T090000",
                     "FREQ=DAILY;UNTIL=19970910T250000",
                     "FREQ=DAILY;UNTIL=19970901T090000",   # before DTSTART
                     "FREQ=DAILY;UNTIL=19970910",          # date vs datetime
                     "FREQ=DAILY;UNTIL=19970910T090000Z"]:  # Z vs naive
            self.assert_bad(rule)

    def test_unbounded_and_cap(self):
        self.assert_bad("FREQ=DAILY")                       # no COUNT/UNTIL
        self.assert_bad("FREQ=DAILY;COUNT=10001")           # over default cap
        with self.assertRaises(RRULEError):
            expand(DT, "FREQ=DAILY;COUNT=10", cap=5)
        self.assertEqual(len(expand(DT, "FREQ=DAILY;COUNT=5", cap=5)), 5)

    def test_impossible_rule_fails_instead_of_hanging(self):
        self.assert_bad("FREQ=MONTHLY;COUNT=1;BYMONTH=2;BYMONTHDAY=31")

    def test_dtstart_type(self):
        with self.assertRaises(RRULEError):
            expand("1997-09-02", "FREQ=DAILY;COUNT=3")
        from datetime import timedelta, timezone as tz
        with self.assertRaises(RRULEError):  # non-UTC offset: no tz database
            expand(datetime(2026, 1, 1, tzinfo=tz(timedelta(hours=8))),
                   "FREQ=DAILY;COUNT=3")

    def test_parse_only(self):
        rule = parse_rrule("FREQ=MONTHLY;INTERVAL=2;BYDAY=-1FR;WKST=SU")
        self.assertEqual((rule.freq, rule.interval, rule.byday, rule.wkst),
                         ("MONTHLY", 2, ((-1, 4),), 6))


if __name__ == "__main__":
    unittest.main()
