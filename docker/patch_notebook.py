#!/usr/bin/env python3
"""Make a headless-runnable copy of pyRFM.ipynb (the upstream file is left untouched).

Patches (each must apply exactly, otherwise we abort):
  1. '%matplotlib widget' -> '%matplotlib inline' (no ipywidgets frontend in nbconvert)
  2. rayfile path taken from $RFM_RAYFILE (upstream hardcodes the private
     /bbb3_glass_eval_111716.rays relative to the cwd)
  3. map size W,H from $RFM_W/$RFM_H (upstream 800x1200x1440 voxels needs ~50 GB RAM;
     defaults keep 800,1200)
  4. 'import sys' added to the export cell (upstream uses sys before importing it,
     it is only imported in the following cell -> NameError on a fresh kernel)
"""
import json
import sys

src, dst = sys.argv[1], sys.argv[2]
nb = json.load(open(src))


def sub(old, new, count_expected=None):
    n = 0
    for c in nb['cells']:
        if c['cell_type'] != 'code':
            continue
        s = ''.join(c['source'])
        if old in s:
            n += s.count(old)
            c['source'] = s.replace(old, new)
    if n == 0 or (count_expected is not None and n != count_expected):
        sys.exit('patch failed: %r found %d times' % (old, n))
    print('[patch] %r x%d' % (old.splitlines()[0][:60], n))


sub('%matplotlib widget', '%matplotlib inline')
sub('rayfile = "/bbb3_glass_eval_111716.rays"',
    'rayfile = "/" + os.environ.get("RFM_RAYFILE", "bbb3_glass_eval_111716.rays")', 1)
sub('W, H = 800,1200', 'W, H = int(os.environ.get("RFM_W", 800)), int(os.environ.get("RFM_H", 1200))', 1)
sub('original_stdout = sys.stdout', 'import sys\noriginal_stdout = sys.stdout', 1)
json.dump(nb, open(dst, 'w'), indent=1)
print('[patch] wrote', dst)
