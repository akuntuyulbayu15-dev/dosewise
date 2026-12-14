# Security Policy

## Why this matters here

DoseWise stores medication schedules. That is sensitive health data: it can
reveal conditions, treatment, and daily routines. The project's security
model is therefore simple and strict — **the data never leaves your
machine**.

## Security properties

- **Local-only storage.** One JSON file at a path you choose
  (`~/.dosewise.json` by default). No cloud, accounts, sync, or telemetry.
- **No network code.** The package has no networking imports and makes no
  network requests.
- **No third-party dependencies.** Python >= 3.10 standard library only.
- **Restrictive permissions.** Database and CSV exports are written with
  mode `0600` where the OS supports POSIX permissions.
- **Atomic writes** (temporary file + `os.replace`) so interruptions cannot
  corrupt the database, and **corrupt files are never overwritten** — the
  tool refuses to run and tells you why.
- **Input validation** on names, doses, times, and dates, including length
  and control-character limits; CSV exports neutralise spreadsheet
  formula injection.

## Your responsibilities

- Protect the JSON file like any health record: full-disk encryption, a
  locked screen, and encrypted backups are strongly recommended.
- Anyone with access to your user account (or the file) can read your
  schedule. DoseWise does not encrypt data at rest.
- CSV exports contain the same sensitive data — share them only with people
  you trust (for example, your clinician), through channels you trust.
- Never paste real medication data into GitHub issues or pull requests.

## Supported versions

Only the latest release receives security fixes.

## Reporting a vulnerability

Please report security issues privately, not in a public issue. Use
GitHub's private vulnerability reporting ("Report a vulnerability" under
the repository's Security tab) if available, or contact the maintainer
through their GitHub profile. Include steps to reproduce using fictional
data only. We aim to acknowledge reports within 7 days.
