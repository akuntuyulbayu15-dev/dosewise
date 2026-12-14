"""Core logic for DoseWise.

Privacy-first by design: data lives in one local JSON file chosen by the
user. This module performs no network access and never prints or logs
medication data; callers decide what to display or export.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import tempfile
import uuid
from datetime import date, timedelta
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
STATUSES = ("taken", "missed", "skipped")
_TIME_RE = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class DoseWiseError(Exception):
    """User-facing error (invalid input or unreadable database)."""


def _clean_text(value: str, field: str, max_len: int, required: bool = True) -> str:
    if not isinstance(value, str):
        raise DoseWiseError(f"{field} must be text")
    value = value.strip()
    if required and not value:
        raise DoseWiseError(f"{field} must not be empty")
    if len(value) > max_len:
        raise DoseWiseError(f"{field} must be at most {max_len} characters")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise DoseWiseError(f"{field} must not contain control characters")
    return value


def parse_date(value: str, field: str = "date") -> date:
    if not isinstance(value, str) or not _DATE_RE.match(value):
        raise DoseWiseError(f"{field} must be YYYY-MM-DD, got {value!r}")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise DoseWiseError(f"{field} is not a real calendar date: {value!r}") from None


def validate_time(value: str) -> str:
    if not isinstance(value, str) or not _TIME_RE.match(value):
        raise DoseWiseError(f"time must be HH:MM (00:00-23:59), got {value!r}")
    return value


def empty_db() -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "medications": [], "events": []}


def _validate_db(data: Any, path: Path) -> dict[str, Any]:
    def bad(reason: str) -> DoseWiseError:
        return DoseWiseError(
            f"database {path} is corrupt or unsupported ({reason}); "
            "it was left untouched. Fix it manually or use a different --db path."
        )
    if not isinstance(data, dict):
        raise bad("top level is not an object")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise bad(f"schema_version must be {SCHEMA_VERSION}")
    if not isinstance(data.get("medications"), list) or not isinstance(data.get("events"), list):
        raise bad("medications/events must be lists")
    for med in data["medications"]:
        if not isinstance(med, dict):
            raise bad("medication entry is not an object")
        for key in ("id", "name", "dose", "times", "start_date", "end_date", "notes"):
            if key not in med:
                raise bad(f"medication missing {key}")
        try:
            _clean_text(med["id"], "id", 64)
            _clean_text(med["name"], "name", 200)
            _clean_text(med["dose"], "dose", 200)
            _clean_text(med["notes"], "notes", 2000, required=False)
            if not isinstance(med["times"], list) or not med["times"]:
                raise DoseWiseError("times must be a non-empty list")
            for t in med["times"]:
                validate_time(t)
            start = parse_date(med["start_date"], "start_date")
            if med["end_date"] is not None and parse_date(med["end_date"], "end_date") < start:
                raise DoseWiseError("end_date before start_date")
        except DoseWiseError as exc:
            raise bad(str(exc)) from None
    ids = [m["id"] for m in data["medications"]]
    if len(set(ids)) != len(ids):
        raise bad("duplicate medication id")
    for ev in data["events"]:
        if not isinstance(ev, dict) or not {"medication_id", "date", "time", "status"} <= set(ev):
            raise bad("event entry is malformed")
        try:
            _clean_text(ev["medication_id"], "medication_id", 64)
            parse_date(ev["date"])
            validate_time(ev["time"])
        except DoseWiseError as exc:
            raise bad(str(exc)) from None
        if ev["status"] not in STATUSES:
            raise bad(f"unknown status {ev['status']!r}")
    return data


def load_db(path: str | Path) -> dict[str, Any]:
    """Load the database. A missing file means an empty database.

    A corrupt file raises DoseWiseError and is never overwritten.
    """
    p = Path(path).expanduser()
    if not p.exists():
        return empty_db()
    try:
        raw = p.read_text(encoding="utf-8")
    except OSError as exc:
        raise DoseWiseError(f"cannot read database {p}: {exc}") from None
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise DoseWiseError(
            f"database {p} is corrupt (invalid JSON: {exc}); "
            "it was left untouched. Fix it manually or use a different --db path."
        ) from None
    return _validate_db(data, p)


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        try:
            os.fchmod(fd, 0o600)
        except (AttributeError, OSError):
            pass  # best effort on platforms without POSIX permissions
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def save_db(path: str | Path, data: dict[str, Any]) -> None:
    """Atomically write the database (temp file + os.replace), mode 0600."""
    p = Path(path).expanduser()
    _validate_db(data, p)
    _atomic_write_text(p, json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n")


def add_medication(
    data: dict[str, Any],
    name: str,
    dose: str,
    times: list[str],
    start_date: str,
    end_date: str | None = None,
    notes: str = "",
) -> dict[str, Any]:
    name = _clean_text(name, "name", 200)
    dose = _clean_text(dose, "dose", 200)
    notes = _clean_text(notes or "", "notes", 2000, required=False)
    if not times:
        raise DoseWiseError("at least one --time HH:MM is required")
    if len(times) > 24:
        raise DoseWiseError("at most 24 times per day")
    clean_times = sorted({validate_time(t.strip()) for t in times})
    start = parse_date(start_date, "start_date")
    end = parse_date(end_date, "end_date") if end_date else None
    if end is not None and end < start:
        raise DoseWiseError("end_date must not be before start_date")
    med = {
        "id": uuid.uuid4().hex[:12],
        "name": name,
        "dose": dose,
        "times": clean_times,
        "start_date": start.isoformat(),
        "end_date": end.isoformat() if end else None,
        "notes": notes,
    }
    data["medications"].append(med)
    return med


def find_medication(data: dict[str, Any], med_id: str | None = None,
                    name: str | None = None) -> dict[str, Any]:
    if med_id:
        for med in data["medications"]:
            if med["id"] == med_id:
                return med
        raise DoseWiseError(f"no medication with id {med_id!r} (see: dosewise list)")
    if name:
        matches = [m for m in data["medications"] if m["name"].lower() == name.strip().lower()]
        if len(matches) == 1:
            return matches[0]
        if not matches:
            raise DoseWiseError(f"no medication named {name!r} (see: dosewise list)")
        raise DoseWiseError(f"name {name!r} is ambiguous; use --id instead")
    raise DoseWiseError("provide --id or --name")


def schedule_for_date(data: dict[str, Any], day: date) -> list[dict[str, Any]]:
    """Expand scheduled dose instances for one date, with recorded status."""
    status_by_key = {(e["medication_id"], e["date"], e["time"]): e["status"]
                     for e in data["events"]}
    out: list[dict[str, Any]] = []
    for med in data["medications"]:
        start = parse_date(med["start_date"])
        end = parse_date(med["end_date"]) if med["end_date"] else None
        if day < start or (end is not None and day > end):
            continue
        for t in med["times"]:
            out.append({
                "medication_id": med["id"],
                "name": med["name"],
                "dose": med["dose"],
                "date": day.isoformat(),
                "time": t,
                "status": status_by_key.get((med["id"], day.isoformat(), t), "unmarked"),
            })
    out.sort(key=lambda r: (r["time"], r["name"].lower()))
    return out


def mark_dose(data: dict[str, Any], med_id: str, day: str, time: str,
              status: str) -> dict[str, Any]:
    """Record taken/missed/skipped for one scheduled instance.

    Marking the same instance again replaces the previous status, so
    repeating the same mark is idempotent.
    """
    if status not in STATUSES:
        raise DoseWiseError(f"status must be one of {', '.join(STATUSES)}")
    d = parse_date(day)
    t = validate_time(time)
    med = find_medication(data, med_id=med_id)
    start = parse_date(med["start_date"])
    end = parse_date(med["end_date"]) if med["end_date"] else None
    if d < start or (end is not None and d > end):
        raise DoseWiseError(f"{med['name']} is not scheduled on {d.isoformat()}")
    if t not in med["times"]:
        raise DoseWiseError(
            f"{med['name']} has no {t} dose (scheduled: {', '.join(med['times'])})")
    event = {"medication_id": med["id"], "date": d.isoformat(), "time": t, "status": status}
    data["events"] = [e for e in data["events"]
                      if not (e["medication_id"] == med["id"]
                              and e["date"] == event["date"] and e["time"] == t)]
    data["events"].append(event)
    data["events"].sort(key=lambda e: (e["date"], e["time"], e["medication_id"]))
    return event


def adherence_report(data: dict[str, Any], days: int, end_day: date) -> dict[str, Any]:
    """Adherence over the `days`-day window ending on `end_day` (inclusive)."""
    if not isinstance(days, int) or isinstance(days, bool) or days < 1 or days > 3650:
        raise DoseWiseError("--days must be between 1 and 3650")
    start_day = end_day - timedelta(days=days - 1)
    scheduled = taken = missed = skipped = unmarked = 0
    missed_list: list[dict[str, Any]] = []
    day = start_day
    while day <= end_day:
        for row in schedule_for_date(data, day):
            scheduled += 1
            st = row["status"]
            if st == "taken":
                taken += 1
            elif st == "skipped":
                skipped += 1
            elif st == "missed":
                missed += 1
                missed_list.append(row)
            else:
                unmarked += 1
                if day < end_day:  # past dose never marked: surface as missed
                    missed_list.append({**row, "status": "missed (unmarked)"})
        day += timedelta(days=1)
    percent = (taken / scheduled * 100.0) if scheduled else None
    return {
        "start_date": start_day.isoformat(),
        "end_date": end_day.isoformat(),
        "days": days,
        "scheduled": scheduled,
        "taken": taken,
        "missed": missed,
        "skipped": skipped,
        "unmarked": unmarked,
        "adherence_percent": percent,
        "missed_list": missed_list,
    }


def _csv_safe(value: str) -> str:
    # Neutralise spreadsheet formula injection in exported text cells.
    if value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def events_to_csv(data: dict[str, Any]) -> str:
    """CSV of recorded dose events (only what the user marked)."""
    names = {m["id"]: m for m in data["medications"]}
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["date", "time", "medication_id", "name", "dose", "status"])
    for e in sorted(data["events"], key=lambda x: (x["date"], x["time"], x["medication_id"])):
        med = names.get(e["medication_id"], {})
        writer.writerow([
            e["date"], e["time"], e["medication_id"],
            _csv_safe(str(med.get("name", ""))),
            _csv_safe(str(med.get("dose", ""))),
            e["status"],
        ])
    return buf.getvalue()


def export_csv(data: dict[str, Any], output: str | Path) -> Path:
    p = Path(output).expanduser()
    _atomic_write_text(p, events_to_csv(data))
    return p
