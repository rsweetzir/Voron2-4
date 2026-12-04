#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""Retraction test: two small round two-wall towers --gap mm apart, retraction length rising every band.

Every layer prints tower A, retracts (slicer-style G1 E-, like the Orca printer preset), lifts --zhop, travels
to tower B, unretracts and prints it; then the same back for the next layer. No wipe, so only the
retraction length is tested. Look for strings/hairs between the towers and blobs/zits at the seam (the
front of each tower, where both start): pick the shortest length that is clean. Band k (from 1) covers
Z (k-1)*band_h .. k*band_h; Mainsail's status shows the current length.

usage: retracttower.py OUT.gcode [--start 0.2 --step 0.1 --bands 11 --band-h 2 --speed 35 --rspeed 35 ...]
"""
import argparse, math

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--start", type=float, default=0.2); ap.add_argument("--step", type=float, default=0.1)
ap.add_argument("--bands", type=int, default=11); ap.add_argument("--band-h", type=float, default=2.0)
ap.add_argument("--rspeed", type=float, default=35); ap.add_argument("--uspeed", type=float, default=30)
ap.add_argument("--zhop", type=float, default=0.2); ap.add_argument("--travel", type=float, default=150)
ap.add_argument("--diameter", type=float, default=10.0); ap.add_argument("--gap", type=float, default=40.0)
ap.add_argument("--speed", type=float, default=25, help="outer wall mm/s (inner wall +10)")
ap.add_argument("--accel", type=float, default=1000)
ap.add_argument("--lh", type=float, default=0.08); ap.add_argument("--first-lh", type=float, default=0.1)
ap.add_argument("--width", type=float, default=0.22); ap.add_argument("--flow", type=float, default=100)
ap.add_argument("--brim", type=int, default=4)
ap.add_argument("--temp", type=float, default=215); ap.add_argument("--bed", type=float, default=60)
ap.add_argument("--pa", type=float, default=0.05); ap.add_argument("--nozzle", type=float, default=0.2)
ap.add_argument("--filament", default="PLA"); ap.add_argument("--fan", type=int, default=255)
a = ap.parse_args()

FIL_A = math.pi * (1.75 / 2) ** 2
W = a.width
lens = [round(a.start + a.step * i, 3) for i in range(a.bands)]
H = a.band_h * a.bands
SEG = 72
centres = [(150 - a.gap / 2, 150.0), (150 + a.gap / 2, 150.0)]
out, pos = [], [0.0, 0.0]
g = out.append

def circle(c, r):
    """closed loop starting at the front (-Y) of the circle, counter-clockwise"""
    return [(c[0] + r * math.sin(2 * math.pi * i / SEG), c[1] - r * math.cos(2 * math.pi * i / SEG)) for i in range(SEG + 1)]

def ext(x, y, h, f):
    d = math.hypot(x - pos[0], y - pos[1])
    g(f"G1 X{x:.3f} Y{y:.3f} E{d * W * h * a.flow / 100 / FIL_A:.5f} F{f * 60:.0f}")
    pos[0], pos[1] = x, y

def loop(pts, h, f):
    g(f"G0 X{pts[0][0]:.3f} Y{pts[0][1]:.3f} F{a.travel * 60:.0f}"); pos[:] = pts[0]
    for p in pts[1:]:
        ext(*p, h, f)

def hop_travel(x, y, z, rl):
    g(f"G1 E-{rl:.3f} F{a.rspeed * 60:.0f}")
    g(f"G1 Z{z + a.zhop:.3f} F1200")
    g(f"G0 X{x:.3f} Y{y:.3f} F{a.travel * 60:.0f}"); pos[:] = [x, y]
    g(f"G1 Z{z:.3f} F1200")
    g(f"G1 E{rl:.3f} F{a.uspeed * 60:.0f}")

def tower(c, z, h, first):
    R = a.diameter / 2 - W / 2
    rings = [R + k * W for k in range(a.brim, 0, -1)] if first else []
    for r in rings + [R - W]:                              # brim outside in, then inner wall
        loop(circle(c, r), h, 15 if first else a.speed + 10)
    loop(circle(c, R), h, 15 if first else a.speed)        # outer wall

g(f"; Retraction tower (tools/retracttower.py): two {a.diameter:g} mm two-wall towers {a.gap:g} mm apart, "
  f"retract {a.rspeed:g} / unretract {a.uspeed:g} mm/s, z-hop {a.zhop:g}, travel {a.travel:g} mm/s, no wipe, "
  f"{a.lh:g} mm layers, flow {a.flow:g}%, PA {a.pa:g}, {a.temp:g}C")
g(f"; retraction length per {a.band_h:g} mm band, bottom to top: " +
  ", ".join(f"{v:g} (Z {i * a.band_h:g}-{(i + 1) * a.band_h:g})" for i, v in enumerate(lens)))
r = a.diameter / 2 + a.brim * W + 1
g(f"EXCLUDE_OBJECT_DEFINE NAME=retract_towers CENTER=150,150 POLYGON=[[{centres[0][0] - r:.1f},{150 - r:.1f}],"
  f"[{centres[1][0] + r:.1f},{150 - r:.1f}],[{centres[1][0] + r:.1f},{150 + r:.1f}],[{centres[0][0] - r:.1f},{150 + r:.1f}]]")
g(f"PRINT_START EXTRUDER={a.temp:g} BED={a.bed:g} FILAMENT={a.filament} NOZZLE={a.nozzle:g}")
g(f"SET_PRESSURE_ADVANCE ADVANCE={a.pa:g}")
g(f"SET_VELOCITY_LIMIT ACCEL={a.accel:g} SQUARE_CORNER_VELOCITY=5")
g("G90"); g("M83"); g("M107")
g("EXCLUDE_OBJECT_START NAME=retract_towers")
z, layer, cur = a.first_lh, 0, None
start = circle(centres[0], a.diameter / 2 - W / 2 + a.brim * W)[0]
g(f"G0 X{start[0]:.3f} Y{start[1]:.3f} F{a.travel * 60:.0f}"); g(f"G1 Z{z:.3f} F600"); pos[:] = start
while z <= H + 1e-6:
    band = min(int((z - 1e-6) // a.band_h), a.bands - 1)
    rl = lens[band]
    if rl != cur:
        g(f"; ---- band {band + 1}: retract {rl:g} mm from Z {z:.2f}")
        g(f"M117 Retract {rl:g} mm (band {band + 1}/{a.bands}, Z {band * a.band_h:g}-{(band + 1) * a.band_h:g})")
        g(f'RESPOND MSG="Retraction {rl:g} mm from Z {z:.2f}"')
        cur = rl
    h = a.first_lh if layer == 0 else a.lh
    g(";LAYER_CHANGE"); g(f";Z:{z:.3f}")
    if layer == 1:
        g(f"M106 S{a.fan}")
    order = centres if layer % 2 == 0 else centres[::-1]
    for i, c in enumerate(order):
        if layer or i:                                     # travel to this tower's start (not the very first)
            s = circle(c, a.diameter / 2 - W / 2 + (a.brim * W if layer == 0 else -W))[0]
            hop_travel(s[0], s[1], z, rl)
        tower(c, z, h, layer == 0)
    layer += 1
    z = round(z + a.lh, 4)
g("G1 E-0.5 F2100"); g("EXCLUDE_OBJECT_END NAME=retract_towers")
g("M107"); g("G91"); g("G1 Z5 F600"); g("G90")
g("PRINT_END")
open(a.out, "w").write("\n".join(out) + "\n")
lap = 2 * math.pi * a.diameter / 2
t = layer * 2 * (lap / (a.speed + 10) + lap / a.speed)
print(f"{a.out}: {layer} layers, {H:g} mm, about {t / 60:.0f} min of walls; lengths {lens}")
