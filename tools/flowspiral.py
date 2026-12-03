#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""Max volumetric speed test as a spiral: one wall, Z rising continuously, the speed rising with height.

A single-wall spiral (no raft, a few loops of brim on the first layer). Above the base the volumetric
flow climbs linearly from --start to --end mm^3/s; the console and the display announce every --step,
so when the extruder starts to skip or the wall goes thin you can cancel and read the last message
(or measure the height: flow = start + (end - start) * (Z - base) / (height - base)).

--shape e uses the outline of OrcaSlicer's own max flowrate model (calib/volumetric_speed/
SpeedTestStructure, an E: long straights and tight turns), XY scaled by --scale (needs the calsuite venv
for DracoPy/manifold3d); --shape circle is a round cup of --diameter.

usage: flowspiral.py OUT.gcode [--shape e --scale 0.5] [--start 1 --end 5 --step 0.25 --height 25 --lh 0.08 --width 0.22
       --diameter 70 --temp 215 --bed 60 --pa 0.04 --nozzle 0.2 --fan 255]
"""
import argparse, math

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--start", type=float, default=1.0); ap.add_argument("--end", type=float, default=5.0)
ap.add_argument("--step", type=float, default=0.25, help="announce every this many mm^3/s")
ap.add_argument("--height", type=float, default=25.0)
ap.add_argument("--lh", type=float, default=0.08); ap.add_argument("--first-lh", type=float, default=0.1)
ap.add_argument("--width", type=float, default=0.22)
ap.add_argument("--diameter", type=float, default=70.0)
ap.add_argument("--shape", choices=["circle", "e"], default="circle")
ap.add_argument("--scale", type=float, default=0.5, help="--shape e: XY scale of Orca's 180 x 100 mm model")
ap.add_argument("--orca", default="/Applications/OrcaSlicer.app/Contents/Resources")
ap.add_argument("--base-layers", type=int, default=3, help="slow layers before the spiral starts")
ap.add_argument("--brim", type=int, default=6, help="brim loops on the first layer")
ap.add_argument("--temp", type=float, default=215); ap.add_argument("--bed", type=float, default=60)
ap.add_argument("--pa", type=float, default=0.04); ap.add_argument("--nozzle", type=float, default=0.2)
ap.add_argument("--fan", type=int, default=255); ap.add_argument("--filament", default="PLA")
ap.add_argument("--max-speed", type=float, default=300, help="printer max_velocity, mm/s")
a = ap.parse_args()

FIL_A = math.pi * (1.75 / 2) ** 2
CX = CY = 150.0
R = a.diameter / 2
SEG = 180                                    # segments per lap (2 deg)
BASE_F = 15                                  # mm/s for the base layers
out = []; g = out.append
area = a.lh * a.width
vmax = a.end / area
if vmax > a.max_speed:
    raise SystemExit(f"--end {a.end} mm3/s needs {vmax:.0f} mm/s at {a.width}x{a.lh}; max is {a.max_speed:g}: lower --end or widen the line")
if a.shape == "circle":
    PATH = [(CX + R * math.cos(2 * math.pi * i / SEG), CY + R * math.sin(2 * math.pi * i / SEG)) for i in range(SEG)]
    BRIM = [[(CX + (R + k * a.width) * math.cos(2 * math.pi * i / SEG), CY + (R + k * a.width) * math.sin(2 * math.pi * i / SEG))
             for i in range(SEG)] for k in range(a.brim + 1)]
else:
    import DracoPy, manifold3d as mf, numpy as np
    m = DracoPy.decode(open(f"{a.orca}/calib/volumetric_speed/SpeedTestStructure.drc", "rb").read())
    pts = np.asarray(m.points, np.float64).reshape(-1, 3)
    solid = mf.Manifold(mf.Mesh(vert_properties=pts.astype(np.float32), tri_verts=np.asarray(m.faces, np.uint32).reshape(-1, 3)))
    sec = solid.slice(1.0)
    lo, hi = np.array(sec.bounds()[:2]), np.array(sec.bounds()[2:])
    sec = sec.translate((-(lo + hi) / 2).tolist()).scale([a.scale, a.scale]).translate([CX, CY])
    # wall centre line: half a line inside the model outline (Orca's outer wall); brim loops outside
    def ring(d):
        polys = sec.offset(d, mf.JoinType.Round, 2, 16).to_polygons() if d else sec.to_polygons()
        poly = max(polys, key=len)
        q = [tuple(map(float, v)) for v in poly]
        a2 = sum(q[i][0] * q[i - 1][1] - q[i - 1][0] * q[i][1] for i in range(len(q)))
        q = q if a2 < 0 else q[::-1]                                    # same direction for all loops
        # drop points that are (nearly) on a straight line: fewer, longer moves
        keep = [q[0]]
        for i in range(1, len(q)):
            p0, p1, p2 = keep[-1], q[i], q[(i + 1) % len(q)]
            cross = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0])
            if abs(cross) / max(math.dist(p0, p2), 1e-9) > 0.005:          # > 5 um off the line: keep
                keep.append(p1)
        q = keep
        i0 = min(range(len(q)), key=lambda i: (q[i][1], -q[i][0]))     # start at the front right
        return q[i0:] + q[:i0]
    PATH = ring(-a.width / 2)
    BRIM = [ring(-a.width / 2 + k * a.width) for k in range(a.brim + 1)]
LAP = sum(math.dist(PATH[i - 1], PATH[i]) for i in range(len(PATH)))
base_top = a.first_lh + (a.base_layers - 1) * a.lh
flow_at = lambda z: a.start + (a.end - a.start) * min(max((z - base_top) / (a.height - base_top), 0), 1)

g(f"; Spiral max volumetric speed test (tools/flowspiral.py): {a.shape} single wall, {a.width:g} mm line, "
  f"{a.lh:g} mm layers, {a.temp:g} C, PA {a.pa:g}, fan {a.fan}")
g(f"; flow rises {a.start:g} -> {a.end:g} mm3/s from Z {base_top:.2f} to Z {a.height:g} "
  f"({(a.end - a.start) / (a.height - base_top):.3f} mm3/s per mm); speed = flow / {area:.4f} mm2")
for k in range(int(round((a.end - a.start) / a.step)) + 1):
    v = a.start + k * a.step
    z = base_top + (v - a.start) / (a.end - a.start) * (a.height - base_top)
    g(f";   {v:5.2f} mm3/s = {v / area:5.0f} mm/s at Z {z:5.2f}")
bx = [p[0] for p in BRIM[-1]]; by = [p[1] for p in BRIM[-1]]
x0, x1, y0, y1 = min(bx), max(bx), min(by), max(by)
g(f"; shape {a.shape}: {x1 - x0:.1f} x {y1 - y0:.1f} mm with the brim, {LAP:.0f} mm per lap")
g(f"EXCLUDE_OBJECT_DEFINE NAME=flow_spiral CENTER={CX:g},{CY:g} POLYGON=[[{x0:.1f},{y0:.1f}],[{x1:.1f},{y0:.1f}],"
  f"[{x1:.1f},{y1:.1f}],[{x0:.1f},{y1:.1f}]]")
g(f"PRINT_START EXTRUDER={a.temp:g} BED={a.bed:g} FILAMENT={a.filament} NOZZLE={a.nozzle:g}")
g(f"SET_PRESSURE_ADVANCE ADVANCE={a.pa:g}")
g(f"SET_VELOCITY_LIMIT VELOCITY={a.max_speed:g} ACCEL=3000 SQUARE_CORNER_VELOCITY=5")
g("M221 S100"); g("G90"); g("M83"); g("M107")
g("EXCLUDE_OBJECT_START NAME=flow_spiral")

pos = [None, None]
def lap(path, z0, z1, f_of_z, h):
    """One lap of the closed path from its first point, Z rising with distance from z0 to z1 (z0 == z1: flat)."""
    total = sum(math.dist(path[i - 1], path[i]) for i in range(len(path))); done = 0.0
    for i in range(1, len(path) + 1):
        x, y = path[i % len(path)]
        d = math.hypot(x - pos[0], y - pos[1]); done += d
        z = z0 + (z1 - z0) * done / total
        if d < 1e-4:
            continue
        g(f"G1 X{x:.3f} Y{y:.3f}" + (f" Z{z:.4f}" if z1 != z0 else "") +
          f" E{d * a.width * h / FIL_A:.5f} F{f_of_z(z) * 60:.0f}")
        pos[0], pos[1] = x, y

# first layer: brim loops outside in, then the wall
sx, sy = BRIM[-1][0]
g(f"G0 X{sx:.3f} Y{sy:.3f} F12000"); g(f"G1 Z{a.first_lh:.3f} F600")
pos[:] = [sx, sy]
for k in range(a.brim, -1, -1):
    sx, sy = BRIM[k][0]
    g(f"G1 X{sx:.3f} Y{sy:.3f} F{BASE_F * 60}"); pos[:] = [sx, sy]
    lap(BRIM[k], a.first_lh, a.first_lh, lambda z: BASE_F, a.first_lh)
# base layers: flat, slow
z = a.first_lh
for k in range(1, a.base_layers):
    z = round(z + a.lh, 4)
    g(f";LAYER_CHANGE"); g(f";Z:{z:.3f}"); g(f"G1 Z{z:.3f} F600")
    if k == 1:
        g(f"M106 S{a.fan}")
    lap(PATH, z, z, lambda zz: BASE_F, a.lh)
# spiral
g(f'RESPOND MSG="Spiral from Z {z:.2f}: {a.start:g} -> {a.end:g} mm3/s by Z {a.height:g}"')
next_ann = a.start
while z < a.height - 1e-6:
    z1 = round(min(z + a.lh, a.height), 4)
    while next_ann <= flow_at(z1) + 1e-9 and next_ann <= a.end + 1e-9:
        g(f"M117 {next_ann:.2f} mm3/s Z{z:.1f}")
        g(f'RESPOND MSG="Flow {next_ann:.2f} mm3/s = {next_ann / area:.0f} mm/s (Z {z:.2f})"')
        next_ann = round(next_ann + a.step, 4)
    g(";LAYER_CHANGE"); g(f";Z:{z1:.3f}")
    lap(PATH, z, z1, lambda zz: flow_at(zz) / area, a.lh)
    z = z1
g("EXCLUDE_OBJECT_END NAME=flow_spiral")
g("M107"); g(f"G91"); g("G1 Z5 F600"); g("G90")
g("PRINT_END")
open(a.out, "w").write("\n".join(out) + "\n")
t = LAP * (a.brim + 1) / BASE_F + LAP * (a.base_layers - 1) / BASE_F
zz = base_top
while zz < a.height:
    t += LAP / (flow_at(zz) / area); zz += a.lh
print(f"{a.out}: {len(out)} lines, about {t / 60:.0f} min if it runs to the top ({a.end / area:.0f} mm/s at the end)")
