# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-14

### Added
- Initial release: offline medication schedule and adherence tracker.
- `add`, `list`, `today`, `mark`, `report`, and `export` CLI commands.
- Local JSON storage with schema versioning, atomic writes, `0600` file
  permissions, and corrupt-file protection.
- CSV export of recorded dose events with formula-injection neutralisation.
