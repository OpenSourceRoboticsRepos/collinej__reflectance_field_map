#!/usr/bin/env bash
# Headless pyRFM demo: simulate rays -> patch notebook copy -> nbconvert --execute -> evaluate.
set -euo pipefail
OUT=${OUT:-/out}
LOOPS=${LOOPS:-2}
export RFM_W=${RFM_W:-260} RFM_H=${RFM_H:-340}   # map extent in 5 cm cells (12x8 m room + mirror ghosts up to y=16 m)
mkdir -p "$OUT"; cd "$OUT"
RAYFILE=${RAYFILE:-}
if [ -z "$RAYFILE" ]; then
  python3 /rfm/docker/simulate_rays.py "$OUT/synthetic_glass_mirror.rays" --loops "$LOOPS"
  export RFM_RAYFILE=synthetic_glass_mirror.rays
else
  # user-supplied rays file (must be in $OUT, paper format); no ground truth -> no scoring
  export RFM_RAYFILE=$(basename "$RAYFILE")
fi
python3 /rfm/docker/patch_notebook.py /rfm/pyRFM.ipynb "$OUT/pyRFM_headless.ipynb"
echo "[demo] executing notebook (W=$RFM_W H=$RFM_H th_bins=1440)"
start=$(date +%s)
jupyter nbconvert --to notebook --execute --ExecutePreprocessor.timeout=-1 \
    --output pyRFM_executed.ipynb "$OUT/pyRFM_headless.ipynb" 2>&1 | grep -v '^\s*$' | tail -n 5
echo "[demo] notebook executed in $(( $(date +%s) - start )) s"
python3 - <<'PY'
import json
nb = json.load(open('pyRFM_executed.ipynb'))
for i, c in enumerate(nb['cells']):
    for o in c.get('outputs', []):
        if o.get('output_type') == 'stream' and o.get('name') == 'stdout':
            txt = ''.join(o['text']).strip()
            if txt: print('[nb cell %d] %s' % (i, txt.replace('\n', '\n[nb cell %d] ' % i)))
        if o.get('output_type') == 'error':
            print('[nb cell %d] ERROR %s: %s' % (i, o['ename'], o['evalue']))
PY
ls -la "$OUT"/*.png "$OUT"/*.info
if [ -z "$RAYFILE" ]; then
  python3 /rfm/docker/evaluate.py "$OUT" "$OUT/synthetic_glass_mirror.rays"
fi
