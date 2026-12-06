#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""First-layer Z band: one layer, --length x --band mm, the nozzle rising from left to right.

Z is set by a raw nozzle tap (no tap_z_adjust) at the bed centre right before the band, at --tap-temp.
The band starts at tap + --first-lh and rises by --rise (default: half the nozzle = the max layer) to
the right end. The plastic stays sized for one --first-lh x --width first-layer line the whole way,
so left of the right gap the line is squashed, right of it the line is round and stops sticking.
The band is printed as short lines across it (Y), left to right, so the left part is always done
first: cancel whenever the line has clearly stopped sticking.

Read it: ticks below the band every --mark-every mm (long ticks every 50 mm); one tick ABOVE the band
marks where a normal print's first layer sits now (--frame: contactless Z0 above the tap, measured).
Gap above the tap at x mm from the left end = first_lh + rise * x / length.
The console shows the tap ("probe at 150,150 is z=..."): that is where contactless Z0 sat versus
the tap at print-start conditions (positive = the tap is that much lower).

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
ap.add_argument("--tap-temp", type=float, default=180); ap.add_argument("--filament", default="ASA")
ap.add_argument("--pa", type=float, default=0.05)
ap.add_argument("--retract", type=float, default=1.0); ap.add_argument("--rspeed", type=float, default=40)
ap.add_argument("--uspeed", type=float, default=25)
ap.add_argument("--mark-every", type=float, default=20)
ap.add_argument("--frame", type=float, default=0.10,
                help="contactless Z0 above the tap now (0.8 nozzle: 0.105 - 0.19 babystep -> ~0.10)")
ap.add_argument("--soak", type=int, help="PRINT_START SOAK= minutes (default: PRINT_START's own)")
a = ap.parse_args()
H = a.first_lh or a.nozzle / 2
RISE = a.rise if a.rise is not None else a.nozzle / 2
W = a.width or round(a.nozzle * 1.125, 3)
FIL_A = math.pi * (1.75 / 2) ** 2
X0 = 150 - a.length / 2; X1 = X0 + a.length
Y0 = a.y; Y1 = a.y + a.band
zat = lambda x: H + RISE * (x - X0) / a.length
out, pos, st = [], [0.0, 0.0], {"retracted": True}
g = out.append

def ext(x, y, z):
    if st["retracted"]:
        g("G11"); st["retracted"] = False
    d = math.hypot(x - pos[0], y - pos[1])
    g(f"G1 X{x:.3f} Y{y:.3f} Z{z:.4f} E{d * W * H * a.flow / 100 / FIL_A:.5f} F{a.speed * 60:.0f}")
    pos[0], pos[1] = x, y

def travel(x, y, z):
    if not st["retracted"]:
        g("G10"); st["retracted"] = True
    g(f"G1 Z{z + 0.4:.3f} F1200"); g(f"G0 X{x:.3f} Y{y:.3f} F12000"); g(f"G1 Z{z:.4f} F1200")
    pos[0], pos[1] = x, y

def tick(x, y_from, y_to):
    z = H + a.frame                                  # ticks at today's first-layer height, so they all stick
    travel(x, y_from, z); ext(x, y_to, z)

g(f"; First-layer Z band (tools/zband.py): {a.length:g} x {a.band:g} mm at Y{Y0:g}-{Y1:g}, raw tap Z0 at {a.tap_temp:g}C,")
g(f"; gap above the tap {H:g} -> {H + RISE:g} mm left to right ({RISE / a.length * 10:.3f} mm per 10 mm),")
g(f"; plastic fixed for {H:g} x {W:g} mm lines, {a.speed:g} mm/s ({H * W * a.speed:.1f} mm3/s), flow {a.flow:g}%, {a.temp:g}C, bed {a.bed:g}")
g(f"; ticks below every {a.mark_every:g} mm (long every 50); tick above = current first layer (tap + {H + a.frame:g})")
g(f"EXCLUDE_OBJECT_DEFINE NAME=z_band CENTER=150,{(Y0 + Y1) / 2:g} POLYGON=[[{X0 - 1:.1f},{Y0 - 7:.1f}],"
  f"[{X1 + 1:.1f},{Y0 - 7:.1f}],[{X1 + 1:.1f},{Y1 + 5:.1f}],[{X0 - 1:.1f},{Y1 + 5:.1f}]]")
soak = f" SOAK={a.soak}" if a.soak is not None else ""
g(f"PRINT_START EXTRUDER={a.temp:g} BED={a.bed:g} FILAMENT={a.filament} NOZZLE={a.nozzle:g}{soak}")
g(f"SET_RETRACTION RETRACT_LENGTH={a.retract:g} RETRACT_SPEED={a.rspeed:g} UNRETRACT_SPEED={a.uspeed:g}")
g("G90"); g("M83"); g("M107")
g("; raw tap at the bed centre: Z0 = nozzle contact (PRINT_END / CANCEL_PRINT set tap_adjust back to 1)")
g("G10")
g(f"M104 S{a.tap_temp:g}"); g("G0 Z10 F600")
g(f"TEMPERATURE_WAIT SENSOR=extruder MAXIMUM={a.tap_temp + 1:g}")
g("CLEAN_NOZZLE SKEW=1                       ; ooze off the tip before the tap (brush printers)")
g("G0 X150 Y150 F12000")
g("M117 Z band: tapping")
g("SET_GCODE_VARIABLE MACRO=_EDDY VARIABLE=tap_adjust VALUE=0")
g("SET_Z_FROM_PROBE METHOD=tap")
g("G0 Z10 F600")
g(f"M109 S{a.temp:g}")
g(f"SET_PRESSURE_ADVANCE ADVANCE={a.pa:g}"); g("SET_VELOCITY_LIMIT ACCEL=1500 SQUARE_CORNER_VELOCITY=5")
g("EXCLUDE_OBJECT_START NAME=z_band")
g(";LAYER_CHANGE"); g(f";Z:{H:.3f}")
# the band: lines across it (Y), stepping right by W; Z follows X
n = int(a.length / W)
travel(X0, Y0, zat(X0))
marks = [X0 + i * a.mark_every for i in range(int(a.length / a.mark_every) + 1)]
for i in range(n + 1):
    x = min(X0 + i * W, X1)
    if i:
        ext(x, pos[1], zat(x))                       # step right along the edge
    ext(x, Y1 if i % 2 == 0 else Y0, zat(x))         # across the band
    if i % 20 == 0:
        g(f"M117 Z band: tap + {zat(x):.3f} mm ({x - X0:.0f} mm)")
# ticks once the band is down (one travel each)
for m in marks:
    long = abs(((m - X0) / 50) - round((m - X0) / 50)) < 1e-6
    tick(m, Y0 - 1.0, Y0 - (6.0 if long else 3.0))
cur = X0 + a.frame / RISE * a.length if 0 <= a.frame <= RISE else None
if cur is not None:
    tick(cur, Y1 + 1.0, Y1 + 4.0)
g("G10"); g("EXCLUDE_OBJECT_END NAME=z_band")
g("SET_PRESSURE_ADVANCE ADVANCE=0"); g("SET_VELOCITY_LIMIT ACCEL=3000 SQUARE_CORNER_VELOCITY=5")
g("PRINT_END")
open(a.out, "w").write("\n".join(out) + "\n")
print(f"{a.out}: {n + 1} lines, tap + {H:g} -> {H + RISE:g} mm over {a.length:g} mm, "
      f"current first layer tick at {'%.0f mm' % (cur - X0) if cur is not None else 'off the band'}")
