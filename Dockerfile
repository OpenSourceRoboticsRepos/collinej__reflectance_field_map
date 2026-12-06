# Reflectance Field Map (Foster, Johnson, Kuipers, ICRA 2023) -- headless replication of pyRFM.ipynb
#
# The paper's dataset (bbb3_glass_eval_111716.rays) is NOT public. The demo therefore
# simulates a 2D lidar (1081 beams / 270 deg) in a 12x8 m room with a free-standing glass
# pane, a mirror panel (reflection ghosts) and a walking person, runs the upstream
# notebook unchanged except for 4 headless patches (docker/patch_notebook.py), and scores
# the final RFM map against ground truth and a naive occupancy grid.
#
# Build:  docker build --progress=plain -t osrr/collinej__reflectance_field_map:demo .
# Run:    docker run --rm --name osrr_rfm osrr/collinej__reflectance_field_map:demo
#         (prints '[demo] RESULT: PASS|FAIL'; ~10 GB RAM, CPU only, a few minutes)
# Keep outputs (executed notebook, HIT/MISS/allkept PNGs, metrics.json):
#         docker run --rm --name osrr_rfm -v $PWD/out:/out osrr/collinej__reflectance_field_map:demo
# Your own rays file (paper binary format) placed in ./out, full upstream map size (~50 GB RAM):
#         docker run --rm -v $PWD/out:/out -e RAYFILE=my.rays -e RFM_W=800 -e RFM_H=1200 \
#             osrr/collinej__reflectance_field_map:demo
FROM python:3.8-slim-bullseye

ENV PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1 MPLBACKEND=Agg
# Notebook metadata says Python 3.8.10; pin an era-appropriate stack.
RUN pip install numpy==1.24.4 scipy==1.10.1 matplotlib==3.7.5 tqdm==4.66.1 \
        opencv-python-headless==4.8.1.78 nbconvert==7.16.4 ipykernel==6.29.5 nbformat==5.10.4

COPY . /rfm
WORKDIR /out
CMD ["/rfm/docker/run_demo.sh"]
