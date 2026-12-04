#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
# Pressure advance tower (Klipper method): a two-wall square (40 mm) printed fast
# (100 mm/s) at low accel (500) and square_corner_velocity 1, so corner bulges are
# easy to see. Pressure advance steps up every band; pick the band with the sharpest corners.
# Defaults: the PETG tower; e.g. 0.2 nozzle PLA:
#   patower.py OUT --filament PLA --temp 215 --bed 60 --nozzle 0.2 --lh 0.08 --first-lh 0.1 --width 0.22
#              --pa-start 0 --pa-step 0.01 --bands 13 --band-h 3 --flow 94 --retract 0.5 --rspeed 35 --fan 255
import argparse, math

ap = argparse.ArgumentParser()
ap.add_argument("out", nargs="?", default="PETG_PA_tower_235C_0-0.10.gcode")
ap.add_argument("--temp", type=float, default=235); ap.add_argument("--bed", type=float, default=80)
ap.add_argument("--filament", default="PETG"); ap.add_argument("--nozzle", type=float, default=0.4)
ap.add_argument("--pa-start", type=float, default=0.0); ap.add_argument("--pa-step", type=float, default=0.01)
ap.add_argument("--bands", type=int, default=11); ap.add_argument("--band-h", type=float, default=4.0)
ap.add_argument("--lh", type=float, default=0.2); ap.add_argument("--first-lh", type=float, default=0.25)
ap.add_argument("--width", type=float, default=0.45); ap.add_argument("--size", type=float, default=40.0)
ap.add_argument("--speed", type=float, default=100, help="wall speed, mm/s")
ap.add_argument("--accel", type=float, default=500); ap.add_argument("--scv", type=float, default=1)
ap.add_argument("--flow", type=float, default=100, help="percent, baked into E")
ap.add_argument("--retract", type=float, default=0.6); ap.add_argument("--rspeed", type=float, default=30)
ap.add_argument("--fan", type=int, default=102)
a = ap.parse_args()
TEMP, BED = a.temp, a.bed
PA_VALUES = [round(a.pa_start + a.pa_step * i, 4) for i in range(a.bands)]
SEG_H = a.band_h
LH, FIRST_LH, W = a.lh, a.first_lh, a.width
FIL_A = math.pi * (1.75 / 2) ** 2 / (a.flow / 100)       # flow baked into the E amounts
CX, CY, SIZE = 150.0, 150.0, a.size
WALL_F, FIRST_F, TRAVEL_F = a.speed * 60, 25 * 60, 200 * 60
OUT = a.out

out, pos = [], [0.0, 0.0]
g = out.append

def ext(x, y, h, f):
    d = math.hypot(x - pos[0], y - pos[1])
    g(f"G1 X{x:.3f} Y{y:.3f} E{d * W * h / FIL_A:.5f} F{f}")
    pos[0], pos[1] = x, y

def square(size, z, h, f, start_travel):
    half = size / 2
    pts = [(CX - half, CY - half), (CX + half, CY - half), (CX + half, CY + half),
           (CX - half, CY + half), (CX - half, CY - half)]
    if start_travel:
        g("G10"); g(f"G1 Z{z + 0.4:.3f} F1200")
        g(f"G0 X{pts[0][0]:.3f} Y{pts[0][1]:.3f} F{TRAVEL_F}")
        g(f"G1 Z{z:.3f} F1200"); g("G11")
    else:
        g(f"G1 X{pts[0][0]:.3f} Y{pts[0][1]:.3f} F{TRAVEL_F}")
    pos[0], pos[1] = pts[0]
    for p in pts[1:]:
        ext(p[0], p[1], h, f)

total_h = SEG_H * len(PA_VALUES)
g(f"; {a.filament} pressure advance tower (tools/patower.py): {SIZE:g} mm two-wall square, {a.speed:g} mm/s, accel {a.accel:g}, "
  f"SCV {a.scv:g}, {LH:g} mm layers x {W:g} mm lines, flow {a.flow:g}%, {TEMP:g}C")
g(f"; PA per {SEG_H:g} mm band, bottom to top: " + ", ".join(f"{v:g} (Z {i * SEG_H:g}-{(i + 1) * SEG_H:g})" for i, v in enumerate(PA_VALUES)))
r = SIZE / 2 + 2
g(f"EXCLUDE_OBJECT_DEFINE NAME=pa_tower CENTER=150,150 POLYGON=[[{150 - r:g},{150 - r:g}],[{150 + r:g},{150 - r:g}],[{150 + r:g},{150 + r:g}],[{150 - r:g},{150 + r:g}]]")
g(f"PRINT_START EXTRUDER={TEMP:g} BED={BED:g} FILAMENT={a.filament} NOZZLE={a.nozzle:g}")
g(f"SET_RETRACTION RETRACT_LENGTH={a.retract:g} RETRACT_SPEED={a.rspeed:g} UNRETRACT_SPEED=30")
g(f"SET_VELOCITY_LIMIT ACCEL={a.accel:g} SQUARE_CORNER_VELOCITY={a.scv:g}")
g("G90"); g("M83"); g(f"M106 S{a.fan}")
g("EXCLUDE_OBJECT_START NAME=pa_tower")

z, layer, cur = FIRST_LH, 0, None
while z <= total_h + 1e-6:
    seg = min(int((z - 1e-6) // SEG_H), len(PA_VALUES) - 1)
    pa = PA_VALUES[seg]
    if pa != cur:
        g(f"; ---- band {seg + 1}: PA {pa} from Z={z:.2f}")
        g(f"SET_PRESSURE_ADVANCE ADVANCE={pa:g}")
        g(f"M117 PA {pa:g} (band {seg + 1}/{len(PA_VALUES)}, Z {seg * SEG_H:g}-{(seg + 1) * SEG_H:g})")
        cur = pa
    h = FIRST_LH if layer == 0 else LH
    f = FIRST_F if layer == 0 else WALL_F
    g(f";LAYER:{layer} Z:{z:.2f}")
    g(f"G1 Z{z:.3f} F1200")
    square(SIZE - 2 * W, z, h, f, start_travel=True)   # inner wall first
    square(SIZE, z, h, f, start_travel=False)          # outer wall, short move out
    layer += 1
    z = round(z + LH, 3)

g("EXCLUDE_OBJECT_END NAME=pa_tower")
g("G10"); g("M107")
g("SET_PRESSURE_ADVANCE ADVANCE=0")
g("SET_VELOCITY_LIMIT SQUARE_CORNER_VELOCITY=5")
g("PRINT_END")
open(OUT, "w").write("\n".join(out) + "\n")
print("layers", layer, "->", OUT)
