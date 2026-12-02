#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""Overhang speed test: one small tower, the overhang speed changes per band.

Model (generated): a CORE x CORE mm column on a 1 mm base; BANDS bands of SPACER mm of plain column
followed by FIN mm of overhang fins, one fin per side, 6 mm wide, whose underside rises from the column
face at the given angles from vertical (default 40/50/60/70 deg: front/right/back/left).
It is sliced with the given Orca presets (repo + system), then every ';TYPE:Overhang wall' and ';TYPE:Bridge'
extrusion in band k gets feed rate SPEEDS[k] (mm/s); a BRIDGE mm span (deck at each band top) stands beside it: one print compares overhang speeds with everything else equal.
The file sets the KAMP purge flow for itself (small nozzles) and labels each band in the console.

usage: overhang_test.py OUT.gcode [--speeds 5,10,15,20,25] [--angles 40,50,60,70]
       [--printer "Voron 2.4 300 0.2 Slicer Retraction"] [--process "Voron 0.08mm PLA 0.2"]
       [--filament "Voron PLA Panchroma Matte White"] [--kamp-flow 3] [--brim 5]
Needs the calsuite venv (manifold3d, numpy) and ~/voron-gcodes/bin/slice_presets.py.
"""
import argparse, math, os, re, shutil, struct, subprocess, sys
import manifold3d as mf, numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--speeds", default="5,10,15,20,25")
ap.add_argument("--angles", default="40,50,60,70")
ap.add_argument("--core", type=float, default=10.0)
ap.add_argument("--fin", type=float, default=4.0, help="fin height per band, mm")
ap.add_argument("--spacer", type=float, default=1.0)
ap.add_argument("--width", type=float, default=6.0, help="fin width along the face")
ap.add_argument("--no-fins", action="store_true", help="bridges only: no column, no fins; only Bridge lines get the band speed")
ap.add_argument("--bridge", type=float, default=10.0, help="bridge span per band, mm (0 = none)")
ap.add_argument("--deck", type=float, default=0.8, help="bridge deck thickness, mm")
ap.add_argument("--printer", default="Voron 2.4 300 0.2 Slicer Retraction")
ap.add_argument("--process", default="Voron 0.08mm PLA 0.2")
ap.add_argument("--filament", default="Voron PLA Panchroma Matte White")
ap.add_argument("--kamp-flow", type=float, default=3.0)
ap.add_argument("--brim", type=float, default=5.0)
a = ap.parse_args()
speeds = [float(s) for s in a.speeds.split(",")]
angles = [float(s) for s in a.angles.split(",")]
WORK = os.path.expanduser("~/.cache/overhang_test"); shutil.rmtree(WORK, ignore_errors=True); os.makedirs(WORK)

# ---- model
C, B = a.core, 1.0
band_h = a.spacer + a.fin
H = B + band_h * len(speeds)
solid = mf.Manifold() if a.no_fins else mf.Manifold.cube([C, C, H]).translate([-C / 2, -C / 2, 0])
def fin(angle, z0):
    """Fin on the +X face: underside from (x=C/2, z0) rising outward at `angle` from vertical, flat top."""
    d = a.fin * math.tan(math.radians(angle))
    w = a.width
    # cross-section in XZ: triangle (C/2, z0) -> (C/2 + d, z0 + fin) -> (C/2, z0 + fin), extruded along Y
    pts = [(C / 2 - 0.01, z0), (C / 2 + d, z0 + a.fin), (C / 2 - 0.01, z0 + a.fin)]
    poly = mf.CrossSection([pts])
    body = mf.Manifold.extrude(poly, w)                    # XY polygon extruded along Z -> rotate into place
    body = body.rotate([90, 0, 0]).translate([0, w / 2, 0])
    return body
for k in (range(len(speeds)) if not a.no_fins else []):
    z0 = B + k * band_h + a.spacer
    for side, ang in enumerate(angles[:4]):
        solid = solid + fin(ang, z0).rotate([0, 0, [270, 0, 90, 180][side]])   # front, right, back, left
if a.bridge:
    # Bridge per band, beside the column (behind the back fin): two 3 x 6 mm pillars `bridge` mm apart, full
    # height, and at the top of every band a deck spanning the gap over air (owner 2026-12-02: the 10 mm span
    # failed on the temp tower). The deck's bottom layer is a Bridge in Orca; it gets the band's speed too.
    back = 0.0 if a.no_fins else C / 2 + a.fin * math.tan(math.radians(max(angles[2], 1))) + 5.0   # clear of the back fin
    pw, pd = 3.0, 6.0
    for sx in (-1, 1):
        x0 = sx * (a.bridge / 2 + pw / 2) - pw / 2
        solid = solid + mf.Manifold.cube([pw, pd, H]).translate([x0, back, 0])
    for k in range(len(speeds)):
        ztop = B + (k + 1) * band_h
        solid = solid + mf.Manifold.cube([a.bridge + 0.02, pd, a.deck]).translate([-a.bridge / 2 - 0.01, back, ztop - a.deck])
mesh = solid.to_mesh(); v, f = np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts)
lo, hi = v.min(0), v.max(0); v = v + [150 - (lo[0] + hi[0]) / 2, 150 - (lo[1] + hi[1]) / 2, -lo[2]]
with open(f"{WORK}/overhang_test.stl", "wb") as o:
    o.write(b"\0" * 80 + struct.pack("<I", len(f)))
    for t in v[f]:
        n = np.cross(t[1] - t[0], t[2] - t[0]); l = np.linalg.norm(n); n = n / l if l else n
        o.write(struct.pack("<12fH", *n, *t[0], *t[1], *t[2], 0))
print(f"model {hi[0]-lo[0]:.1f} x {hi[1]-lo[1]:.1f} x {hi[2]-lo[2]:.1f} mm, {len(f)} triangles")

# ---- slice (overhang speeds set high so Orca does not slow them itself; the post-process sets them)
cmd = [os.path.expanduser("~/.venvs/calsuite/bin/python3"), os.path.expanduser("~/voron-gcodes/bin/slice_presets.py"),
       WORK, f"{WORK}/overhang_test.stl", a.printer, a.process, a.filament,
       "--set=enable_overhang_speed=1", "--set=overhang_1_4_speed=40", "--set=overhang_2_4_speed=40",
       "--set=overhang_3_4_speed=40", "--set=overhang_4_4_speed=40", "--set=enable_support=0",
       f"--set=brim_type={'outer_only' if a.brim else 'no_brim'}", f"--set=brim_width={a.brim:g}", "--set=brim_object_gap=0.1",
       "--fset=slow_down_layer_time=3"]
r = subprocess.run(cmd, capture_output=True, text=True)
if r.returncode: sys.exit(r.stdout[-1500:] + r.stderr[-1500:])
src = open(f"{WORK}/out/plate_1.gcode").read().splitlines()

# ---- post-process: overhang wall feed rate per band
out, z, typ, changed = [], 0.0, "", [0] * len(speeds)
band_of = lambda zz: min(max(int((zz - B - 1e-6) // band_h), 0), len(speeds) - 1)
cur_band = None
for l in src:
    if l.startswith(";Z:"):
        z = float(l[3:]); b = band_of(z)
        if z > B and b != cur_band:
            cur_band = b
            out.append(l); out.append(f"M117 {'Bridge' if a.no_fins else 'Overhang'} band {b + 1}: {speeds[b]:g} mm/s")
            out.append(f"RESPOND MSG=\"{'Bridge' if a.no_fins else 'Overhang'} band {b + 1}/{len(speeds)}: {'bridge' if a.no_fins else 'overhang walls and bridge'} at {speeds[b]:g} mm/s (Z {z:.2f})\"")
            continue
    if l.startswith(";TYPE:"):
        typ = l[6:].strip()
    if typ.lower() in (("bridge",) if a.no_fins else ("overhang wall", "bridge")) and z > B and l.startswith("G1 ") and " E" in l and (" X" in l or " Y" in l):
        b = band_of(z); fr = f"F{speeds[b] * 60:.0f}"
        l = re.sub(r"F[\d.]+", fr, l) if "F" in l else l + " " + fr
        changed[b] += 1
    if l.startswith("PRINT_START") and a.kamp_flow:
        out.append(f"SET_GCODE_VARIABLE MACRO=_KAMP_Settings VARIABLE=flow_rate VALUE={a.kamp_flow:g}   ; small nozzle purge")
    out.append(l)
    if l.startswith("PRINT_END") and a.kamp_flow:
        out.append("SET_GCODE_VARIABLE MACRO=_KAMP_Settings VARIABLE=flow_rate VALUE=12   ; back to the default purge")
what = (f"{a.bridge:g} mm bridge only (two pillars, a deck at each band top)" if a.no_fins else
        f"overhang fins {a.angles} deg from vertical (front/right/back/left)" + (f" + {a.bridge:g} mm bridge" if a.bridge else ""))
hdr = (f"; Speed test (tools/overhang_test.py): {len(speeds)} bands, {what}; "
       f"{'bridge' if a.no_fins else 'overhang walls and bridge'} at {a.speeds} mm/s bottom to top; band k from Z "
       f"{B + a.spacer:g}+{band_h:g}*(k-1), fins {a.fin:g} mm tall")
open(a.out, "w").write(hdr + "\n" + "\n".join(out) + "\n")
t = next((l for l in src if "estimated printing time (normal mode)" in l), "").split("=")[-1].strip()
print(f"{a.out}: {'bridge' if a.no_fins else 'overhang/bridge'} moves set per band {changed}; Orca estimate {t}")
