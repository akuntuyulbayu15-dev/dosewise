"""Command-line interface for DoseWise (offline, local file only)."""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from . import __version__
from .core import (
    DoseWiseError, adherence_report, add_medication, export_csv,
    find_medication, load_db, mark_dose, parse_date, save_db, schedule_for_date,
)

DEFAULT_DB = "~/.dosewise.json"
DISCLAIMER = ("Reminder aid only - not medical advice. "
              "Always follow your prescription and your clinician's guidance.")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="dosewise",
        description="Privacy-first offline medication schedule & adherence tracker. "
                    + DISCLAIMER)
    p.add_argument("--db", default=DEFAULT_DB,
                   help=f"local JSON data file (default: {DEFAULT_DB})")
    p.add_argument("--version", action="version", version=f"dosewise {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("add", help="add a medication")
    a.add_argument("--name", required=True, help="medication name")
    a.add_argument("--dose", required=True, help='dose text, e.g. "10 mg" or "1 tablet"')
    a.add_argument("--time", action="append", required=True, metavar="HH:MM",
                   help="scheduled time; repeat for multiple times")
    a.add_argument("--start", required=True, metavar="YYYY-MM-DD", help="start date")
    a.add_argument("--end", metavar="YYYY-MM-DD", help="optional end date (inclusive)")
    a.add_argument("--notes", default="", help="optional notes")

    sub.add_parser("list", help="list medications")

    t = sub.add_parser("today", help="show the schedule for a date (default: today)")
    t.add_argument("--date", metavar="YYYY-MM-DD", help="date to show")

    m = sub.add_parser("mark", help="mark a dose taken, missed, or skipped")
    m.add_argument("--id", help="medication id (from: dosewise list)")
    m.add_argument("--name", help="medication name (must be unambiguous)")
    m.add_argument("--date", required=True, metavar="YYYY-MM-DD")
    m.add_argument("--time", required=True, metavar="HH:MM")
    m.add_argument("--status", required=True, choices=["taken", "missed", "skipped"])

    r = sub.add_parser("report", help="adherence report over the last N days")
    r.add_argument("--days", type=int, default=7, help="window size in days (default: 7)")
    r.add_argument("--date", metavar="YYYY-MM-DD",
                   help="last day of the window (default: today)")

    e = sub.add_parser("export", help="export recorded dose events as CSV")
    e.add_argument("--output", required=True, help="CSV file path to write")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    db_path = Path(args.db).expanduser()
    try:
        data = load_db(db_path)
        if args.command == "add":
            med = add_medication(data, args.name, args.dose, args.time,
                                 args.start, args.end, args.notes)
            save_db(db_path, data)
            print(f"Added {med['name']} {med['dose']} at {', '.join(med['times'])} "
                  f"from {med['start_date']}"
                  + (f" to {med['end_date']}" if med["end_date"] else "")
                  + f"  [id: {med['id']}]")
        elif args.command == "list":
            if not data["medications"]:
                print("No medications yet. Add one with: dosewise add --help")
            for med in data["medications"]:
                end = med["end_date"] or "ongoing"
                line = (f"{med['id']}  {med['name']} {med['dose']}  "
                        f"{', '.join(med['times'])}  {med['start_date']}..{end}")
                if med["notes"]:
                    line += f"  ({med['notes']})"
                print(line)
        elif args.command == "today":
            day = parse_date(args.date) if args.date else date.today()
            rows = schedule_for_date(data, day)
            print(f"Schedule for {day.isoformat()}:")
            if not rows:
                print("  (nothing scheduled)")
            for row in rows:
                print(f"  {row['time']}  {row['name']} {row['dose']}  [{row['status']}]"
                      f"  (id: {row['medication_id']})")
        elif args.command == "mark":
            med = find_medication(data, med_id=args.id, name=args.name)
            event = mark_dose(data, med["id"], args.date, args.time, args.status)
            save_db(db_path, data)
            print(f"Marked {med['name']} {event['date']} {event['time']} as {event['status']}.")
        elif args.command == "report":
            end_day = parse_date(args.date) if args.date else date.today()
            rep = adherence_report(data, args.days, end_day)
            pct = ("n/a (nothing scheduled)" if rep["adherence_percent"] is None
                   else f"{rep['adherence_percent']:.1f}%")
            print(f"Adherence {rep['start_date']}..{rep['end_date']} "
                  f"({rep['days']} days): {pct}")
            print(f"  scheduled: {rep['scheduled']}  taken: {rep['taken']}  "
                  f"missed: {rep['missed']}  skipped: {rep['skipped']}  "
                  f"unmarked: {rep['unmarked']}")
            if rep["missed_list"]:
                print("  missed doses:")
                for row in rep["missed_list"]:
                    print(f"    {row['date']} {row['time']}  {row['name']} {row['dose']}"
                          f"  [{row['status']}]")
        elif args.command == "export":
            out = export_csv(data, args.output)
            print(f"Wrote {len(data['events'])} recorded event(s) to {out}")
    except DoseWiseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
