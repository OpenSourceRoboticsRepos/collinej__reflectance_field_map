---
venue: ICRA
year: 2023
repo: collinej__reflectance_field_map
url: https://github.com/collinej/reflectance_field_map
commit: 6e93430
paper: "The Reflectance Field Map: Mapping Glass and Specular Surfaces in Dynamic Environments"
languages: Python (Jupyter notebook)
ros: none
upstream_docker: none
replication_files: CLAUDE.md, Dockerfile, docker/run_demo.sh, docker/simulate_rays.py, docker/patch_notebook.py, docker/evaluate.py
base_image: python:3.8-slim-bullseye
gpu_required: "no"
data: synthetic (paper dataset bbb3_glass_eval_111716.rays not public; simulated 2240 scans / 2.42M rays, 97 MB, generated at run time)
demo: simulate 2D lidar loops in a room with a glass pane, a mirror and a walking person; execute upstream pyRFM.ipynb headless (nbconvert); score allkept map vs ground truth and a naive occupancy grid
run_command: docker build --progress=plain -t osrr/collinej__reflectance_field_map:demo . && docker run --rm --name osrr_rfm osrr/collinej__reflectance_field_map:demo
result: partial
result_detail: "notebook runs end to end on synthetic data (82 s); RFM keeps glass 1.00 / mirror 1.00 / walls 1.00, 0 ghost and 0 spurious cells vs occupancy grid glass 0.00, mirror 0.07, 477 ghost cells; [demo] RESULT: PASS; paper data unavailable"
fixes: "%matplotlib widget -> inline for headless nbconvert; rayfile and W,H made env-configurable (upstream 800x1200x1440 grid needs ~50 GB RAM); missing import sys in export cell (NameError); synthetic data generator since paper dataset is not released"
image_size: 607 MB
build_minutes: 4
work_minutes: 35
date: "2026-12-06"
---

## Summary

The repository contains a single file of code, `pyRFM.ipynb`, which is the batch Python implementation of the Reflectance Field Map used for the paper's results. The paper's lidar dataset (`bbb3_glass_eval_111716.rays`, hard-coded in the notebook) is not in the repo, its releases, or anywhere public I could find. A later third-party thesis repo (Fabulani/thesis) also had to make its own rays files. So I wrote a simulator that produces data in the notebook's exact binary format. It models a Hokuyo-like scanner (1081 beams, 270 deg FOV) in a room that contains:

- a glass pane with frame posts, which returns only near its normal,
- a mirror panel, which produces reflection ghosts behind the wall,
- a walking person.

The upstream notebook then runs headless in Docker, with 4 small patches applied to a copy. Its final map is scored against ground truth and against a naive occupancy grid. The full RFM pipeline (doRFM -> selectH -> classify -> doRFM -> selectH) ran CPU-only and produced exactly the qualitative behaviour the paper claims. The result is `partial` because the paper's own data and numbers could not be reproduced.

## Repository

- `pyRFM.ipynb` (35 cells). Python 3.8, numpy, scipy.ndimage.label, matplotlib, tqdm, cv2. No requirements file.
- `README.md` points to the online C++ version in the separate Vulcan repo (not built, as instructed). It also says "The Python directory contains ...", but there is no such directory; the notebook sits at the root.
- The branch `feature/initial-cxx-library` holds an unfinished C++ port (not used).
- Memory: the arrays are dense `W*H*1440` voxels. At the upstream 800x1200 size this needs about 50 GB RAM, which matches the third-party devlog reporting a 53 GB peak.

## Steps

1. Read the notebook. The input is a raw little-endian struct per beam (`sx,sy,ex,ey,r,th,i,idx,ts`) already in the map frame, with 1081 beams per scan. Only `0<r<10` m is used. Searched GitHub code, releases and the Vulcan repo for the `.rays` file: not found.
2. Wrote `docker/simulate_rays.py`:
   - Room: 12x8 m.
   - Glass pane at x=6, y=3..5, between two 10x15 cm opaque posts. It returns when the beam is within 8 deg of the normal; otherwise the beam passes through.
   - Mirror on the top wall, x=3..5. It returns within 5 deg of the normal; otherwise the beam reflects specularly and the reported endpoint is a ghost behind the wall.
   - Person: 0.4 m disc walking at 0.6 m/s.
   - Robot: 2 rectangular loops at 0.5 m/s, 20 Hz scans, 1 cm range noise.
   - Output: 2240 scans, 2.42M rays, of which 128,601 are ghost returns.
   - Writes a ground-truth JSON next to the rays file.
