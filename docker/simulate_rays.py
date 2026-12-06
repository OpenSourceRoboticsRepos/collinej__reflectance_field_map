#!/usr/bin/env python3
"""Synthetic 2D-lidar data generator for pyRFM (replication helper, not upstream).

The ICRA'23 dataset (bbb3_glass_eval_111716.rays) is not public, so this script
simulates a Hokuyo-like scanner (1081 rays, 270 deg FOV, 0.25 deg spacing) driving
loops in a 12 x 8 m room that contains:

  * opaque walls,
  * a free-standing 2 m GLASS pane (x=6, y=3..5) held by two opaque posts:
      the glass only returns when the beam is within GLASS_HALF_DEG of its normal,
      otherwise the beam passes through (classic "invisible glass"),
  * a 2 m MIRROR / specular panel on the top wall (x=3..5, y=8):
      it returns within MIRROR_HALF_DEG of normal, otherwise the beam is
      reflected and the lidar reports a GHOST point behind the wall (y > 8),
  * a PERSON (0.4 m disc) walking back and forth along x=8.5, y=2.5..5.5.

Rays are written in the exact binary layout the notebook reads
(sx,sy,ex,ey,r,th float32; i,idx int32; ts float64; little endian), with all
coordinates already in the map frame. No-return beams get r = -1.

A ground-truth JSON is written next to the .rays file for evaluate.py.
"""
import argparse
import json
import numpy as np

RAYS_DTYPE = np.dtype([('sx', '<f4'), ('sy', '<f4'), ('ex', '<f4'), ('ey', '<f4'),
                       ('r', '<f4'), ('th', '<f4'), ('i', '<i4'), ('idx', '<i4'),
                       ('ts', '<f8')])

ROOM = (0.0, 0.0, 12.0, 8.0)
GLASS = ((6.0, 3.0), (6.0, 5.0))
POSTS = [((5.95, 2.85), (6.05, 3.0)), ((5.95, 5.0), (6.05, 5.15))]  # boxes
MIRROR = ((3.0, 7.98), (5.0, 7.98))
PERSON_X, PERSON_Y0, PERSON_Y1, PERSON_R, PERSON_V = 8.5, 2.5, 5.5, 0.2, 0.6
GLASS_HALF_DEG = 8.0
MIRROR_HALF_DEG = 5.0
MAX_RANGE = 30.0
N_RAYS, FOV = 1081, np.deg2rad(270.0)


def box_segments(p0, p1):
    (x0, y0), (x1, y1) = p0, p1
    return [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]


def seg_intersect(ox, oy, dx, dy, seg):
    """Distance along rays (ox,oy)+t(dx,dy) to segment, inf if none."""
    (ax, ay), (bx, by) = seg
    ex, ey = bx - ax, by - ay
    den = dx * ey - dy * ex
    with np.errstate(divide='ignore', invalid='ignore'):
        t = ((ax - ox) * ey - (ay - oy) * ex) / den
        u = ((ax - ox) * dy - (ay - oy) * dx) / den
    ok = (np.abs(den) > 1e-12) & (t > 1e-6) & (u >= 0) & (u <= 1)
    return np.where(ok, t, np.inf)


def circle_intersect(ox, oy, dx, dy, cx, cy, r):
    fx, fy = ox - cx, oy - cy
    b = fx * dx + fy * dy
    c = fx * fx + fy * fy - r * r
    disc = b * b - c
    with np.errstate(invalid='ignore'):
        t = -b - np.sqrt(disc)
    return np.where((disc >= 0) & (t > 1e-6), t, np.inf)


def incidence_ok(dx, dy, seg, half_deg):
    (ax, ay), (bx, by) = seg
    nx, ny = -(by - ay), bx - ax
    n = np.hypot(nx, ny)
    cosang = np.abs(dx * nx + dy * ny) / n
    return cosang >= np.cos(np.deg2rad(half_deg))


