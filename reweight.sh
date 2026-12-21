#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=. PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
base="${FREEZE_OUT:-$PWD/rerun}"
case "$(realpath -m "$base")/" in
  "$(realpath results)/"*|"$(realpath .)/") echo 'Choose a separate replay directory.' >&2; exit 2 ;;
esac
mkdir -p "$base"
run="$(mktemp -d "$base/reweight-XXXXXXXX")"
echo "Reconstruction in $run"
sha256sum -c docs/REWEIGHT.sha256 docs/FRACTIONAL.sha256
python -B -S verify_breach.py
python -B -S verify_fractional.py
python -B -m scripts.sharp_four results "$run/sharp_four.json.gz"
python -B -S verify_sharp_four.py --packet "$run/sharp_four.json.gz"
cmp <(gzip -dc results/fractional/sharp_four.json.gz) <(gzip -dc "$run/sharp_four.json.gz")
python -B -u -m scripts.reweight_study results "$run/reweighted.json.gz"
python -B -S verify_reweight.py --packet "$run/reweighted.json.gz"
cmp <(gzip -dc results/fractional/reweighted.json.gz) <(gzip -dc "$run/reweighted.json.gz")
echo 'Both the exact October 4 proof and the seven further schedules match.'
