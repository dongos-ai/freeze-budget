#!/usr/bin/env bash
# Isolate settlement timing. Rebuild ticket inputs with ticket.sh first if desired.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=. PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
base="${FREEZE_OUT:-$PWD/rerun}"
case "$(realpath -m "$base")/" in
  "$(realpath results)/"*|"$(realpath .)/") echo 'Select a separate directory.' >&2; exit 2 ;;
esac
sha256sum -c docs/LATE.sha256 docs/TICKET.sha256
make -j2 test-late
mkdir -p "$base"
out="$(mktemp -d "$base/late-XXXXXXXX")"
echo "Issuing with delayed settlement in $out"
python -B -m scripts.late_study results/ticket "$out"
for symbol in BTCUSDT ETHUSDT; do
  cmp "results/late/$symbol/daily.csv" "$out/$symbol/daily.csv"
  cmp <(gzip -dc "results/late/$symbol/levels.u16.gz") <(gzip -dc "$out/$symbol/levels.u16.gz")
done
python -B -S verify_late.py --late "$out" --exact
echo "All four settlement rules reproduced."
