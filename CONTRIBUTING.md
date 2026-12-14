# Contributing to DoseWise

Thanks for your interest! DoseWise is intentionally small, offline, and
dependency-free. Contributions that keep it that way are very welcome.

## Ground rules

- **Privacy first.** No network access, telemetry, accounts, or analytics —
  ever. A pull request that phones home will not be merged.
- **Standard library only.** Runtime dependencies are not accepted.
  Python >= 3.10.
- **Never use real medication data** in issues, tests, examples, or
  screenshots. Use fictional names such as `ExampleMed`.
- **Not medical advice.** Features must not recommend doses, diagnose, or
  check interactions. DoseWise records schedules; clinicians decide them.

## Development setup

```bash
git clone https://github.com/akuntuyulbayu15-dev/dosewise.git
cd dosewise
PYTHONPATH=src python3 -m dosewise --help
```

## Running tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m compileall -q src tests
```

All tests must pass, and new behaviour needs new tests. Tests must use
temporary directories and fictional data only.

## Pull requests

1. Fork the repo and create a feature branch.
2. Keep changes focused; update `README.md` and `CHANGELOG.md` when
   behaviour changes.
3. Describe what changed and how you tested it, using the PR template.
4. Be kind — see the [Code of Conduct](CODE_OF_CONDUCT.md).
