# CLAUDE.md

## What this is

Reference implementation of the **Reflectance Field Map (RFM)** (Foster, Johnson, Kuipers, ICRA 2023:
"The Reflectance Field Map: Mapping Glass and Specular Surfaces in Dynamic Environments").
The repo contains only `pyRFM.ipynb`, the batch Python implementation used for the paper results.
The online C++ version lives in the separate Vulcan repo (`src/hssh/metrical/mapping`), not here;
the `feature/initial-cxx-library` branch is a separate, unfinished C++ port.

## Algorithm (pyRFM.ipynb)

- Input: binary `.rays` file, one record per lidar beam, little endian:
  `sx,sy,ex,ey,r,th (float32), i,idx (int32), ts (float64)`, already in the map frame;
  1081 beams per scan; bad beams have negative range; only `0 < r < 10` m is used.
- Voxel grid `(W, H, th_bins)` = (x, y, beam direction), 5 cm cells, 0.25 deg bins (1440).
- `doRFM()`: rasterize HITs (endpoints) and MISSes (traversed cells, max 200 cells) per (x,y,theta);
  `vox_refl = HIT/(HIT+MISS)`, voxel reflective if > 0.3.
- `selectH()`: 3D connected components (theta wraps around, see `unify_labels`); components
  connected to "highly visible" cells (reflective over > 30 deg of directions) are kept. This
  keeps glass (visible only near its normal) attached to frames/posts (the "H" shape) and drops
  moving objects.
- `classify()`: rays that pass through kept cells beyond `PEN_DEPTH` are flagged as reflections;
  their HIT is not rendered when `doRFM()`/`selectH()` are repeated.
- Output: `allkept.png` (final 2D map), `HIT.png`/`MISS.png` (tiled theta layers, uint16),
  `refl_cache.png`, `countvis/counttrans/countratio.png`, and a `<t0>_<t1>.info` with `T_px_f`.

Memory: arrays are allocated at full `W*H*1440`; the upstream 800x1200 grid needs ~50 GB RAM.

## Running / Docker

The paper dataset (`bbb3_glass_eval_111716.rays`) is not public. The replication adds:

- `Dockerfile` (python:3.8-slim-bullseye, numpy 1.24 / scipy 1.10 / opencv headless / nbconvert).
- `docker/simulate_rays.py`: synthetic Hokuyo-like data (12x8 m room, glass pane with posts,
  mirror panel producing reflection ghosts, walking person) + ground-truth JSON.
- `docker/patch_notebook.py`: makes a headless copy of the notebook (inline matplotlib,
  rayfile/W/H from env `RFM_RAYFILE`/`RFM_W`/`RFM_H`, missing `import sys`). Upstream file untouched.
- `docker/evaluate.py`: scores `allkept.png` vs ground truth and a naive occupancy grid.
- `docker/run_demo.sh`: the default CMD; prints `[demo] RESULT: PASS|FAIL`.

```
docker build --progress=plain -t osrr/collinej__reflectance_field_map:demo .
docker run --rm --name osrr_rfm -v $PWD/out:/out osrr/collinej__reflectance_field_map:demo
```
CPU only, no ROS, no GPU.
