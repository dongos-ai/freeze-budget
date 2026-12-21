#!/usr/bin/env bash
# Recompute placement sensitivity and exact certificates. FULL=1 reconstructs the quotes.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=. PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
cache="${FREEZE_CACHE:-$PWD/cache}"
base="${FREEZE_OUT:-$PWD/rerun}"
for path in "$cache" "$base"; do
  case "$(realpath -m "$path")/" in
    "$(realpath results)/"*|"$(realpath .)/") echo "Select a separate destination." >&2; exit 2 ;;
  esac
done
out="$base/tilt"
v="$base/tilt-training"
analysis="$base/placement"
mkdir -p "$out" "$v" "$analysis"
sha256sum -c docs/VENUES.sha256 docs/RESERVE.sha256 docs/TILT.sha256 docs/DEPENDENCE.sha256 docs/LOWER.sha256 docs/BREACH.sha256 docs/FRACTIONAL.sha256 docs/FRONTIER.sha256
python -S verify_tilt.py
python -S verify_placement.py
python -S verify_opening.py
python -S verify_dependence.py
if [[ "${FULL:-0}" == 1 ]]; then
  make -j2 all
  flags=()
  if [[ "${OFFLINE:-0}" == 1 ]]; then flags=(--offline); fi
  python scripts/venue_fetch.py "$cache" "$v" train fit "${flags[@]}"
  python scripts/venue_prepare.py "$cache" "$v" train fit --workers "${WORKERS:-2}"
  python scripts/venue_fit.py "$cache" "$v" --venue bybit
  cmp results/venues/bybit-fit.json "$v/bybit-fit.json"
  python scripts/venue_fetch.py "$cache" "$out" tilt bridge "${flags[@]}"
  python scripts/venue_prepare.py "$cache" "$out" tilt bridge --workers "${WORKERS:-2}"
  python scripts/tilt_exclusions.py "$cache" "$out"
  python scripts/tilt_study.py "$cache" "$v" "$out" --traces "$analysis"
  python scripts/placement_study.py "$out" "$analysis" "$analysis" --against results/placement
  opening="$(mktemp -d "$base/opening-XXXXXXXX")"
  python scripts/opening_sensitivity.py "$cache" "$v" "$out" "$opening"
  for f in results/opening/*.{csv,json}; do cmp "$f" "$opening/$(basename "$f")"; done
  for f in results/tilt/*.csv; do cmp "$f" "$out/$(basename "$f")"; done
  for f in results/tilt/certificates/*.json.gz; do
    cmp <(gzip -dc "$f") <(gzip -dc "$out/certificates/$(basename "$f")")
  done
else
  cp results/tilt/{coverage_*,*_days,*_paths}.csv "$out/"
  cp results/placement/{tilt,bridge}.npz "$analysis/"
  python scripts/tilt_study.py "$cache" "$v" "$out" --daily-only
  python scripts/placement_study.py "$out" results/placement "$analysis"
fi
for f in results/placement/*.{csv,json}; do cmp "$f" "$analysis/$(basename "$f")"; done
python -S scripts/placement_figure.py "$analysis"
cmp results/placement/figure.svg "$analysis/figure.svg"
python -S scripts/joint_certificate.py "$out"
python scripts/dependence_study.py "$out" "$analysis" "$base/dependence"
cmp results/dependence/daily.csv "$base/dependence/daily.csv"
python scripts/lower_study.py "$analysis/tilt.npz" "$base/lower"
cmp results/lower/daily.csv "$base/lower/daily.csv"
cmp results/lower/duals.json "$base/lower/duals.json"
cmp <(gzip -dc results/lower/tickets.csv.gz) <(gzip -dc "$base/lower/tickets.csv.gz")
python scripts/breach_study.py "$analysis/tilt.npz" "$base/lower" "$base/breach"
cmp results/breach/daily.csv "$base/breach/daily.csv"
cmp <(gzip -dc results/breach/tickets.csv.gz) <(gzip -dc "$base/breach/tickets.csv.gz")
python -S verify_breach.py
python scripts/fractional_study.py "$base" "$base/fractional"
cmp results/fractional/daily.csv "$base/fractional/daily.csv"
cmp <(gzip -dc results/fractional/tickets.csv.gz) <(gzip -dc "$base/fractional/tickets.csv.gz")
python -S verify_fractional.py "$base"
python -S scripts/permutation_gap.py "$base"
python scripts/frontier_study.py "$base" "$base/frontier"
cmp <(gzip -dc results/frontier/certificates.json.gz) <(gzip -dc "$base/frontier/certificates.json.gz")
python -S verify_frontier.py "$base"
python -S scripts/frontier_ticket.py "$base"
# The two later certificates are regenerated separately by reweight.sh.
cp results/fractional/{sharp_four.json.gz,reweighted.json.gz} "$base/fractional/"
python -S scripts/frequency.py "$base" "$base/frequency.html"
cmp results/breach/figure.svg "$base/breach/figure.svg"
cmp results/fractional/figure.svg "$base/fractional/figure.svg"
cmp results/frontier/figure.svg "$base/frontier/figure.svg"
cmp frequency.html "$base/frequency.html"
python -S scripts/lower_figure.py "$base/lower"
cmp results/lower/figure.svg "$base/lower/figure.svg"
python -S scripts/dependence_figure.py "$base/dependence"
cmp results/dependence/figure.svg "$base/dependence/figure.svg"
python -S scripts/dependence_view.py "$out" "$base/dependence.html"
cmp dependence.html "$base/dependence.html"
for f in results/tilt/*.json; do cmp "$f" "$out/$(basename "$f")"; done
python -S scripts/check_one_percent.py --root "$out"
python scripts/tilt_view.py "$out" "$base/tilt.html"
cmp results/tilt/figure.svg "$out/figure.svg"
cmp tilt.html "$base/tilt.html"
echo 'Both calendar panels match.'
