import csv
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dosewise.core import (  # noqa: E402
    DoseWiseError, adherence_report, add_medication, empty_db, events_to_csv,
    export_csv, load_db, mark_dose, save_db, schedule_for_date,
)


def sample_db():
    data = empty_db()
    med = add_medication(data, "ExampleMed", "10 mg", ["20:00", "08:00"],
                         "2026-01-01", "2026-01-10", "with food")
    return data, med


class TestAddList(unittest.TestCase):
    def test_add_sorts_and_dedupes_times(self):
        data = empty_db()
        med = add_medication(data, "A", "1 tablet", ["20:00", "08:00", "08:00"], "2026-01-01")
        self.assertEqual(med["times"], ["08:00", "20:00"])
        self.assertIsNone(med["end_date"])
        self.assertEqual(len(data["medications"]), 1)

    def test_add_requires_name_and_dose(self):
        with self.assertRaises(DoseWiseError):
            add_medication(empty_db(), "  ", "1 tablet", ["08:00"], "2026-01-01")
        with self.assertRaises(DoseWiseError):
            add_medication(empty_db(), "A", "", ["08:00"], "2026-01-01")

    def test_add_rejects_control_characters(self):
        with self.assertRaises(DoseWiseError):
            add_medication(empty_db(), "A\x1b[31m", "1 tablet", ["08:00"], "2026-01-01")

    def test_invalid_times_rejected(self):
        for bad in ["24:00", "8:00", "08:60", "morning", ""]:
            with self.subTest(bad=bad), self.assertRaises(DoseWiseError):
                add_medication(empty_db(), "A", "1 tablet", [bad], "2026-01-01")

    def test_invalid_dates_rejected(self):
        for bad in ["2026-13-01", "2026-02-30", "01/01/2026", "2026-1-1"]:
            with self.subTest(bad=bad), self.assertRaises(DoseWiseError):
                add_medication(empty_db(), "A", "1 tablet", ["08:00"], bad)

    def test_end_before_start_rejected(self):
        with self.assertRaises(DoseWiseError):
            add_medication(empty_db(), "A", "1 tablet", ["08:00"],
                           "2026-01-10", "2026-01-01")


class TestSchedule(unittest.TestCase):
    def test_schedule_expands_times(self):
        data, _ = sample_db()
        rows = schedule_for_date(data, date(2026, 1, 5))
        self.assertEqual([r["time"] for r in rows], ["08:00", "20:00"])
        self.assertTrue(all(r["status"] == "unmarked" for r in rows))

    def test_schedule_respects_start_and_end_dates(self):
        data, _ = sample_db()
        self.assertEqual(schedule_for_date(data, date(2025, 12, 31)), [])
        self.assertEqual(len(schedule_for_date(data, date(2026, 1, 10))), 2)  # end inclusive
        self.assertEqual(schedule_for_date(data, date(2026, 1, 11)), [])

    def test_ongoing_medication_has_no_end(self):
        data = empty_db()
        add_medication(data, "A", "1 tablet", ["09:00"], "2026-01-01")
        self.assertEqual(len(schedule_for_date(data, date(2030, 6, 1))), 1)


class TestMark(unittest.TestCase):
    def test_mark_taken_shows_in_schedule(self):
        data, med = sample_db()
        mark_dose(data, med["id"], "2026-01-05", "08:00", "taken")
        rows = schedule_for_date(data, date(2026, 1, 5))
        self.assertEqual(rows[0]["status"], "taken")
        self.assertEqual(rows[1]["status"], "unmarked")

    def test_mark_is_idempotent_and_replaces(self):
        data, med = sample_db()
        mark_dose(data, med["id"], "2026-01-05", "08:00", "taken")
        mark_dose(data, med["id"], "2026-01-05", "08:00", "taken")
        self.assertEqual(len(data["events"]), 1)
        mark_dose(data, med["id"], "2026-01-05", "08:00", "missed")
        self.assertEqual(len(data["events"]), 1)
        self.assertEqual(data["events"][0]["status"], "missed")

    def test_mark_rejects_unscheduled_time_and_date(self):
        data, med = sample_db()
        with self.assertRaises(DoseWiseError):
            mark_dose(data, med["id"], "2026-01-05", "09:00", "taken")
        with self.assertRaises(DoseWiseError):
            mark_dose(data, med["id"], "2026-02-01", "08:00", "taken")
        with self.assertRaises(DoseWiseError):
            mark_dose(data, med["id"], "2026-01-05", "08:00", "maybe")
        with self.assertRaises(DoseWiseError):
            mark_dose(data, "no-such-id", "2026-01-05", "08:00", "taken")


