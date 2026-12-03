#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""Max volumetric speed test as a spiral: one wall, Z rising continuously, the speed rising with height.

A round single-wall cup (no raft, a few loops of brim on the first layer). Above the base the volumetric
flow climbs linearly from --start to --end mm^3/s; the console and the display announce every --step,
so when the extruder starts to skip or the wall goes thin you can cancel and read the last message
(or measure the height: flow = start + (end - start) * (Z - base) / (height - base)).

usage: flowspiral.py OUT.gcode [--start 1 --end 5 --step 0.25 --height 25 --lh 0.08 --width 0.22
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
base_top = a.first_lh + (a.base_layers - 1) * a.lh
flow_at = lambda z: a.start + (a.end - a.start) * min(max((z - base_top) / (a.height - base_top), 0), 1)

g(f"; Spiral max volumetric speed test (tools/flowspiral.py): {a.diameter:g} mm single wall, {a.width:g} mm line, "
  f"{a.lh:g} mm layers, {a.temp:g} C, PA {a.pa:g}, fan {a.fan}")
g(f"; flow rises {a.start:g} -> {a.end:g} mm3/s from Z {base_top:.2f} to Z {a.height:g} "
  f"({(a.end - a.start) / (a.height - base_top):.3f} mm3/s per mm); speed = flow / {area:.4f} mm2")
for k in range(int(round((a.end - a.start) / a.step)) + 1):
    v = a.start + k * a.step
    z = base_top + (v - a.start) / (a.end - a.start) * (a.height - base_top)
    g(f";   {v:5.2f} mm3/s = {v / area:5.0f} mm/s at Z {z:5.2f}")
rb = R + a.brim * a.width
g(f"EXCLUDE_OBJECT_DEFINE NAME=flow_spiral CENTER={CX:g},{CY:g} POLYGON=[[{CX - rb:.1f},{CY - rb:.1f}],[{CX + rb:.1f},{CY - rb:.1f}],"
  f"[{CX + rb:.1f},{CY + rb:.1f}],[{CX - rb:.1f},{CY + rb:.1f}]]")
g(f"PRINT_START EXTRUDER={a.temp:g} BED={a.bed:g} FILAMENT={a.filament} NOZZLE={a.nozzle:g}")
g(f"SET_PRESSURE_ADVANCE ADVANCE={a.pa:g}")
g(f"SET_VELOCITY_LIMIT VELOCITY={a.max_speed:g} ACCEL=3000 SQUARE_CORNER_VELOCITY=5")
g("M221 S100"); g("G90"); g("M83"); g("M107")
g("EXCLUDE_OBJECT_START NAME=flow_spiral")

pos = [None, None]
def lap(r, z0, z1, f_of_z, h):
    """One lap at radius r from angle 0, Z rising from z0 to z1 (z0 == z1: flat)."""
    for i in range(1, SEG + 1):
        t = 2 * math.pi * i / SEG
        x, y, z = CX + r * math.cos(t), CY + r * math.sin(t), z0 + (z1 - z0) * i / SEG
        d = math.hypot(x - pos[0], y - pos[1])
        g(f"G1 X{x:.3f} Y{y:.3f}" + (f" Z{z:.4f}" if z1 != z0 else "") +
          f" E{d * a.width * h / FIL_A:.5f} F{f_of_z(z) * 60:.0f}")
        pos[0], pos[1] = x, y

# first layer: brim loops outside in, then the wall
g(f"G0 X{CX + rb:.3f} Y{CY:.3f} F12000"); g(f"G1 Z{a.first_lh:.3f} F600")
pos[:] = [CX + rb, CY]
for k in range(a.brim, -1, -1):
    r = R + k * a.width
    g(f"G1 X{CX + r:.3f} Y{CY:.3f} F{BASE_F * 60}"); pos[:] = [CX + r, CY]
    lap(r, a.first_lh, a.first_lh, lambda z: BASE_F, a.first_lh)
# base layers: flat, slow
z = a.first_lh
for k in range(1, a.base_layers):
    z = round(z + a.lh, 4)
    g(f";LAYER_CHANGE"); g(f";Z:{z:.3f}"); g(f"G1 Z{z:.3f} F600")
    if k == 1:
        g(f"M106 S{a.fan}")
    lap(R, z, z, lambda zz: BASE_F, a.lh)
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
    lap(R, z, z1, lambda zz: flow_at(zz) / area, a.lh)
    z = z1
g("EXCLUDE_OBJECT_END NAME=flow_spiral")
g("M107"); g(f"G91"); g("G1 Z5 F600"); g("G90")
g("PRINT_END")
open(a.out, "w").write("\n".join(out) + "\n")
t = (2 * math.pi * R) * (a.brim + 1) / BASE_F + (2 * math.pi * R) * (a.base_layers - 1) / BASE_F
zz = base_top
while zz < a.height:
    t += 2 * math.pi * R / (flow_at(zz) / area); zz += a.lh
print(f"{a.out}: {len(out)} lines, about {t / 60:.0f} min if it runs to the top ({a.end / area:.0f} mm/s at the end)")
