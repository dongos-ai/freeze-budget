#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=. PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
base="${FREEZE_OUT:-$PWD/rerun}"
case "$(realpath -m "$base")/" in
  "$(realpath results)/"*|"$(realpath .)/") echo 'Choose a separate replay directory.' >&2; exit 2 ;;
esac
mkdir -p "$base"
run="$(mktemp -d "$base/lead-XXXXXXXX")"
echo "Reconstruction in $run"
sha256sum -c docs/LEAD.sha256 docs/TICKET.sha256 docs/LATE.sha256
cache="${FREEZE_CACHE:-$PWD/cache}"
late="${TILT_CACHE:-$cache}"
eth="${ETH_CACHE:-$cache}"
for path in "$cache" "$late" "$eth"; do
  case "$(realpath -m "$path")/" in
    "$(realpath results)/"*|"$(realpath .)/") echo 'Choose a separate work directory.' >&2; exit 2 ;;
  esac
done
make -j2 all
flags=()
if [[ "${OFFLINE:-0}" == 1 ]]; then flags=(--offline); fi
mkdir -p "$run/lead"
for asset in BTCUSDT ETHUSDT; do
  if [[ "${FULL:-0}" == 1 ]]; then
    early="$cache"
    final="$late"
    if [[ "$asset" == ETHUSDT ]]; then early="$eth"; final="$eth"; fi
    inputs="$run/input/$asset"
    python -B -u -m scripts.ticket_inputs "$asset" "$early" "$inputs" "$run/metadata/$asset" --late "$final" --workers "${WORKERS:-2}" "${flags[@]}"
    for f in "$run/metadata/$asset/"*.csv; do cmp "$f" "results/ticket/$asset/$(basename "$f")"; done
    python -B -u -m scripts.lead_study "$asset" "$inputs" results "$run/lead"
    python -B -u -m scripts.lead_warmup "$asset" "$inputs" results "$run/lead/warmup"
    for f in "results/lead/warmup/$asset/"*.csv "results/lead/warmup/$asset/fit.json"; do
      cmp "$f" "$run/lead/warmup/$asset/$(basename "$f")"
    done
    cmp <(gzip -dc "results/lead/warmup/$asset/charges.bin.gz") <(gzip -dc "$run/lead/warmup/$asset/charges.bin.gz")
    for f in "results/lead/$asset/"*.csv "results/lead/$asset/fit.json"; do cmp "$f" "$run/lead/$asset/$(basename "$f")"; done
  else
    cp -r "results/lead/$asset" "$run/lead/"
    mkdir -p "$run/lead/warmup"
    cp -r "results/lead/warmup/$asset" "$run/lead/warmup/"
  fi
done
# The verifier compares digests of all decompressed tensors, including the
# integer differences used to store the second probability in each pair.
python -B -S verify_lead.py --folder "$run/lead" --exact
python -B -m scripts.lead_witness results "$run/lead/schedules.json.gz" --folder "$run/lead"
cmp <(gzip -dc results/lead/schedules.json.gz) <(gzip -dc "$run/lead/schedules.json.gz")
python -B -S scripts/lead_bridge.py results --folder "$run/lead"
python -B -S -m scripts.lead_figure results "$run/benchmark.svg" --folder "$run/lead"
cmp results/lead/benchmark.svg "$run/benchmark.svg"
python -B -S verify_warmup.py --folder "$run/lead/warmup"
python -B -S -m scripts.lead_view results "$run/lead.html" --folder "$run/lead"
cmp lead.html "$run/lead.html"
echo 'Both clocks, all paired prices, schedules and displays match.'
