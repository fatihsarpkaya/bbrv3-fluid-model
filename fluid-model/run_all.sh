#!/usr/bin/env bash
# Run configurations with seeds 1-3: ./run_all.sh [config folders]   (default: every folder in configs/)
# JOBS=<n> runs n at a time; mind the memory per run listed in README.md.
set -euo pipefail
cd "$(dirname "$0")"
JOBS=${JOBS:-1}
PY=${PYTHON:-python3}
dirs=("$@"); [[ ${#dirs[@]} -eq 0 ]] && dirs=(configs/*/)
mkdir -p logs results
for d in "${dirs[@]}"; do
  for c in "${d%/}"/*.yaml; do
    name=$(basename "$c" .yaml)
    for seed in 1 2 3; do
      [[ -f results/${name}_s${seed}.json.gz ]] && continue
      echo "$name seed $seed"
      $PY -u run_model.py -c "$c" --seed "$seed" > "logs/${name}_s${seed}.log" 2>&1 &
      while [[ $(jobs -r | wc -l) -ge $JOBS ]]; do sleep 5; done
    done
  done
done
wait
echo "all runs finished"
