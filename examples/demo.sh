#!/usr/bin/env bash
# DoseWise demo with fictional data. Writes only inside a temp directory.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=src
DB="$(mktemp -d)/dosewise.json"

python3 -m dosewise --db "$DB" add --name ExampleMed --dose "10 mg" \
  --time 08:00 --time 20:00 --start 2026-01-01 --end 2026-01-31 \
  --notes "with food"
python3 -m dosewise --db "$DB" list
python3 -m dosewise --db "$DB" today --date 2026-01-05
python3 -m dosewise --db "$DB" mark --name ExampleMed \
  --date 2026-01-05 --time 08:00 --status taken
python3 -m dosewise --db "$DB" report --days 7 --date 2026-01-05
python3 -m dosewise --db "$DB" export --output "$(dirname "$DB")/events.csv"
cat "$(dirname "$DB")/events.csv"
echo "Demo database was: $DB (delete it when done)"
