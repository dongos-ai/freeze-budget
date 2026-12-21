#!/usr/bin/env bash
# Re-evaluate deterministic all-schedule choices. No automatic timing replacement.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=. PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
cache="${FREEZE_CACHE:-$PWD/cache}"
late="${TILT_CACHE:-$cache}"
eth="${ETH_CACHE:-$cache}"
base="${FREEZE_OUT:-$PWD/rerun}"
for path in "$cache" "$late" "$eth" "$base"; do
  case "$(realpath -m "$path")/" in
    "$(realpath results)/"*|"$(realpath .)/") echo 'Choose a separate work directory.' >&2; exit 2 ;;
  esac
done
sha256sum -c docs/TICKET.sha256 docs/CEILING.sha256 docs/MIDPOINT.sha256 docs/TILT.sha256 docs/VENUES.sha256
make -j2 all build/test_ticket build/bench_ticket
./build/test_ticket
mkdir -p "$base"
run="$(mktemp -d "$base/ticket-XXXXXXXX")"
echo "Reconstruction in $run"
flags=()
if [[ "${OFFLINE:-0}" == 1 ]]; then flags=(--offline); fi
for asset in BTCUSDT ETHUSDT; do
  out="$run/ticket/$asset"
  inputs="$run/input/$asset"
  original="results/ticket/$asset"
  if [[ "${FULL:-0}" == 1 ]]; then
    early="$cache"
    final="$late"
    if [[ "$asset" == ETHUSDT ]]; then early="$eth"; final="$eth"; fi
    python -u -m scripts.ticket_inputs "$asset" "$early" "$inputs" "$out" --late "$final" --workers "${WORKERS:-2}" "${flags[@]}"
    python -u -m scripts.ticket_study "$asset" "$inputs" "$out"
  else
    mkdir -p "$out"
    cp "$original/"*.csv "$original/bybit-fit.json" "$out/"
    cp -r "$original/tapes" "$out/"
    python -m scripts.ticket_study "$asset" "$inputs" "$out" --summary-only
  fi
  for f in "$original/"*.csv "$original/"*.json; do cmp "$f" "$out/$(basename "$f")"; done
  python -m scripts.ticket_native "$original" "$out"
done
cp results/ticket/stream.json "$run/ticket/"
python -B -S -m scripts.export_ticket "$run/fixture.txt" --root "$run/ticket"
./build/bench_ticket "$run/fixture.txt" --check
python -B -S verify_ticket.py "$run/ticket" --exact
python -B -m scripts.ceiling_study "$run/ticket" "$run/ceiling"
for asset in BTCUSDT ETHUSDT; do
  cmp "$run/ceiling/$asset/daily.csv" "results/ceiling/$asset/daily.csv"
  cmp <(gzip -dc "$run/ceiling/$asset/levels.u16.gz") <(gzip -dc "results/ceiling/$asset/levels.u16.gz")
done
python -B -S verify_ceiling.py "$run" --exact
python -B -S scripts/ticket_view.py "$run" "$run/ticket.html"
cmp ticket.html "$run/ticket.html"
echo "Both instrument replays agree. Run make bench-ticket for a new timing measurement."