def cast(ox, oy, dx, dy, person_xy, allow_mirror=True):
    """Returns (range, kind) per ray. kind: 0 none, 1 wall/post, 2 glass, 3 mirror-normal,
    4 ghost (via mirror), 5 person."""
    x0, y0, x1, y1 = ROOM
    opaque = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
    for p in POSTS:
        opaque += box_segments(*p)
    t_op = np.min([seg_intersect(ox, oy, dx, dy, s) for s in opaque], axis=0)
    t_pe = circle_intersect(ox, oy, dx, dy, person_xy[0], person_xy[1], PERSON_R)
    t_gl = seg_intersect(ox, oy, dx, dy, GLASS)
    t_gl = np.where(incidence_ok(dx, dy, GLASS, GLASS_HALF_DEG), t_gl, np.inf)  # else transparent
    t_mi = seg_intersect(ox, oy, dx, dy, MIRROR) if allow_mirror else np.full_like(ox, np.inf)

    ts = np.vstack([t_op, t_gl, t_pe, t_mi])
    which = np.argmin(ts, axis=0)
    t = ts[which, np.arange(len(ox))]
    kind = np.select([np.isinf(t), which == 0, which == 1, which == 2], [0, 1, 2, 5], 3)

    # mirror: near-normal -> return from mirror; else specular reflection
    is_m = kind == 3
    normal_m = incidence_ok(dx, dy, MIRROR, MIRROR_HALF_DEG)
    refl = is_m & ~normal_m
    if np.any(refl):
        hx, hy = ox[refl] + t[refl] * dx[refl], oy[refl] + t[refl] * dy[refl]
        rdx, rdy = dx[refl], -dy[refl]  # mirror is horizontal
        t2, k2 = cast(hx, hy, rdx, rdy, person_xy, allow_mirror=False)
        t[refl] = t[refl] + t2
        kind[refl] = np.where(k2 == 0, 0, 4)
    return t, kind


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out', help='output .rays file')
    ap.add_argument('--loops', type=int, default=2)
    ap.add_argument('--rate', type=float, default=20.0, help='scan rate [Hz]')
    ap.add_argument('--speed', type=float, default=0.5, help='robot speed [m/s]')
    ap.add_argument('--noise', type=float, default=0.01, help='range noise sigma [m]')
    ap.add_argument('--seed', type=int, default=0)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)

    # rectangular loop around the glass pane; alternate direction each loop
    wp = np.array([[1.5, 1.5], [10.5, 1.5], [10.5, 6.5], [1.5, 6.5], [1.5, 1.5]])
    seglen = np.hypot(*np.diff(wp, axis=0).T)
    per = seglen.sum()
    step = a.speed / a.rate
    s_all = np.arange(0, per * a.loops, step)
    poses = []
    for s in s_all:
        lp, sl = divmod(s, per)
        if int(lp) % 2 == 1:
            sl = per - sl
        k = np.searchsorted(np.cumsum(seglen), sl, side='right')
        k = min(k, len(seglen) - 1)
        s0 = np.concatenate([[0], np.cumsum(seglen)])[k]
        f = (sl - s0) / seglen[k]
        p = wp[k] + f * (wp[k + 1] - wp[k])
        d = (wp[k + 1] - wp[k]) * (1 if int(lp) % 2 == 0 else -1)
        poses.append((p[0], p[1], np.arctan2(d[1], d[0])))

    t0 = 1700000000.0
    beam = np.linspace(-FOV / 2, FOV / 2, N_RAYS)
    out = np.zeros(len(poses) * N_RAYS, RAYS_DTYPE)
    counts = np.zeros(6, int)
    ghost_pts = []
    for k, (x, y, yaw) in enumerate(poses):
        tsec = k / a.rate
        ph = (PERSON_V * tsec) % (2 * (PERSON_Y1 - PERSON_Y0))
        py = PERSON_Y0 + (ph if ph < PERSON_Y1 - PERSON_Y0 else 2 * (PERSON_Y1 - PERSON_Y0) - ph)
        ang = yaw + beam
        dx, dy = np.cos(ang), np.sin(ang)
        ox, oy = np.full(N_RAYS, x), np.full(N_RAYS, y)
        t, kind = cast(ox, oy, dx, dy, (PERSON_X, py))
        r = t + rng.normal(0, a.noise, N_RAYS)
        bad = (kind == 0) | (t > MAX_RANGE)
        r = np.where(bad, -1.0, r)
        rr = np.where(bad, 0.0, r)
        sl = slice(k * N_RAYS, (k + 1) * N_RAYS)
        out['sx'][sl], out['sy'][sl] = x, y
        out['ex'][sl], out['ey'][sl] = x + rr * dx, y + rr * dy
        out['r'][sl], out['th'][sl] = r, beam
        out['i'][sl], out['idx'][sl] = 1000, 0
        out['ts'][sl] = t0 + tsec + np.arange(N_RAYS) * (1.0 / a.rate / N_RAYS)
        counts += np.bincount(kind, minlength=6)
        g = (kind == 4) & ~bad & (r < 10)
        if np.any(g):
            ghost_pts.append(np.c_[x + rr[g] * dx[g], y + rr[g] * dy[g]])
    out.tofile(a.out)
    names = ['none', 'wall/post', 'glass', 'mirror', 'ghost', 'person']
    print('[sim] scans=%d rays=%d -> %s' % (len(poses), len(out), a.out))
    print('[sim] ray outcome counts: ' + ', '.join('%s=%d' % (n, c) for n, c in zip(names, counts)))
    gt = dict(room=ROOM, glass=GLASS, posts=POSTS, mirror=MIRROR,
              person=dict(x=PERSON_X, y0=PERSON_Y0, y1=PERSON_Y1, r=PERSON_R),
              n_scans=len(poses), n_rays=len(out), counts=dict(zip(names, counts.tolist())),
              glass_half_deg=GLASS_HALF_DEG, mirror_half_deg=MIRROR_HALF_DEG)
    json.dump(gt, open(a.out + '.gt.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
