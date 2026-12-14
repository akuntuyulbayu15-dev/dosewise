import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dosewise.cli import main  # noqa: E402


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class TestCli(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.db = str(Path(self._td.name) / "dosewise.json")

    def tearDown(self):
        self._td.cleanup()

    def add(self):
        code, out, _ = run(["--db", self.db, "add", "--name", "ExampleMed",
                            "--dose", "10 mg", "--time", "08:00", "--time", "20:00",
                            "--start", "2026-01-01", "--end", "2026-01-31"])
        self.assertEqual(code, 0)
        return out

    def test_add_list_today_mark_report_export_flow(self):
        self.add()
        code, out, _ = run(["--db", self.db, "list"])
        self.assertEqual(code, 0)
        self.assertIn("ExampleMed 10 mg", out)
        code, out, _ = run(["--db", self.db, "today", "--date", "2026-01-05"])
        self.assertIn("08:00", out)
        self.assertIn("[unmarked]", out)
        code, out, _ = run(["--db", self.db, "mark", "--name", "ExampleMed",
                            "--date", "2026-01-05", "--time", "08:00",
                            "--status", "taken"])
        self.assertEqual(code, 0)
        code, out, _ = run(["--db", self.db, "report", "--days", "1",
                            "--date", "2026-01-05"])
        self.assertIn("50.0%", out)  # 1 of 2 taken
        csv_path = str(Path(self._td.name) / "events.csv")
        code, out, _ = run(["--db", self.db, "export", "--output", csv_path])
        self.assertEqual(code, 0)
        self.assertIn("taken", Path(csv_path).read_text(encoding="utf-8"))

    def test_invalid_input_exits_nonzero_without_creating_db(self):
        code, _, err = run(["--db", self.db, "add", "--name", "X", "--dose", "1",
                            "--time", "25:00", "--start", "2026-01-01"])
        self.assertEqual(code, 2)
        self.assertIn("HH:MM", err)
        self.assertFalse(Path(self.db).exists())

    def test_corrupt_db_cli_error_and_file_untouched(self):
        Path(self.db).write_text("garbage", encoding="utf-8")
        code, _, err = run(["--db", self.db, "list"])
        self.assertEqual(code, 2)
        self.assertIn("corrupt", err)
        self.assertEqual(Path(self.db).read_text(encoding="utf-8"), "garbage")

    def test_list_empty(self):
        code, out, _ = run(["--db", self.db, "list"])
        self.assertEqual(code, 0)
        self.assertIn("No medications", out)


if __name__ == "__main__":
    unittest.main()