3. Wrote `docker/patch_notebook.py`, which makes a patched copy of the notebook. The upstream file is untouched, and every patch asserts that it applied:
   - `%matplotlib widget` (x7) -> `inline`, because ipympl does not work under nbconvert;
   - the rayfile name now comes from `$RFM_RAYFILE`;
   - `W, H` now come from `$RFM_W/$RFM_H`. The demo uses 260x340 cells (13x17 m at 5 cm) to cover the room plus the ghosts, which reach y=16 m;
   - added `import sys` in cell 33. Upstream uses `sys.stdout` there but only imports `sys` in cell 34, so a fresh top-to-bottom run gives a NameError.
4. Wrote `Dockerfile` with python:3.8-slim-bullseye (the notebook metadata says 3.8.10) and pinned versions: numpy 1.24.4, scipy 1.10.1, matplotlib 3.7.5, opencv-python-headless 4.8.1.78, nbconvert 7.16.4, ipykernel 6.29.5. The build took 3.7 min, mostly slow pip downloads.
5. First run: the notebook executed fine in 96 s. My `evaluate.py` failed to parse the `.info` file (`IndentationError`, because of a leading space after `T_px_f=`); fixed with `.strip()`. I also added a "spurious cells" metric (kept cells more than 2 cells from any true structure) so that a map that keeps everything cannot pass.
6. Final clean run of the default container: PASS.

## Result

Final run: notebook 82 s, whole container 1m45s. Host load average 10-13 on 16 cores, with other replications running in parallel.

```
[sim] scans=2240 rays=2421440 -> /out/synthetic_glass_mirror.rays
[sim] ray outcome counts: none=0, wall/post=2214458, glass=18495, mirror=13122, ghost=128601, person=46764
[demo] executing notebook (W=260 H=340 th_bins=1440)
[demo] notebook executed in 82 s
[eval] grid 260x340 cells @ 0.050 m; observed cells=62072
[eval] cells with any lidar HIT: ghost region=1050, person corridor=669
[eval] map        walls   posts   glass  mirror   ghosts   person spurious   total
[eval] rfm        1.000   1.000   1.000   1.000        0        0        0    1723
[eval] occgrid    0.953   1.000   0.000   0.073      477        0      477    1480
[eval] RFM keeps glass pane (recall >= 0.8)                           ok
[eval] RFM glass recall beats occupancy grid by >= 0.3                ok
[eval] RFM keeps walls (recall >= 0.9)                                ok
[eval] RFM keeps mirror panel (recall >= 0.8)                         ok
[eval] RFM ghost (mirror-reflection) cells <= 25% of occupancy grid   ok
[eval] RFM moving-person cells <= occupancy grid                      ok
[eval] RFM cells > 2 cells from any true structure <= 5% of map       ok
[demo] RESULT: PASS
```

What the RFM did compared with a plain hits-vs-misses occupancy grid:

- **Glass:** the occupancy grid loses the glass completely, because it is mostly seen through. The RFM keeps it, through the "H" connection to the posts.
- **Mirror:** the occupancy grid almost loses the mirror (recall 0.07). The RFM keeps it.
- **Ghosts:** the occupancy grid keeps 477 ghost cells behind the mirror wall. The RFM removes all of them.

The outputs in `/out` are the executed notebook and the files the notebook writes: `HIT.png`/`MISS.png` (tiled theta layers), `allkept.png`, `refl_cache.png`, `countvis/counttrans/countratio.png`, the `.info` file, and `metrics.json`.

## How to reproduce

```
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/collinej__reflectance_field_map.git
cd collinej__reflectance_field_map
docker build --progress=plain -t osrr/collinej__reflectance_field_map:demo .
docker run --rm --name osrr_rfm -v $PWD/out:/out osrr/collinej__reflectance_field_map:demo
# own data (paper .rays format) placed in ./out, upstream grid size (~50 GB RAM):
docker run --rm -v $PWD/out:/out -e RAYFILE=my.rays -e RFM_W=800 -e RFM_H=1200 osrr/collinej__reflectance_field_map:demo
```

## Limitations / notes

- **Paper data not available:** the paper's quantitative results on the real BBB3 glass dataset cannot be reproduced. This test is synthetic and qualitative.
- **Simulation is idealized:** no laser-plane tilt and perfect poses. Glass visibility is a hard ±8 deg cone, and the mirror is a perfect specular reflector.
- **Person test is weak:** the walking person is removed by both maps (0 cells each), so it does not tell the RFM's motion removal apart from the baseline. The glass, mirror and ghost results are the discriminating ones.
- **Reflection-removal step not isolated:** the intermediate first-pass map (before `classify()`) is not saved by the notebook, so the effect of that step alone was not measured.
- **Runs CPU only:** the GPU was down; no GPU is needed. There is no ROS and nothing to train.
- **C++ version not tested:** the Vulcan C++ online implementation was not built.
