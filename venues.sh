#!/usr/bin/env bash
# Default is offline inference from archived daily aggregates and raw arrival clocks.
# Set FULL=1 for the complete rescore from source archives, using saved masks.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=. PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
cache="${FREEZE_CACHE:-$PWD/cache}"
base="${FREEZE_OUT:-$PWD/rerun}"
for path in "$cache" "$base"; do
  case "$(realpath -m "$path")/" in
    "$(realpath results)/"*|"$(realpath .)/") echo "Choose a separate cache and output folder" >&2; exit 2 ;;
  esac
done
out="$base/venues"
r="$base/reserve"
mkdir -p "$out" "$r"
sha256sum -c docs/VENUES.sha256 docs/RESERVE.sha256
make -j2 all
if [[ "${FULL:-0}" == 1 ]]; then
  flags=()
  if [[ "${OFFLINE:-0}" == 1 ]]; then flags=(--offline); fi
  python scripts/venue_fetch.py "$cache" "$out" train fit joint forward pilot reserve "${flags[@]}"
  python scripts/venue_prepare.py "$cache" "$out" train fit joint forward pilot reserve --workers "${WORKERS:-2}"
  python scripts/venue_fit.py "$cache" "$out"
  python scripts/flow_check.py "$cache" "$out"
  # Venue, date, stall count and all three integer objectives must match.
  # The last two columns time the current host and can vary on each run.
  cut -d, -f1-6 results/venues/flow.csv | cmp - <(cut -d, -f1-6 "$out/flow.csv")
  python scripts/venue_score.py "$cache" "$out" --source results/venues
  for panel in pilot reserve; do
    python scripts/reserve_study.py "$cache" "$out" "$r" --split "$panel"
  done
  python scripts/certify_reserve.py "$cache" "$out" "$r"
  cmp results/reserve/verification.csv "$r/verification.csv"
  for file in results/reserve/certificates/*.json.gz; do
    cmp <(gzip -dc "$file") <(gzip -dc "$r/certificates/$(basename "$file")")
  done
  for file in results/venues/{coverage_*,inputs_*,*-fit.json,fresh_*,daily_*}; do
    cmp "$file" "$out/$(basename "$file")"
  done
  for file in results/reserve/{*_days,*_paths}.csv; do
    cmp "$file" "$r/$(basename "$file")"
  done
else
  cp results/venues/{coverage_*,fresh_*,daily_*,*-fit.json} "$out/"
  python scripts/rebuild_reserve.py results/reserve "$r"
  cp results/reserve/{reserve_days.csv,reserve_paths.csv} "$r/"
fi
python -S verify_reserve.py
python scripts/reserve_view.py "$r" "$base/reserve.html"
cmp results/reserve/figure.svg "$r/figure.svg"
cmp reserve.html "$base/reserve.html"
python scripts/channel_trace.py "$cache" "$out" --archive results/venues
python scripts/channel_trace.py "$cache" "$out" --archive results/venues --wall
python scripts/venue_stats.py "$out"
python scripts/venue_view.py "$out" "$base/venues.html"
for file in results/venues/{summary.json,channel.json,channel.csv,wall.json,wall.csv,*_dates.csv,figure.svg}; do
  cmp "$file" "$out/$(basename "$file")"
done
cmp "$base/venues.html" venues.html
cmp "$r/reserve.json" results/reserve/reserve.json
cmp "$r/pilot.json" results/reserve/pilot.json
echo "Reconciled the paired, later and prefix studies."
if [[ "${RETIME:-0}" == 1 ]]; then
  if [[ "${FULL:-0}" != 1 ]]; then echo 'Retiming requires FULL=1' >&2; exit 2; fi
  live="$base/retimed"
  mkdir -p "$live"
  cp "$out"/{coverage_*,*-fit.json} "$live/"
  python scripts/channel_trace.py "$cache" "$live"
  python scripts/channel_trace.py "$cache" "$live" --wall
  python scripts/venue_score.py "$cache" "$live" --source "$live"
  python scripts/venue_stats.py "$live"
  echo "Retimed results are separate in $live"
fi
