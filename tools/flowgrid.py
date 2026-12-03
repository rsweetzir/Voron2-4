#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""Flow-ratio test sliced by OrcaSlicer: a 4 x 4 grid of small squares, each at its own flow.

Every square is a real Orca print (walls, --bottom bottom layers, --infill gyroid, --top top layers) sliced
with the given presets; every extrusion inside a square's EXCLUDE_OBJECT block is then scaled by that square's
flow, so all 16 share one slice and differ only in flow. Mainsail's status message shows the current square's flow.

Squares are numbered by notches cut through the full height of the walls, readable from the side:
  notches in the FRONT edge = column (1-4, left to right), notches in the LEFT edge = row (1-4, front to back).
Flow rises in reading order: row 1 (front) columns 1-4, then row 2, ... (default 74, 76, ... 104 %).

usage: flowgrid.py OUT.gcode [--flows 74,76,...] [--size 12] [--gap 8] [--infill-layers 8] [--top 5] [--bottom 1]
       [--density 50%] [--printer ...] [--process ...] [--filament ...]
Needs the calsuite venv (manifold3d, numpy) and ~/voron-gcodes/bin/slice_presets.py.
"""
import argparse, os, re, shutil, struct, subprocess, sys
import manifold3d as mf, numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--flows", default=",".join(str(74 + 2 * i) for i in range(16)))
ap.add_argument("--size", type=float, default=12.0); ap.add_argument("--gap", type=float, default=8.0)
ap.add_argument("--lh", type=float, default=0.08); ap.add_argument("--first-lh", type=float, default=0.1)
ap.add_argument("--bottom", type=int, default=1); ap.add_argument("--infill-layers", type=int, default=8)
ap.add_argument("--top", type=int, default=5)
ap.add_argument("--density", default="50%"); ap.add_argument("--pattern", default="gyroid")
ap.add_argument("--notch", type=float, default=1.0, help="notch width and depth, mm")
ap.add_argument("--printer", default="Voron 2.4 300 0.2 Slicer Retraction")
ap.add_argument("--process", default="Voron 0.08mm PLA 0.2")
ap.add_argument("--filament", default="Voron PLA Panchroma Matte White")
a = ap.parse_args()
flows = [float(f) for f in a.flows.split(",")]
assert len(flows) == 16, "need 16 flows"
WORK = os.path.expanduser("~/.cache/flowgrid"); shutil.rmtree(WORK, ignore_errors=True); os.makedirs(WORK)
PY = os.path.expanduser("~/.venvs/calsuite/bin/python3"); SP = os.path.expanduser("~/voron-gcodes/bin/slice_presets.py")

layers = a.bottom + a.infill_layers + a.top
H = round(a.first_lh + (layers - 1) * a.lh, 4)
S, N = a.size, a.notch
pitch = S + a.gap
def save(m, p):
    mesh = m.to_mesh(); v, f = np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts)
    with open(p, "wb") as o:
        o.write(b"\0" * 80 + struct.pack("<I", len(f)))
        for t in v[f]:
            n = np.cross(t[1] - t[0], t[2] - t[0]); l = np.linalg.norm(n); n = n / l if l else n
            o.write(struct.pack("<12fH", *n, *t[0], *t[1], *t[2], 0))
def notches(count):
    """`count` notches centred along an edge: offsets of their centres from the edge centre."""
    return [(i - (count - 1) / 2) * 2 * N for i in range(count)]
models, centres = [], []
for k in range(16):
    r, c = k // 4 + 1, k % 4 + 1                                   # row front->back, column left->right
    cx, cy = 150 + (c - 2.5) * pitch, 150 + (r - 2.5) * pitch
    sq = mf.Manifold.cube([S, S, H]).translate([cx - S / 2, cy - S / 2, 0])
    for d in notches(c):                                           # front edge (-Y): column
        sq = sq - mf.Manifold.cube([N, N + 1, H + 2]).translate([cx + d - N / 2, cy - S / 2 - 1, -1])
    for d in notches(r):                                           # left edge (-X): row
        sq = sq - mf.Manifold.cube([N + 1, N, H + 2]).translate([cx - S / 2 - 1, cy + d - N / 2, -1])
    p = f"{WORK}/flow{k + 1:02d}.stl"; save(sq, p); models.append(p); centres.append((cx, cy))

r = subprocess.run([PY, SP, WORK, ",".join(models), a.printer, a.process, a.filament,
                    f"--set=layer_height={a.lh:g}", f"--set=initial_layer_print_height={a.first_lh:g}",
                    f"--set=bottom_shell_layers={a.bottom}", "--set=bottom_shell_thickness=0",
                    f"--set=top_shell_layers={a.top}", "--set=top_shell_thickness=0",
                    f"--set=sparse_infill_density={a.density}", f"--set=sparse_infill_pattern={a.pattern}",
                    "--set=brim_type=no_brim", "--set=skirt_loops=0", "--set=enable_support=0",
                    "--set=exclude_object=1", "--set=gcode_label_objects=1"], capture_output=True, text=True)
if r.returncode:
    sys.exit(r.stdout[-1500:] + r.stderr[-1500:])
src = open(f"{WORK}/out/plate_1.gcode").read().splitlines()
if not any(l.startswith("M83") for l in src):
    sys.exit("expected relative extrusion (M83)")

# ---- scale every extrusion inside each object's block by its flow (positive E with XY only: retracts, wipes
# and unretracts stay as sliced). Not M221: Klipper's M221 scales retracts too, so a square retracting at 74 %
# and the next unretracting at 104 % would leave a blob. M117 shows the flow in Mainsail's status message.
out, cur, scaled = [], None, [0] * 16
for l in src:
    m = re.match(r"EXCLUDE_OBJECT_START NAME=(\S+)", l)
    if m:
        cur = int(re.search(r"flow(\d\d)", m.group(1)).group(1)) - 1
        out.append(l); out.append(f"M117 Flow {flows[cur]:g}% (row {cur // 4 + 1} col {cur % 4 + 1})")
        continue
    if l.startswith("EXCLUDE_OBJECT_END"):
        cur = None
    elif cur is not None and l.startswith("G1 ") and (" X" in l or " Y" in l):
        e = re.search(r" E(\d*\.?\d+)", l)
        if e:
            l = l[:e.start()] + f" E{float(e.group(1)) * flows[cur] / 100:.5f}" + l[e.end():]
            scaled[cur] += 1
    out.append(l)
    if l.startswith("PRINT_START"):
        out.append(f'RESPOND MSG="Flow grid: 16 squares {flows[0]:g}-{flows[-1]:g}%, front row first, left to right"')
missing = [k + 1 for k in range(16) if not scaled[k]]
if missing:
    sys.exit(f"no extrusions found for squares {missing}")
hdr = [f"; Flow grid (tools/flowgrid.py): 4 x 4 squares {S:g} mm, {a.bottom} bottom + {a.infill_layers} infill ({a.density} {a.pattern}) "
       f"+ {a.top} top layers, {a.lh:g} mm layers, H {H:g} mm; flow scaled per object",
       "; notches: FRONT edge = column (1-4 left to right), LEFT edge = row (1-4 front to back)"]
for k in range(16):
    hdr.append(f";   row {k // 4 + 1} col {k % 4 + 1} at X{centres[k][0]:.0f} Y{centres[k][1]:.0f}: {flows[k]:g}%")
open(a.out, "w").write("\n".join(hdr + out) + "\n")
t = next((l for l in src if "estimated printing time (normal mode)" in l), "").split("=")[-1].strip()
print(f"{a.out}: extrusions per square {scaled}; Orca estimate {t}")
