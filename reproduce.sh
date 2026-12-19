#!/usr/bin/env bash
# This script never writes into the archived results/ directory.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1
cache="${FREEZE_CACHE:-$PWD/cache}"
dest="${FREEZE_OUT:-$PWD/rerun}"
for path in "$cache" "$dest"; do
  case "$(realpath -m "$path")/" in
    "$(realpath results)/"*) echo "Choose a directory outside the archive" >&2; exit 2 ;;
  esac
done
mkdir -p "$cache" "$dest"
sha256sum -c docs/PROTOCOL.sha256 docs/AMENDMENT.sha256 docs/REPLICATION.sha256 docs/DEADLINES.sha256 docs/DIAGNOSTIC.sha256
make -j2 all
make test
python scripts/fetch.py "$cache"
python scripts/prepare.py "$cache" "$dest"
OMP_NUM_THREADS=4 python scripts/forecast.py "$cache" "$dest"
python scripts/train_policy.py "$cache" "$dest"
python scripts/evaluate.py "$cache" "$dest"
python scripts/bench.py "$cache" "$dest"
python scripts/figure.py "$dest"
python scripts/compare.py results "$dest"
if [[ "${RETIME:-1}" == "1" ]]; then
  OMP_NUM_THREADS=4 python scripts/deadlines.py "$cache" "$dest"
else
  # Reuse measured service times explicitly, for a deterministic figure and viewer.
  for table in deadline_daily.csv deadlines.csv service.json service_daily.csv service_blocks.csv; do
    cp "results/$table" "$dest/$table"
  done
fi
OMP_NUM_THREADS=2 python scripts/diagnose.py "$cache" "$dest"
cmp results/stages.csv "$dest/stages.csv"
cmp results/stages.json "$dest/stages.json"
python scripts/clock_figure.py "$dest"
if [[ "${WITH_ETH:-1}" == "1" ]]; then
  OMP_NUM_THREADS=4 python scripts/replicate.py "$cache/eth" "$dest/eth"
  for table in daily.csv cuts_2160.csv cuts_432.csv quality.csv summary.json; do
    cmp "results/eth/$table" "$dest/eth/$table"
  done
  python scripts/build_demo.py "$dest" "$dest/index.html"
  python verify.py "$dest"
  if [[ "${RETIME:-1}" == "0" ]]; then
    cmp index.html "$dest/index.html"
    cmp results/decomposition.csv "$dest/decomposition.csv"
    cmp results/decomposition_daily.csv "$dest/decomposition_daily.csv"
  fi
fi
