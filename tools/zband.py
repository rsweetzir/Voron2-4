#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""First-layer Z band: one layer, --length x --band mm, the nozzle rising from left to right.

Z is set by PRINT_START's raw nozzle tap (TAP_ADJUST=0: no tap_z_adjust) at the bed centre, after it wipes
the nozzle on the brush at tap temperature (needs z_method "tap"; since 2026-12-06 the print start taps after the
mesh and wipes again at print temperature before the purge, so no cool-down after the purge).
The band starts at tap + --first-lh and rises by --rise (default: half the nozzle = the max layer) to
the right end. The plastic stays sized for one --first-lh x --width first-layer line the whole way,
so left of the right gap the line is squashed, right of it the line is round and stops sticking.
The band is printed as short lines across it (Y), left to right, so the left part is always done
first: cancel whenever the line has clearly stopped sticking.

Read it: notches below the band every --mark-every mm (long ones every 50 mm), printed as part of the band's
zigzag (two lines run out past the edge); one notch ABOVE the band
marks where a normal print's first layer sits now (--frame: a normal print's Z0 above the raw tap).
Gap above the tap at x mm from the left end = first_lh + rise * x / length.

usage: zband.py OUT.gcode --nozzle 0.8 --temp 250 --bed 105 --filament ASA [--first-lh 0.4 ...]
"""
import argparse, math

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--nozzle", type=float, default=0.8)
ap.add_argument("--first-lh", type=float, help="nominal first layer (default nozzle/2)")
ap.add_argument("--rise", type=float, help="Z rise over the band (default nozzle/2, the max layer)")
ap.add_argument("--width", type=float, help="line width (default 1.125 x nozzle)")
ap.add_argument("--length", type=float, default=200); ap.add_argument("--band", type=float, default=5)
ap.add_argument("--y", type=float, default=100, help="band's lower edge (away from the tap at Y150)")
ap.add_argument("--speed", type=float, default=20); ap.add_argument("--flow", type=float, default=100)
ap.add_argument("--temp", type=float, default=250); ap.add_argument("--bed", type=float, default=105)
ap.add_argument("--filament", default="ASA")
ap.add_argument("--pa", type=float, default=0.05)
ap.add_argument("--retract", type=float, default=1.0); ap.add_argument("--rspeed", type=float, default=40)
ap.add_argument("--uspeed", type=float, default=25)
ap.add_argument("--mark-every", type=float, default=20)
ap.add_argument("--frame", type=float, default=0.035,
                help="a normal print's Z0 above the raw tap: -tap_z_adjust in tap mode (Edmonton -0.035 -> 0.035)")
ap.add_argument("--gap", type=float, help="gap above the raw tap at the left end (default --first-lh)")
ap.add_argument("--flow-end", type=float, help="flow mode: flow (%%) at the right end; starts at --flow, steps every "
                "--flow-step-mm; the gap stays at --gap (rise 0 unless --rise is given)")
ap.add_argument("--flow-step-mm", type=float, default=10)
ap.add_argument("--soak", type=int, help="PRINT_START SOAK= minutes (default: PRINT_START's own)")
a = ap.parse_args()
H = a.first_lh or a.nozzle / 2
RISE = a.rise if a.rise is not None else (0.0 if a.flow_end is not None else a.nozzle / 2)
G0 = a.gap if a.gap is not None else H
W = a.width or round(a.nozzle * 1.125, 3)
FIL_A = math.pi * (1.75 / 2) ** 2
X0 = 150 - a.length / 2; X1 = X0 + a.length
Y0 = a.y; Y1 = a.y + a.band
zat = lambda x: G0 + RISE * (x - X0) / a.length
def flowat(x):
    if a.flow_end is None:
        return a.flow
    steps = round(a.length / a.flow_step_mm)
    k = min(int((x - X0 + 1e-6) / a.flow_step_mm), steps)
    return a.flow + (a.flow_end - a.flow) * k / steps
out, pos, st = [], [0.0, 0.0], {"retracted": True}
g = out.append

def ext(x, y, z):
    if st["retracted"]:
        g("G11"); st["retracted"] = False
    d = math.hypot(x - pos[0], y - pos[1])
    g(f"G1 X{x:.3f} Y{y:.3f} Z{z:.4f} E{d * W * H * flowat(x) / 100 / FIL_A:.5f} F{a.speed * 60:.0f}")
    pos[0], pos[1] = x, y

def travel(x, y, z):
    if not st["retracted"]:
        g("G10"); st["retracted"] = True
    g(f"G1 Z{z + 0.4:.3f} F1200"); g(f"G0 X{x:.3f} Y{y:.3f} F12000"); g(f"G1 Z{z:.4f} F1200")
    pos[0], pos[1] = x, y

g(f"; First-layer Z band (tools/zband.py): {a.length:g} x {a.band:g} mm at Y{Y0:g}-{Y1:g}, raw tap Z0 (PRINT_START TAP_ADJUST=0),")
g(f"; gap above the tap {G0:g} -> {G0 + RISE:g} mm left to right ({RISE / a.length * 10:.3f} mm per 10 mm),")
if a.flow_end is not None:
    g(f"; FLOW band: flow {a.flow:g}% -> {a.flow_end:g}% left to right, a step every {a.flow_step_mm:g} mm; notch above = 100%")
g(f"; plastic for {H:g} x {W:g} mm lines, {a.speed:g} mm/s ({H * W * a.speed:.1f} mm3/s at 100%), flow {a.flow:g}%, {a.temp:g}C, bed {a.bed:g}")
g(f"; notches below every {a.mark_every:g} mm (long every 50); notch above = " + ("100% flow" if a.flow_end is not None else f"current first layer (tap + {H + a.frame:g})"))
g(f"EXCLUDE_OBJECT_DEFINE NAME=z_band CENTER=150,{(Y0 + Y1) / 2:g} POLYGON=[[{X0 - 1:.1f},{Y0 - 7:.1f}],"
  f"[{X1 + 1:.1f},{Y0 - 7:.1f}],[{X1 + 1:.1f},{Y1 + 5:.1f}],[{X0 - 1:.1f},{Y1 + 5:.1f}]]")
soak = f" SOAK={a.soak}" if a.soak is not None else ""
g(f"PRINT_START EXTRUDER={a.temp:g} BED={a.bed:g} FILAMENT={a.filament} NOZZLE={a.nozzle:g} TAP_ADJUST=0{soak}")
g(f"SET_RETRACTION RETRACT_LENGTH={a.retract:g} RETRACT_SPEED={a.rspeed:g} UNRETRACT_SPEED={a.uspeed:g}")
g("G90"); g("M83"); g("M107")
g(f"SET_PRESSURE_ADVANCE ADVANCE={a.pa:g}"); g("SET_VELOCITY_LIMIT ACCEL=1500 SQUARE_CORNER_VELOCITY=5")
g("EXCLUDE_OBJECT_START NAME=z_band")
g(";LAYER_CHANGE"); g(f";Z:{H:.3f}")
# the band: lines across it (Y), stepping right by W; Z follows X
n = int(a.length / W)
travel(X0, Y0, zat(X0))
marks = [X0 + k * a.mark_every for k in range(int(a.length / a.mark_every) + 1)]
if a.flow_end is not None:
    cur = X0 + (100 - a.flow) / (a.flow_end - a.flow) * a.length if min(a.flow, a.flow_end) <= 100 <= max(a.flow, a.flow_end) else None
else:
    cur = X0 + (H + a.frame - G0) / RISE * a.length if RISE and 0 <= H + a.frame - G0 <= RISE else None
# Notches are part of the band's loop (owner, 2026-12-06: separate ticks printed thin, joined by
# travel strings): at a mark, the line heading to the front edge (odd lines) runs on past it, the
# step right happens out there and the next line comes back from it -> a 2-line notch.
def nearest(xm, parity):
    best = min((i for i in range(n + 1) if i % 2 == parity), key=lambda i: abs(min(X0 + i * W, X1) - xm))
    return best
ext_to = {}
for m in marks:
    long = abs(((m - X0) / 50) - round((m - X0) / 50)) < 1e-6
    ext_to[nearest(m, 1)] = Y0 - (6.0 if long else 3.0)     # odd lines end at the front edge (Y0)
if cur is not None:
    ext_to[nearest(cur, 0)] = Y1 + 3.0                       # even lines end at the back edge (Y1)
for i in range(n + 1):
    x = min(X0 + i * W, X1)
    if i:
        ext(x, pos[1], zat(x))                       # step right along the edge (or out at a notch)
    ext(x, ext_to.get(i, Y1 if i % 2 == 0 else Y0), zat(x))   # across the band (and out, at a notch)
    if i % 20 == 0:
        g(f"M117 Z band: tap + {zat(x):.3f} mm ({x - X0:.0f} mm)")
g("G10"); g("EXCLUDE_OBJECT_END NAME=z_band")
g("SET_PRESSURE_ADVANCE ADVANCE=0"); g("SET_VELOCITY_LIMIT ACCEL=3000 SQUARE_CORNER_VELOCITY=5")
g("PRINT_END")
open(a.out, "w").write("\n".join(out) + "\n")
print(f"{a.out}: {n + 1} lines, tap + {G0:g} -> {G0 + RISE:g} mm, flow {a.flow:g} -> {a.flow_end if a.flow_end is not None else a.flow:g}% over {a.length:g} mm, "
      f"notch above at {'%.0f mm' % (cur - X0) if cur is not None else 'off the band'}")
