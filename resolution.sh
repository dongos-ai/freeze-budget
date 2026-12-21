#!/usr/bin/env bash
# All inputs are in the archive. No external numerical library or download.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=. PYTHONHASHSEED=0 CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1
base="${FREEZE_OUT:-$PWD/rerun}"
case "$(realpath -m "$base")/" in
  "$(realpath results)/"*|"$(realpath .)/") echo 'Choose a separate replay directory.' >&2; exit 2 ;;
esac
mkdir -p "$base"
run="$(mktemp -d "$base/resolution-XXXXXXXX")"
echo "Reconstruction in $run"
sha256sum -c docs/RESOLUTION.sha256 docs/FRACTIONAL.sha256
python -B -S -m scripts.resolution_study results "$run/tables.json.gz" --workers "${WORKERS:-1}"
cmp <(gzip -dc results/resolution/tables.json.gz) <(gzip -dc "$run/tables.json.gz")
python -B -S verify_resolution.py --packet "$run/tables.json.gz" --json >"$run/report.json"
cmp results/resolution/report.json "$run/report.json"
python -B -S -m scripts.resolution_view "$run" "$run/resolution.html" "$run/figure.svg"
cmp resolution.html "$run/resolution.html"
cmp results/resolution/figure.svg "$run/figure.svg"
echo 'All 32 widths, schedules, counts, figures and table decompositions match.'