class TestReport(unittest.TestCase):
    def test_adherence_math(self):
        data, med = sample_db()  # 2/day, Jan 1-10
        # Window Jan 1-2 (2 days): 4 scheduled, mark 3 taken, 1 missed.
        for day, t in [("2026-01-01", "08:00"), ("2026-01-01", "20:00"),
                       ("2026-01-02", "08:00")]:
            mark_dose(data, med["id"], day, t, "taken")
        mark_dose(data, med["id"], "2026-01-02", "20:00", "missed")
        rep = adherence_report(data, 2, date(2026, 1, 2))
        self.assertEqual(rep["scheduled"], 4)
        self.assertEqual(rep["taken"], 3)
        self.assertEqual(rep["missed"], 1)
        self.assertAlmostEqual(rep["adherence_percent"], 75.0)
        self.assertEqual(len(rep["missed_list"]), 1)

    def test_unmarked_past_doses_listed_as_missed(self):
        data, med = sample_db()
        mark_dose(data, med["id"], "2026-01-01", "08:00", "taken")
        rep = adherence_report(data, 2, date(2026, 1, 2))
        # Jan 1 20:00 unmarked (past) -> missed list; Jan 2 unmarked -> not yet.
        self.assertEqual(rep["unmarked"], 3)
        self.assertEqual(len(rep["missed_list"]), 1)
        self.assertEqual(rep["missed_list"][0]["status"], "missed (unmarked)")

    def test_report_empty_window(self):
        rep = adherence_report(empty_db(), 7, date(2026, 1, 7))
        self.assertEqual(rep["scheduled"], 0)
        self.assertIsNone(rep["adherence_percent"])

    def test_report_rejects_bad_days(self):
        for bad in [0, -1, 100000]:
            with self.subTest(bad=bad), self.assertRaises(DoseWiseError):
                adherence_report(empty_db(), bad, date(2026, 1, 7))


class TestCsv(unittest.TestCase):
    def test_csv_export_content(self):
        data, med = sample_db()
        mark_dose(data, med["id"], "2026-01-05", "08:00", "taken")
        rows = list(csv.reader(io.StringIO(events_to_csv(data))))
        self.assertEqual(rows[0], ["date", "time", "medication_id", "name", "dose", "status"])
        self.assertEqual(rows[1][0:2], ["2026-01-05", "08:00"])
        self.assertEqual(rows[1][3:], ["ExampleMed", "10 mg", "taken"])

    def test_csv_formula_injection_neutralised(self):
        data = empty_db()
        med = add_medication(data, "=2+2", "1 tablet", ["08:00"], "2026-01-01")
        mark_dose(data, med["id"], "2026-01-01", "08:00", "taken")
        self.assertIn("'=2+2", events_to_csv(data))

    def test_export_writes_file(self):
        data, med = sample_db()
        mark_dose(data, med["id"], "2026-01-05", "08:00", "skipped")
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "events.csv"
            export_csv(data, out)
            self.assertIn("skipped", out.read_text(encoding="utf-8"))


class TestStorage(unittest.TestCase):
    def test_round_trip_and_schema_version(self):
        data, _ = sample_db()
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "dosewise.json"
            save_db(db, data)
            raw = json.loads(db.read_text(encoding="utf-8"))
            self.assertEqual(raw["schema_version"], 1)
            self.assertEqual(load_db(db), data)

    def test_missing_file_is_empty_db(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(load_db(Path(td) / "nope.json"), empty_db())

    def test_corrupt_db_raises_and_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "dosewise.json"
            db.write_text("{not json", encoding="utf-8")
            with self.assertRaises(DoseWiseError):
                load_db(db)
            self.assertEqual(db.read_text(encoding="utf-8"), "{not json")

    def test_wrong_schema_version_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "dosewise.json"
            db.write_text(json.dumps({"schema_version": 99, "medications": [],
                                      "events": []}), encoding="utf-8")
            with self.assertRaises(DoseWiseError):
                load_db(db)

    def test_atomic_write_leaves_no_temp_files(self):
        data, _ = sample_db()
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "sub" / "dosewise.json"
            save_db(db, data)
            save_db(db, data)  # overwrite existing
            leftovers = [p.name for p in db.parent.iterdir() if p.name != "dosewise.json"]
            self.assertEqual(leftovers, [])
            self.assertEqual(load_db(db), data)

    @unittest.skipUnless(os.name == "posix", "POSIX permissions only")
    def test_db_permissions_0600(self):
        data, _ = sample_db()
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "dosewise.json"
            save_db(db, data)
            self.assertEqual(stat.S_IMODE(db.stat().st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
