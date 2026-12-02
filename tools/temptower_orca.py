#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""Orca's temperature tower at fine layers, standing on a generated 0.2 mm raft (Edmonton).

OrcaSlicer's calib/temperature_tower model (10 mm labelled blocks, 5 C apart) is cut to the
blocks HIGH..LOW and sliced with the OrcaSlicer CLI at LH (e.g. 0.04 mm) using this repo's
Voron presets. Orca cannot put 0.2 mm raft layers under a 0.04 mm model (its raft follows the
model layer height), so the raft is generated here: RAFT_LAYERS x 0.2 mm solid layers covering
the tower footprint plus BUFFER mm on every side, and the sliced tower is lifted onto it. Each
10 mm block gets its temperature (M104) when the nozzle reaches it.

usage: temptower_orca.py OUT.gcode [--high 230] [--low 190] [--lh 0.04] [--buffer 15] [--nozzle 0.4]
       [--raft-lh 0.2] [--raft-w 0.5] [--kamp-flow 0]
       [--raft-layers 3] [--bed 60] [--pa 0.04] [--retract 0.6] [--min-layer 3] [--soak 0]
Needs the calsuite venv (DracoPy, manifold3d, numpy) and /Applications/OrcaSlicer.app.
"""
import argparse, glob, json, math, os, re, shutil, struct, subprocess
import DracoPy, manifold3d, numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--high", type=int, default=230)
ap.add_argument("--low", type=int, default=190)
ap.add_argument("--lh", type=float, default=0.04)
ap.add_argument("--buffer", type=float, default=15.0, help="raft border around the tower, mm")
ap.add_argument("--raft-layers", type=int, default=3)
ap.add_argument("--raft-lh", type=float, default=0.2)
ap.add_argument("--bed", type=int, default=60)
ap.add_argument("--pa", type=float, default=0.04)
ap.add_argument("--retract", type=float, default=0.6)
ap.add_argument("--min-layer", type=float, default=3.0, help="minimum layer time, s")
ap.add_argument("--soak", type=int, default=0, help="PRINT_START SOAK= minutes")
ap.add_argument("--name", default="Panchroma Matte PLA")
ap.add_argument("--nozzle", type=float, default=0.4, help="nozzle diameter (0.2: 0.22 mm lines, slow speeds, low flow)")
ap.add_argument("--raft-w", type=float, default=0.5, help="raft line width")
ap.add_argument("--wipe", type=float, default=0, help="mm: slicer retraction (not firmware) with a wipe of this length (Orca cannot wipe with G10/G11)")
ap.add_argument("--fan", type=int, default=100, help="part fan %% on the tower (raft: half of it)")
ap.add_argument("--kamp-flow", type=float, default=0, help="KAMP purge mm3/s for this print (0 = leave; set back to 12 after)")
a = ap.parse_args()

APP = "/Applications/OrcaSlicer.app"
RES, BIN = f"{APP}/Contents/Resources", f"{APP}/Contents/MacOS/OrcaSlicer"
REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "orca")
WORK = os.path.expanduser("~/.cache/temptower_orca")
MACHINE, MACHINE_PARENT = "Voron 2.4 300 0.4 FW Retraction", "Voron 2.4 300 0.4 nozzle"
CX, CY = 150.0, 150.0
os.makedirs(WORK, exist_ok=True)
# Orca 2.5 CLI resolves the printer's system parent from <datadir>/system (profile bundles, .opc):
# a scratch data dir that links to the app's real one, so the CLI never writes the user's settings
DATADIR = f"{WORK}/datadir"
os.makedirs(DATADIR, exist_ok=True)
_sys = os.path.expanduser("~/Library/Application Support/OrcaSlicer/system")
if not os.path.exists(f"{DATADIR}/system"):
    os.symlink(_sys, f"{DATADIR}/system")

# ---- the model: Orca's tower runs 500C (bottom) .. 155C, 10 mm per 5C block
z0, z1 = (500 - a.high) / 5 * 10, (500 - a.low) / 5 * 10 + 10
m = DracoPy.decode(open(f"{RES}/calib/temperature_tower/temperature_tower.drc", "rb").read())
solid = manifold3d.Manifold(manifold3d.Mesh(vert_properties=np.asarray(m.points, np.float32).reshape(-1, 3),
                                            tri_verts=np.asarray(m.faces, np.uint32).reshape(-1, 3)))
cut = (solid ^ manifold3d.Manifold.cube([400, 400, z1 - z0]).translate([-50, -50, z0])).translate([0, 0, -z0]).to_mesh()
v, f = np.asarray(cut.vert_properties)[:, :3], np.asarray(cut.tri_verts)
with open(f"{WORK}/tower.stl", "wb") as o:
    o.write(b"\0" * 80 + struct.pack("<I", len(f)))
    for p in v[f]:
        o.write(struct.pack("<12fH", 0, 0, 0, *p[0], *p[1], *p[2], 0))
blocks = list(range(a.high, a.low - 1, -5))

# ---- presets from the repo, flattened (the repo printer preset is complete: no system parent needed)
index = {}
for p in glob.glob(f"{REPO}/**/*.json", recursive=True):
    try:
        j = json.load(open(p))
    except ValueError:
        continue
    if isinstance(j, dict) and "name" in j:
        index.setdefault(j["name"], p)
def resolve(n):
    j = json.load(open(index[n]))
    full = resolve(j["inherits"]) if j.get("inherits") and j["inherits"] in index else {}
    full.update(j); return full
mach = resolve(MACHINE)
mach.update(type="machine", inherits="", machine_start_gcode="", machine_end_gcode="",
            layer_change_gcode="", min_layer_height=["0.04"], nozzle_diameter=[f"{a.nozzle:g}"],
            max_layer_height=[f"{a.nozzle * 0.8:g}"])
proc = resolve("Voron 0.20mm PLA")
proc.update(type="process", name="temptower fine", print_settings_id="temptower fine",
            layer_height=f"{a.lh:g}", initial_layer_print_height=f"{a.lh:g}", initial_layer_line_width="0.42",
            initial_layer_speed="40", initial_layer_infill_speed="60", slow_down_layers="0",
            brim_type="no_brim", skirt_loops="0", enable_support="0", raft_layers="0",
            exclude_object="0", enable_arc_fitting="0", seam_slope_type="none",
            outer_wall_speed="60", inner_wall_speed="100", sparse_infill_speed="150",
            internal_solid_infill_speed="100", top_surface_speed="60", gap_infill_speed="60",
            bridge_speed="30", internal_bridge_speed="40", travel_speed="250",
            default_acceleration="3000", outer_wall_acceleration="2000", inner_wall_acceleration="3000",
            travel_acceleration="3000", top_surface_acceleration="2000", reduce_crossing_wall="1")
fil = resolve("Generic PLA template @Voron Voron 2.4 300 0.4 nozzle")
fil.update(type="filament", name="temptower fine", filament_settings_id=["temptower fine"],
           filament_start_gcode=[""], enable_pressure_advance=["0"], filament_flow_ratio=["1"],
           fan_min_speed=[str(a.fan)], fan_max_speed=[str(a.fan)], close_fan_the_first_x_layers=["0"],
           overhang_fan_speed=[str(a.fan)], enable_overhang_bridge_fan=["1"],
           slow_down_layer_time=[f"{a.min_layer:g}"], slow_down_min_speed=["10"],
           filament_max_volumetric_speed=["24"])        # Polymaker: up to 24 mm3/s (0.4 nozzle)
if a.nozzle < 0.4:                                     # small nozzle: narrow lines, slow, low flow
    lw = f"{a.nozzle * 1.1:.2f}"
    proc.update({k: lw for k in ("line_width", "outer_wall_line_width", "inner_wall_line_width",
                 "sparse_infill_line_width", "internal_solid_infill_line_width", "top_surface_line_width",
                 "support_line_width")}, initial_layer_line_width=f"{a.nozzle * 1.25:.2f}",
                outer_wall_speed="25", inner_wall_speed="35", sparse_infill_speed="40",
                internal_solid_infill_speed="35", top_surface_speed="25", gap_infill_speed="15",
                bridge_speed="15", internal_bridge_speed="15", initial_layer_speed="12",
                initial_layer_infill_speed="15", travel_speed="150",
                default_acceleration="1500", outer_wall_acceleration="1000", inner_wall_acceleration="1500",
                top_surface_acceleration="1000", travel_acceleration="2000")
    fil.update(filament_max_volumetric_speed=["2.5"])
if a.wipe:                                             # slicer retraction + wipe (blobs on the tower, 2026-12-02)
    r = f"{a.retract:g}"; w = f"{a.wipe:g}"
    mach.update(use_firmware_retraction="0", retraction_length=[r], retraction_speed=["35"], deretraction_speed=["30"],
                wipe=["1"], wipe_distance=[w], retract_before_wipe=["70%"], retraction_minimum_travel=["1"],
                retract_when_changing_layer=["1"])
    fil.update(filament_retraction_length=[r], filament_retraction_speed=["35"], filament_deretraction_speed=["30"],
               filament_wipe=["1"], filament_wipe_distance=[w], filament_retract_before_wipe=["70%"],
               filament_retraction_minimum_travel=["1"], filament_retract_when_changing_layer=["1"])
    proc.update(wipe_on_loops="1")
for j in (proc, fil):
    j["inherits"] = ""
    j["compatible_printers"] = [MACHINE_PARENT, MACHINE]; j["compatible_printers_condition"] = ""
for n, j in (("machine", mach), ("process", proc), ("filament", fil)):
    json.dump(j, open(f"{WORK}/{n}.json", "w"), indent=1)
shutil.rmtree(f"{WORK}/out", ignore_errors=True)
r = subprocess.run([BIN, "--datadir", DATADIR, "--load-settings", "machine.json;process.json", "--load-filaments", "filament.json",
                    "--arrange", "0", "--orient", "0", "--slice", "0", "--outputdir", "out", "tower.stl"],
                   cwd=WORK, capture_output=True, text=True)
if r.returncode != 0:
    raise SystemExit(f"OrcaSlicer CLI failed ({r.returncode}):\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
sliced = open(f"{WORK}/out/plate_1.gcode").read().splitlines()

# ---- the tower body: drop Orca's temperatures/fan-off-at-end, find its XY extent
NUM = r"(-?\d*\.?\d+)"
body, xs, ys = [], [], []
start = next(i for i, l in enumerate(sliced) if l.startswith(";LAYER_CHANGE"))
end = next((i for i, l in enumerate(sliced) if l.startswith("; EXECUTABLE_BLOCK_END")), len(sliced))
for l in sliced[start:end]:
    c = l.split(";")[0].strip()
    if c.startswith(("M104", "M109", "M140", "M190", "M106 P", "M73", "G21", "G90", "M83", "G92 E0")) and c:
        continue
    if c.startswith(("G1", "G0")) and "E" in c:
        mx, my = re.search(r"X" + NUM, c), re.search(r"Y" + NUM, c)
        if mx: xs.append(float(mx.group(1)))
        if my: ys.append(float(my.group(1)))
    body.append(l)
bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
dx, dy = CX - (bx0 + bx1) / 2, CY - (by0 + by1) / 2
raft_top = a.raft_layers * a.raft_lh
rx0, rx1 = bx0 + dx - a.buffer, bx1 + dx + a.buffer
ry0, ry1 = by0 + dy - a.buffer, by1 + dy + a.buffer

def shift(l):
    c, sep, cmt = l.partition(";")
    if not c.strip().startswith(("G0", "G1")):
        return l
    c = re.sub(r"X" + NUM, lambda mm: f"X{float(mm.group(1)) + dx:.3f}", c)
    c = re.sub(r"Y" + NUM, lambda mm: f"Y{float(mm.group(1)) + dy:.3f}", c)
    c = re.sub(r"Z" + NUM, lambda mm: f"Z{float(mm.group(1)) + raft_top:.3f}", c)
    return c + (sep + cmt if sep else "")

# ---- output
out, est = [], {"t": 0.0, "e": 0.0}
g = out.append
FIL_A = math.pi * 0.875 ** 2
g(f"; {a.name}: OrcaSlicer temperature tower (calib/temperature_tower), blocks {a.high}..{a.low}C, "
  f"{a.lh} mm layers, on a {a.raft_layers} x {a.raft_lh} mm raft with a {a.buffer:g} mm border")
g("; generated by tools/temptower_orca.py; blocks are 10 mm tall, labelled by the model, counted from the raft top")
g(f"; raft X{rx0:.1f}-{rx1:.1f} Y{ry0:.1f}-{ry1:.1f}, top Z{raft_top:.2f}")
g(f"EXCLUDE_OBJECT_DEFINE NAME=tower CENTER={CX:.1f},{CY:.1f} POLYGON=[[{rx0:.1f},{ry0:.1f}],[{rx1:.1f},{ry0:.1f}],"
  f"[{rx1:.1f},{ry1:.1f}],[{rx0:.1f},{ry1:.1f}]]")
if a.kamp_flow:
    g(f"SET_GCODE_VARIABLE MACRO=_KAMP_Settings VARIABLE=flow_rate VALUE={a.kamp_flow:g}   ; small nozzle purge")
g(f"PRINT_START EXTRUDER={a.high} BED={a.bed} FILAMENT=PLA SOAK={a.soak}")
g(f"SET_PRESSURE_ADVANCE ADVANCE={a.pa}")
g(f"SET_RETRACTION RETRACT_LENGTH={a.retract} RETRACT_SPEED=35 UNRETRACT_SPEED=30")
g("G90"); g("M83"); g("G92 E0")
g("EXCLUDE_OBJECT_START NAME=tower")
# raft: solid lines, 0.5 mm wide, alternating X / Y; first layer slow and fan off
W = a.raft_w
pos = [CX, CY]
for L in range(a.raft_layers):
    z = (L + 1) * a.raft_lh
    v = (25 if L == 0 else 60) if a.nozzle >= 0.4 else (10 if L == 0 else 25)
    g(f";LAYER_CHANGE"); g(f";Z:{z:.3f}"); g(f";TYPE:Raft {L + 1}/{a.raft_layers}")
    g(f"G1 Z{z:.3f} F600")
    if L == 1: g(f"M106 S{round(255 * a.fan / 200)}")
    # perimeter
    pts = [(rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1), (rx0, ry0)]
    g("G10"); g(f"G0 X{rx0:.3f} Y{ry0:.3f} F12000"); g("G11"); pos[:] = [rx0, ry0]
    for x, y in pts[1:]:
        d = math.hypot(x - pos[0], y - pos[1]); e = d * W * a.raft_lh / FIL_A
        g(f"G1 X{x:.3f} Y{y:.3f} E{e:.5f} F{v * 60}"); pos[:] = [x, y]; est["t"] += d / v; est["e"] += e
    i0, i1, j0, j1 = rx0 + W, rx1 - W, ry0 + W, ry1 - W
    n = int(((j1 - j0) if L % 2 == 0 else (i1 - i0)) / W) + 1
    for k in range(n):
        if L % 2 == 0:
            y = j0 + k * W; xa, xb = (i0, i1) if k % 2 == 0 else (i1, i0); p0, p1 = (xa, y), (xb, y)
        else:
            x = i0 + k * W; ya, yb = (j0, j1) if k % 2 == 0 else (j1, j0); p0, p1 = (x, ya), (x, yb)
        g(f"G1 X{p0[0]:.3f} Y{p0[1]:.3f} F{v * 60}")
        d = math.hypot(p1[0] - p0[0], p1[1] - p0[1]); e = d * W * a.raft_lh / FIL_A
        g(f"G1 X{p1[0]:.3f} Y{p1[1]:.3f} E{e:.5f} F{v * 60}"); est["t"] += d / v + W / v; est["e"] += e
    g("G10"); g(f"G1 Z{z + 0.4:.3f} F600"); g("G11")
g(f"M106 S{round(255 * a.fan / 100)}")
# tower: each 10 mm block at its temperature, counted from the raft top
cur = None
for l in body:
    if l.startswith(";Z:"):
        zt = float(l[3:])
        b = min(int((zt - 1e-6) // 10), len(blocks) - 1)
        if blocks[b] != cur:
            cur = blocks[b]
            out.append(l); g(f"; ---- block {b + 1}/{len(blocks)}: {cur}C from model Z={zt:.2f}")
            g(f"M104 S{cur}"); g(f"M117 Tower {cur}C"); continue
    out.append(shift(l))
g("EXCLUDE_OBJECT_END NAME=tower")
g("G10"); g("M107"); g("PRINT_END")
if a.kamp_flow:
    g("SET_GCODE_VARIABLE MACRO=_KAMP_Settings VARIABLE=flow_rate VALUE=12   ; back to the default purge")
open(a.out, "w").write("\n".join(out) + "\n")

# Orca's estimate for the tower + the raft estimate
t_orca = next((l for l in sliced if "estimated printing time (normal mode)" in l), "").split("=")[-1].strip()
layers = sum(1 for l in body if l.startswith(";LAYER_CHANGE"))
print(f"{a.out}\n  tower: blocks {blocks} ({len(blocks) * 10} mm), {layers} layers of {a.lh} mm, Orca estimate {t_orca}"
      f"\n  raft: {a.raft_layers} x {a.raft_lh} mm, {rx1 - rx0:.1f} x {ry1 - ry0:.1f} mm, ~{est['t'] / 60:.0f} min"
      f"\n  tower XY {bx0 + dx:.1f}-{bx1 + dx:.1f} / {by0 + dy:.1f}-{by1 + dy:.1f}")
