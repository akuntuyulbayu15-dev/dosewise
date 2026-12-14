# DoseWise

[![CI](https://github.com/akuntuyulbayu15-dev/dosewise/actions/workflows/ci.yml/badge.svg)](https://github.com/akuntuyulbayu15-dev/dosewise/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.10-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen.svg)](#privacy-first-design)

> **Reminder aid only — not medical advice.** DoseWise helps you record a
> schedule you already have. Always follow your prescription and your
> clinician's or pharmacist's guidance. If you are unsure whether to take a
> dose, ask a healthcare professional, not this tool.

A privacy-first, **offline** medication schedule and adherence tracker for
the command line. Your data lives in **one local JSON file** — no cloud, no
accounts, no sync, no telemetry, no network access at all.

## The problem

Forgetting doses is one of the most common reasons long-term treatment
fails: multi-dose schedules, short courses with end dates, and "did I
already take it?" moments are easy to lose track of, especially for people
managing several medications or caring for a family member. Most reminder
apps solve this by asking for an account and uploading some of the most
sensitive data there is — what medicine you take, and when — to someone
else's server.

DoseWise takes the opposite approach: a small, auditable, standard-library
-only Python CLI that keeps everything on your own machine, in a file you
can read, back up, encrypt, or delete yourself.

## Privacy-first design

- **Local only.** All data is stored in a single JSON file
  (`~/.dosewise.json` by default, or any path via `--db`). There is no
  server, account, or cloud sync.
- **No network code.** The package contains no networking imports at all —
  verify it yourself: the whole codebase is a few hundred lines.
- **No telemetry, no logging.** Medication data is only ever written to the
  database path or CSV export path *you* choose, and printed to your own
  terminal.
- **Restrictive file permissions.** The database and exports are written
  with mode `0600` (owner read/write only) where the OS supports it.
- **Atomic writes.** Updates go to a temporary file in the same directory
  and are swapped in with `os.replace`, so a crash mid-write cannot leave a
  half-written database.
- **Corrupt-file safety.** If the JSON file is damaged or has an unsupported
  schema version, DoseWise refuses to run and leaves the file untouched —
  it never silently overwrites your data.
- **Zero dependencies.** Python ≥ 3.10 standard library only, so there is
  no supply chain to audit beyond Python itself.

## Features

- Add medications: name, dose text (e.g. `10 mg`, `1 tablet`), one or more
  daily times (`HH:MM`), start date, optional end date, optional notes.
- `list` all medications with their schedules and ids.
- `today` (or any `--date`) expands the schedule into concrete dose
  instances with their recorded status.
- `mark` a dose instance as `taken`, `missed`, or `skipped`. Marking the
  same instance again replaces the status, so repeats are idempotent.
- `report --days N` computes adherence (taken ÷ scheduled) over the last
  N days, with counts and a list of missed doses — including past doses
  that were never marked, surfaced as `missed (unmarked)`.
- `export` recorded dose events to CSV (with spreadsheet
  formula-injection neutralisation) to share with a clinician or analyse
  yourself.
- Strict input validation: real calendar dates, `HH:MM` times, length and
  control-character limits on text fields.

## Quickstart

Requires Python 3.10 or newer. No third-party packages.

```bash
git clone https://github.com/akuntuyulbayu15-dev/dosewise.git
cd dosewise
pip install .          # installs the `dosewise` command
# …or run without installing:
PYTHONPATH=src python3 -m dosewise --help
```


## Usage

All examples use a throwaway database file. Drop `--db` to use the default
`~/.dosewise.json`. Medication ids are generated per database, so yours
will differ from the ones shown.

```bash
# Add a medication taken twice a day for January
$ dosewise --db /tmp/dosewise.json add --name ExampleMed --dose "10 mg" \
    --time 08:00 --time 20:00 --start 2026-01-01 --end 2026-01-31 \
    --notes "with food"
Added ExampleMed 10 mg at 08:00, 20:00 from 2026-01-01 to 2026-01-31  [id: 6d39509c7c05]

$ dosewise --db /tmp/dosewise.json list
6d39509c7c05  ExampleMed 10 mg  08:00, 20:00  2026-01-01..2026-01-31  (with food)

# What is scheduled on a given day?
$ dosewise --db /tmp/dosewise.json today --date 2026-01-05
Schedule for 2026-01-05:
  08:00  ExampleMed 10 mg  [unmarked]  (id: 6d39509c7c05)
  20:00  ExampleMed 10 mg  [unmarked]  (id: 6d39509c7c05)

# Record a dose (by unambiguous name, or --id)
$ dosewise --db /tmp/dosewise.json mark --name ExampleMed \
    --date 2026-01-05 --time 08:00 --status taken
Marked ExampleMed 2026-01-05 08:00 as taken.

# Adherence over the last 7 days ending 2026-01-05
$ dosewise --db /tmp/dosewise.json report --days 7 --date 2026-01-05
Adherence 2025-12-30..2026-01-05 (7 days): 10.0%
  scheduled: 10  taken: 1  missed: 0  skipped: 0  unmarked: 9
  missed doses:
    2026-01-01 08:00  ExampleMed 10 mg  [missed (unmarked)]
    ...

# Export recorded events as CSV
$ dosewise --db /tmp/dosewise.json export --output /tmp/events.csv
Wrote 1 recorded event(s) to /tmp/events.csv
$ cat /tmp/events.csv
date,time,medication_id,name,dose,status
2026-01-05,08:00,6d39509c7c05,ExampleMed,10 mg,taken
```

Run `dosewise --help` or `dosewise <command> --help` for all options.

### Notes on the report

- The window is the `--days` days ending on `--date` (default: today),
  inclusive.
- Adherence = taken ÷ scheduled. `skipped` doses count as scheduled but
  not taken, so discuss intentional skips with your clinician rather than
  gaming the number.
- Past doses with no mark are listed as `missed (unmarked)`; today's
  unmarked doses are not, since they may still be due.

## Data format

One JSON object, human-readable and easy to back up:

```json
{
  "schema_version": 1,
  "medications": [
    {
      "id": "6d39509c7c05",
      "name": "ExampleMed",
      "dose": "10 mg",
      "times": ["08:00", "20:00"],
      "start_date": "2026-01-01",
      "end_date": "2026-01-31",
      "notes": "with food"
    }
  ],
  "events": [
    {"medication_id": "6d39509c7c05", "date": "2026-01-05",
     "time": "08:00", "status": "taken"}
  ]
}
```

`end_date` is `null` for ongoing medication. Dates are local calendar
dates; times are local `HH:MM`. DoseWise does not interpret time zones —
it records the wall-clock schedule you entered.

**Backups are your responsibility.** Copy the JSON file somewhere safe
(ideally encrypted). Anyone who can read the file can see your medication
schedule — see [SECURITY.md](SECURITY.md).

## Disclaimer

DoseWise is a record-keeping and reminder aid only. It is **not** a
medical device and does not provide medical advice, diagnosis, dosage
recommendations, or interaction checking. Always follow your prescription
and the guidance of your clinician or pharmacist. Never change, skip, or
double a dose based on this tool. In an emergency, contact local emergency
services.

## Roadmap

- [ ] `remove` / `edit` commands for medications
- [ ] Optional desktop notifications via the OS (still fully offline)
- [ ] Import from CSV
- [ ] Per-medication adherence breakdown in `report`
- [ ] Shell completions

Ideas and pull requests welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

## Contributing

Bug reports, feature ideas, and pull requests are welcome. Please read
[CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md) first. Never include real medication
data in issues, tests, or examples — use fictional names like `ExampleMed`.

## License

[MIT](LICENSE) © 2026 Bayu Fathan Ilmi
