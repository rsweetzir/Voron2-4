#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""Pressure advance pattern test: nested chevrons printed flat, one chevron per PA value.

Each chevron is a "<" of --lines parallel lines (arms --arm mm at +-45 deg, so a 90 deg tip), printed at --speed
with --accel; the chevrons are nested --pitch mm apart along X, PA rising left to right. Look at the tips:
  too little PA: the tip bulges / rounds outward, the line is thin just after it
  too much PA:   the tip has a gap or notch, the line is thin just before it
  right:         a sharp, even tip, the same width as the arms.
Every --mark-every chevron gets a short tick at the end of its upper arm, starting with the first (PA --start).
Layer 1 is slow at --base-pa so all chevrons stick the same; layers 2.. are the test.

usage: papattern.py OUT.gcode [--start 0 --step 0.005 --count 17 --speed 100 --accel 3000 ...]
"""
import argparse, math

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--start", type=float, default=0.0); ap.add_argument("--step", type=float, default=0.005)
ap.add_argument("--count", type=int, default=17)
ap.add_argument("--speed", type=float, default=100); ap.add_argument("--accel", type=float, default=3000)
ap.add_argument("--scv", type=float, default=5); ap.add_argument("--first-speed", type=float, default=20)
ap.add_argument("--arm", type=float, default=20.0); ap.add_argument("--pitch", type=float, default=2.5)
ap.add_argument("--lines", type=int, default=3); ap.add_argument("--layers", type=int, default=4)
ap.add_argument("--lh", type=float, default=0.08); ap.add_argument("--first-lh", type=float, default=0.1)
ap.add_argument("--width", type=float, default=0.22); ap.add_argument("--flow", type=float, default=100)
ap.add_argument("--temp", type=float, default=215); ap.add_argument("--bed", type=float, default=60)
ap.add_argument("--nozzle", type=float, default=0.2); ap.add_argument("--filament", default="PLA")
ap.add_argument("--base-pa", type=float, default=0.04)
ap.add_argument("--cy", type=float, default=150.0, help="Y of the chevron tips (move it to keep clear of other tests on the bed)")
ap.add_argument("--retract", type=float, default=0.5); ap.add_argument("--rspeed", type=float, default=35)
ap.add_argument("--fan", type=int, default=255); ap.add_argument("--mark-every", type=int, default=4)
a = ap.parse_args()

FIL_A = math.pi * (1.75 / 2) ** 2
W = a.width
pas = [round(a.start + a.step * i, 4) for i in range(a.count)]
s45 = math.sqrt(0.5)
span = a.arm * s45                                   # chevron height above/below the tip, and depth in X
dx_line = W / s45                                    # X shift between parallel lines -> W apart at 45 deg
total_w = span + (a.count - 1) * a.pitch + (a.lines - 1) * dx_line
X0 = 150 - total_w / 2                               # left ends of the first chevron's arms
CY = a.cy
out, pos, st = [], [0.0, 0.0], {"retracted": False}
g = out.append

def ext(x, y, h, f):
    if st["retracted"]:
        g("G11"); st["retracted"] = False
    d = math.hypot(x - pos[0], y - pos[1])
    g(f"G1 X{x:.3f} Y{y:.3f} E{d * W * h * a.flow / 100 / FIL_A:.5f} F{f * 60:.0f}")
    pos[0], pos[1] = x, y

def travel(x, y, z):
    if math.hypot(x - pos[0], y - pos[1]) > 1.0:
        if not st["retracted"]:
            g("G10"); st["retracted"] = True
        g(f"G1 Z{z + 0.2:.3f} F1200"); g(f"G0 X{x:.3f} Y{y:.3f} F12000"); g(f"G1 Z{z:.3f} F1200")
    else:
        g(f"G0 X{x:.3f} Y{y:.3f} F12000")
    pos[0], pos[1] = x, y

def chevron(i, z, h, f):
    """Chevron i: arms from (x0, CY +- span) to the tip (x0 + span, CY); `lines` parallel lines, snaking."""
    x0 = X0 + i * a.pitch
    for k in range(a.lines):
        xs = x0 + k * dx_line
        top, tip, bot = (xs, CY + span), (xs + span, CY), (xs, CY - span)
        path = [top, tip, bot] if k % 2 == 0 else [bot, tip, top]
        travel(*path[0], z)
        for p in path[1:]:
            ext(*p, h, f)
    if i % a.mark_every == 0:                        # tick: short line left from the upper arm's end
        travel(x0, CY + span + 1.0, z)
        ext(x0 - 3.0, CY + span + 1.0, h, f)

g(f"; Pressure advance pattern (tools/papattern.py): {a.count} nested chevrons, PA {pas[0]:g} -> {pas[-1]:g} "
  f"(step {a.step:g}) left to right, {a.speed:g} mm/s, accel {a.accel:g}, SCV {a.scv:g}, {a.lines} lines x {W:g} mm, "
  f"{a.layers} layers ({a.first_lh:g} + {a.lh:g}), flow {a.flow:g}%, {a.temp:g}C")
g("; ticks (short line above the upper arm's end) on chevrons: " +
  ", ".join(f"#{i + 1} = PA {pas[i]:g}" for i in range(0, a.count, a.mark_every)))
x1 = X0 + total_w + 1; y0, y1 = CY - span - 1, CY + span + 2
g(f"EXCLUDE_OBJECT_DEFINE NAME=pa_pattern CENTER=150,{CY:g} POLYGON=[[{X0 - 4:.1f},{y0:.1f}],[{x1:.1f},{y0:.1f}],"
  f"[{x1:.1f},{y1:.1f}],[{X0 - 4:.1f},{y1:.1f}]]")
g(f"PRINT_START EXTRUDER={a.temp:g} BED={a.bed:g} FILAMENT={a.filament} NOZZLE={a.nozzle:g}")
g(f"SET_RETRACTION RETRACT_LENGTH={a.retract:g} RETRACT_SPEED={a.rspeed:g} UNRETRACT_SPEED=30")
g("G90"); g("M83"); g("M107")
g("EXCLUDE_OBJECT_START NAME=pa_pattern")
z = a.first_lh
for layer in range(a.layers):
    h = a.first_lh if layer == 0 else a.lh
    g(f";LAYER_CHANGE"); g(f";Z:{z:.3f}")
    if layer == 0:
        g(f"SET_VELOCITY_LIMIT ACCEL=1500 SQUARE_CORNER_VELOCITY=5"); g(f"SET_PRESSURE_ADVANCE ADVANCE={a.base_pa:g}")
        g("M117 PA pattern: base layer")
    elif layer == 1:
        g(f"M106 S{a.fan}"); g(f"SET_VELOCITY_LIMIT ACCEL={a.accel:g} SQUARE_CORNER_VELOCITY={a.scv:g}")
    for i, pa in enumerate(pas):
        if layer > 0:
            g(f"SET_PRESSURE_ADVANCE ADVANCE={pa:g}")
            g(f"M117 PA {pa:g} (chevron {i + 1}/{a.count}, layer {layer + 1}/{a.layers})")
        chevron(i, z, h, a.first_speed if layer == 0 else a.speed)
    z = round(z + a.lh, 4)
g("G10"); g("EXCLUDE_OBJECT_END NAME=pa_pattern")
g("M107"); g("SET_PRESSURE_ADVANCE ADVANCE=0"); g("SET_VELOCITY_LIMIT ACCEL=3000 SQUARE_CORNER_VELOCITY=5")
g("PRINT_END")
open(a.out, "w").write("\n".join(out) + "\n")
print(f"{a.out}: {a.count} chevrons, {total_w:.1f} x {2 * span:.1f} mm")
