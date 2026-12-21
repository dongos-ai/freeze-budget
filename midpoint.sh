#!/usr/bin/env bash
# Replay the two price representations separately. No downloads or retiming.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=. PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
cache="${FREEZE_CACHE:-$PWD/cache}"
later="${TILT_CACHE:-$cache}"
base="${FREEZE_OUT:-$PWD/rerun}"
case "$(realpath -m "$base")/" in
  "$(realpath results)/"*|"$(realpath .)/") echo "Choose a separate output directory." >&2; exit 2 ;;
esac
mkdir -p "$base"
run="$(mktemp -d "$base/midpoint-XXXXXXXX")"
echo "Reconstruction in $run"
sha256sum -c docs/VENUES.sha256 docs/RESERVE.sha256 docs/TILT.sha256 docs/MIDPOINT.sha256 docs/COMMON.sha256
make -j2 all
if [[ "${FULL:-0}" == 1 ]]; then
  python scripts/midpoint_audit.py "$cache" --tilt-cache "$later" --daily "$run/daily.csv" --events "$run/events.csv"
  python scripts/cent_prepare.py "$cache" "$later" "$run/input" --workers "${WORKERS:-2}"
  cp "$run/input/grid.csv" "$run/grid.csv"
  python -B -m scripts.feature_delta "$run/input" "$run/feature.csv" --workers "${WORKERS:-2}"
  gzip -dc results/midpoint/feature.csv.gz | cmp - "$run/feature.csv"
  for f in grid daily events; do cmp "results/midpoint/$f.csv" "$run/$f.csv"; done
fi
for method in directions cents; do
  archive="results/midpoint/$method.zip"
  trial="$run/$method"
  venue="$trial/venues"
  reserve="$trial/reserve"
  tilt="$trial/tilt"
  inputs="$run/input/$method"
  if [[ "${FULL:-0}" == 1 ]]; then
    mkdir -p "$venue" "$reserve" "$tilt"
  else
    python -S scripts/cent_archive.py restore "$method" results "$trial" "$archive"
  fi
  cp results/venues/coverage_*.csv "$venue/"
  cp results/tilt/coverage_*.csv "$tilt/"
  if [[ "${FULL:-0}" == 1 ]]; then
    python scripts/venue_fit.py "$inputs" "$venue"
    python scripts/venue_score.py "$inputs" "$venue" --source results/venues
    for split in pilot reserve; do python scripts/reserve_study.py "$inputs" "$venue" "$reserve" --split "$split"; done
    python scripts/tilt_study.py "$inputs" "$venue" "$tilt" --traces "$trial/placement"
  else
    python scripts/rebuild_reserve.py "$reserve" "$reserve"
    python scripts/tilt_study.py "$inputs" "$venue" "$tilt" --daily-only
  fi
  python scripts/venue_stats.py "$venue"
  python -S scripts/cent_archive.py compare "$method" results "$trial" "$archive"
done
if [[ "${FULL:-0}" == 1 ]]; then
  python -B -m scripts.roundoff_trace "$run/input" "$run/roundoff.json.gz"
  cmp <(gzip -dc "$run/roundoff.json.gz") <(gzip -dc results/midpoint/roundoff.json.gz)
fi
python -B -S verify_roundoff.py
python -S verify_midpoint.py
python -S verify_features.py
python -S verify_sensitivity.py
python -S -m scripts.common_lottery "$run/common.json.gz"
cmp <(gzip -dc "$run/common.json.gz") <(gzip -dc results/midpoint/common.json.gz)
python -S verify_common.py
python -B -S scripts/common_view.py results "$run/common.html"
cmp common.html "$run/common.html"
echo 'Both numeric interventions and their decisions match.'
