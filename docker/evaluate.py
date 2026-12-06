#!/usr/bin/env python3
"""Score the pyRFM output (allkept.png) against the synthetic ground truth.

Compares the final RFM map with a naive 2D occupancy-grid baseline built from the
same rays (cell occupied if hits > misses, rays rendered up to their endpoint).
Prints per-class metrics and a final '[demo] RESULT: PASS|FAIL' line.
"""
import ast
import glob
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simulate_rays import RAYS_DTYPE  # noqa: E402

outdir, rayfile = sys.argv[1], sys.argv[2]
gt = json.load(open(rayfile + '.gt.json'))
info = open(glob.glob(os.path.join(outdir, '*.info'))[0]).read()
T = np.array(ast.literal_eval(info.split('T_px_f=')[1].splitlines()[0].strip()))
allkept = cv2.imread(os.path.join(outdir, 'allkept.png'), cv2.IMREAD_UNCHANGED) > 0
W, H = allkept.shape
CPM = T[0, 0]


def to_px(x, y):
    return (np.floor(CPM * np.asarray(x) + T[0, 2]).astype(int),
            np.floor(-CPM * np.asarray(y) + T[1, 2]).astype(int))


def seg_cells(seg, n=2000):
    (ax, ay), (bx, by) = seg
    f = np.linspace(0, 1, n)
    ix, iy = to_px(ax + f * (bx - ax), ay + f * (by - ay))
    ok = (ix >= 0) & (ix < W) & (iy >= 0) & (iy < H)
    return set(zip(ix[ok], iy[ok]))


def dilate(m, k=1):
    return cv2.dilate(m.astype(np.uint8), np.ones((2 * k + 1, 2 * k + 1), np.uint8)) > 0

# ---- ground-truth cell sets -------------------------------------------------
x0, y0, x1, y1 = gt['room']
walls = set()
for s in [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x0, y1), (x1, y1)), ((x0, y0), (x0, y1))]:
    walls |= seg_cells(s)
glass = seg_cells(gt['glass'])
post_cells = set()
for (a, b) in gt['posts']:
    post_cells |= seg_cells((a, b)) | seg_cells(((a[0], b[1]), (b[0], a[1])))
glass_inner = set(c for c in glass if all((c[0] + i, c[1] + j) not in post_cells
                                          for i in range(-2, 3) for j in range(-2, 3)))
mirror = seg_cells(gt['mirror'])
gx = np.arange(W)[:, None]
gy = np.arange(H)[None, :]
wx = (gx - T[0, 2]) / CPM
wy = (gy - T[1, 2]) / -CPM
ghost_region = (wy > y1 + 0.15) | (wy < y0 - 0.15) | (wx < x0 - 0.15) | (wx > x1 + 0.15)
p = gt['person']
person_region = (np.abs(wx - p['x']) < p['r'] + 0.1) & (wy > p['y0'] - p['r'] - 0.1) & (wy < p['y1'] + p['r'] + 0.1)

# ---- naive occupancy-grid baseline -----------------------------------------
rays = np.fromfile(rayfile, RAYS_DTYPE)
rays = rays[(rays['r'] > 0) & (rays['r'] < 10)]
hits = np.zeros((W, H), np.int32)
miss = np.zeros((W, H), np.int32)
ex, ey = to_px(rays['ex'], rays['ey'])
ok = (ex >= 0) & (ex < W) & (ey >= 0) & (ey < H)
np.add.at(hits, (ex[ok], ey[ok]), 1)
CH = 50000
for s in range(0, len(rays), CH):
    r = rays[s:s + CH]
    L = r['r'] * CPM
    dx = (r['ex'] - r['sx']) / np.maximum(r['r'], 1e-6)
    dy = (r['ey'] - r['sy']) / np.maximum(r['r'], 1e-6)
    keys = []
    for k in range(0, int(np.ceil(L.max())) * 2):
        t = k * 0.5
        live = np.nonzero(t < L - 1.0)[0]
        if len(live) == 0:
            break
        d = t / CPM
        ix, iy = to_px(r['sx'][live] + d * dx[live], r['sy'][live] + d * dy[live])
        m = (ix >= 0) & (ix < W) & (iy >= 0) & (iy < H)
        keys.append(live[m].astype(np.int64) * (W * H) + ix[m] * H + iy[m])
    lin = np.unique(np.concatenate(keys)) % (W * H)  # each ray counts a cell once
    miss += np.bincount(lin, minlength=W * H).reshape(W, H).astype(np.int32)
baseline = (hits > 0) & (hits >= miss)
observed_any = (hits > 0) | (miss > 0)


def recall(mask, cells):
    md = dilate(mask, 1)
    return np.mean([md[c] for c in cells]) if cells else float('nan')


struct = np.zeros((W, H), bool)
for c in walls | glass | post_cells | mirror:
    struct[c] = True
near_struct = dilate(struct, 2)

res = {}
for name, m in [('rfm', allkept), ('occgrid', baseline)]:
    res[name] = dict(
        walls=recall(m, walls), posts=recall(m, post_cells), glass=recall(m, glass_inner),
        mirror=recall(m, mirror),
        ghost_cells=int(np.sum(m & ghost_region)),
        person_cells=int(np.sum(m & person_region)),
        spurious=int(np.sum(m & ~near_struct)),
        total_cells=int(np.sum(m)))
ghost_hit_cells = int(np.sum((hits > 0) & ghost_region))
person_hit_cells = int(np.sum((hits > 0) & person_region))

print('[eval] grid %dx%d cells @ %.3f m; observed cells=%d' % (W, H, 1 / CPM, int(observed_any.sum())))
print('[eval] cells with any lidar HIT: ghost region=%d, person corridor=%d' % (ghost_hit_cells, person_hit_cells))
print('[eval] %-8s %7s %7s %7s %7s %8s %8s %8s %7s' % ('map', 'walls', 'posts', 'glass', 'mirror', 'ghosts', 'person', 'spurious', 'total'))
for name, r in res.items():
    print('[eval] %-8s %7.3f %7.3f %7.3f %7.3f %8d %8d %8d %7d' % (
        name, r['walls'], r['posts'], r['glass'], r['mirror'], r['ghost_cells'], r['person_cells'], r['spurious'],
        r['total_cells']))
json.dump(res, open(os.path.join(outdir, 'metrics.json'), 'w'), indent=1)

R, B = res['rfm'], res['occgrid']
checks = [
    ('RFM keeps glass pane (recall >= 0.8)', R['glass'] >= 0.8),
    ('RFM glass recall beats occupancy grid by >= 0.3', R['glass'] >= B['glass'] + 0.3),
    ('RFM keeps walls (recall >= 0.9)', R['walls'] >= 0.9),
    ('RFM keeps mirror panel (recall >= 0.8)', R['mirror'] >= 0.8),
    ('RFM ghost (mirror-reflection) cells <= 25% of occupancy grid', R['ghost_cells'] <= 0.25 * max(B['ghost_cells'], 1)),
    ('RFM moving-person cells <= occupancy grid', R['person_cells'] <= B['person_cells']),
    ('RFM cells > 2 cells from any true structure <= 5% of map', R['spurious'] <= 0.05 * R['total_cells']),
]
for c, ok in checks:
    print('[eval] %-62s %s' % (c, 'ok' if ok else 'FAIL'))
print('[demo] RESULT: %s' % ('PASS' if all(ok for _, ok in checks) else 'FAIL'))
