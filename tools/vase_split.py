#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""Print a model normally up to Z = SPLIT, then in spiral vase mode above it (no seam).

OrcaSlicer cannot switch to vase mode part way up, so the model is cut at SPLIT: the lower part is
sliced with the given presets, the upper part (moved down to Z 0) is sliced in spiral vase mode (one
wall, no bottom/top/infill) and its layers are lifted by SPLIT and appended. Both parts keep the same
XY placement, so the spiral starts on the lower part's outline. One start, one end, one object.

usage: vase_split.py MODEL.stl OUT.gcode [--split 5.5] [--vase-width 0.3] [--vase-speed 15] [--lh 0.08]
       [--printer ...] [--process ...] [--filament ...] [--kamp-flow 3] [--brim 3]
Needs the calsuite venv (manifold3d, numpy) and ~/voron-gcodes/bin/slice_presets.py.
"""
import argparse, os, re, shutil, struct, subprocess, sys
import manifold3d as mf, numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("model"); ap.add_argument("out")
ap.add_argument("--split", type=float, default=5.5)
ap.add_argument("--vase-width", type=float, default=0.3)
ap.add_argument("--vase-speed", type=float, default=15)
ap.add_argument("--lh", type=float, default=0.08)
ap.add_argument("--printer", default="Voron 2.4 300 0.2 Slicer Retraction")
ap.add_argument("--process", default="Voron 0.08mm PLA 0.2")
ap.add_argument("--filament", default="Voron PLA Panchroma Matte White")
ap.add_argument("--kamp-flow", type=float, default=3.0)
ap.add_argument("--brim", type=float, default=3.0)
a = ap.parse_args()
WORK = os.path.expanduser("~/.cache/vase_split"); shutil.rmtree(WORK, ignore_errors=True); os.makedirs(WORK)
PY = os.path.expanduser("~/.venvs/calsuite/bin/python3"); SP = os.path.expanduser("~/voron-gcodes/bin/slice_presets.py")

def load(p):
    d = open(p, "rb").read(); n = struct.unpack("<I", d[80:84])[0]
    if 84 + 50 * n == len(d):
        v = np.frombuffer(d[84:], dtype=np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]), count=n)["v"].reshape(-1, 3)
    else:
        v = np.array(re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", d.decode(errors="ignore")), float)
    v = v.astype(np.float64); verts, idx = np.unique(v.round(5), axis=0, return_inverse=True)
    return mf.Manifold(mf.Mesh(vert_properties=verts.astype(np.float32), tri_verts=idx.reshape(-1, 3).astype(np.uint32)))
def save(m, p):
    mesh = m.to_mesh(); v, f = np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts)
    with open(p, "wb") as o:
        o.write(b"\0" * 80 + struct.pack("<I", len(f)))
        for t in v[f]:
            n = np.cross(t[1] - t[0], t[2] - t[0]); l = np.linalg.norm(n); n = n / l if l else n
            o.write(struct.pack("<12fH", *n, *t[0], *t[1], *t[2], 0))

solid = load(a.model)
if solid.status() != mf.Error.NoError if hasattr(mf, "Error") else False:
    sys.exit(f"model is not a closed solid: {solid.status()}")
lo, hi = np.array(solid.bounding_box()[:3]), np.array(solid.bounding_box()[3:])
solid = solid.translate([150 - (lo[0] + hi[0]) / 2, 150 - (lo[1] + hi[1]) / 2, -lo[2]])
H = hi[2] - lo[2]
big = 1000.0
lower = solid ^ mf.Manifold.cube([big, big, a.split]).translate([-big / 2 + 150, -big / 2 + 150, 0])
upper = (solid ^ mf.Manifold.cube([big, big, H]).translate([-big / 2 + 150, -big / 2 + 150, a.split])).translate([0, 0, -a.split])
save(lower, f"{WORK}/lower.stl"); save(upper, f"{WORK}/upper.stl")
print(f"model {hi[0]-lo[0]:.1f} x {hi[1]-lo[1]:.1f} x {H:.1f} mm; lower 0-{a.split:g}, vase {a.split:g}-{H:.1f}")

def slice_(name, extra):
    w = f"{WORK}/{name}"; os.makedirs(w)
    r = subprocess.run([PY, SP, w, f"{WORK}/{name}.stl", a.printer, a.process, a.filament, *extra], capture_output=True, text=True)
    if r.returncode: sys.exit(f"{name}: " + r.stdout[-1500:] + r.stderr[-1500:])
    return open(f"{w}/out/plate_1.gcode").read().splitlines()

common = [f"--set=layer_height={a.lh:g}", "--set=exclude_object=1", "--set=gcode_label_objects=1"]
low = slice_("lower", common + [f"--set=initial_layer_print_height=0.1", "--set=brim_type=outer_only" if a.brim else "--set=brim_type=no_brim",
                                f"--set=brim_width={a.brim:g}", "--set=brim_object_gap=0.1"])
w = f"{a.vase_width:g}"
up = slice_("upper", common + ["--set=spiral_mode=1", "--set=wall_loops=1", "--set=bottom_shell_layers=0",
                               "--set=top_shell_layers=0", "--set=sparse_infill_density=0%", "--set=brim_type=no_brim",
                               f"--set=initial_layer_print_height={a.lh:g}", f"--set=outer_wall_line_width={w}",
                               f"--set=initial_layer_line_width={w}", f"--set=line_width={w}", f"--set=inner_wall_line_width={w}",
                               f"--set=outer_wall_speed={a.vase_speed:g}", f"--set=initial_layer_speed={a.vase_speed:g}",
                               "--set=skirt_loops=0", "--fset=close_fan_the_first_x_layers=0"])

def body(lines):
    """Layers of a sliced file: from the first ;LAYER_CHANGE up to the end block."""
    s = next(i for i, l in enumerate(lines) if l.startswith(";LAYER_CHANGE"))
    e = next((i for i, l in enumerate(lines) if l.startswith("; EXECUTABLE_BLOCK_END")), len(lines))
    return lines[s:e]
NUM = r"(-?\d*\.?\d+)"
def lift(l):
    c, sep, cmt = l.partition(";")
    if l.startswith(";Z:"):
        return f";Z:{float(l[3:]) + a.split:.3f}"
    if c.strip().startswith(("G0", "G1", "G2", "G3")):
        c = re.sub(r"Z" + NUM, lambda m: f"Z{float(m.group(1)) + a.split:.3f}", c)
    return c + (sep + cmt if sep else "")
skip = ("EXCLUDE_OBJECT_START", "EXCLUDE_OBJECT_END", "M73")
lb = [l for l in body(low) if not l.startswith(skip)]
# the lower slice carries Orca's end section (fan off, filament end G-code, PRINT_END) inside its body:
# cut it at the last ';TYPE:Custom' before PRINT_END, or the printer would end the print at SPLIT
if "PRINT_END" in lb:
    pe = len(lb) - 1 - lb[::-1].index("PRINT_END")
    cut = max(i for i in range(pe) if lb[i].startswith(";TYPE:Custom"))
    lb = lb[:cut]
ub = [lift(l) for l in body(up) if not l.startswith(skip) and not l.startswith(("M104", "M109", "M140", "M190"))]
# drop the lower part's end-of-print moves (anything after its last extrusion layer is in the end block already)
s_low = next(i for i, l in enumerate(low) if l.startswith(";LAYER_CHANGE"))
head = [l for l in low[:s_low] if not l.startswith("EXCLUDE_OBJECT_START")]
end_i = next((i for i, l in enumerate(low) if l.startswith("; EXECUTABLE_BLOCK_END")), len(low))
tail = low[end_i:]
obj = next((re.search(r"NAME=(\S+)", l).group(1) for l in low if l.startswith("EXCLUDE_OBJECT_DEFINE")), "part")
out = [f"; {os.path.basename(a.model)}: normal to Z {a.split:g}, spiral vase above ({a.vase_width:g} mm wall, {a.vase_speed:g} mm/s, "
       f"{a.lh:g} mm layers), tools/vase_split.py"]
for l in head:
    if l.startswith("PRINT_START") and a.kamp_flow and "NOZZLE=" not in l:
        out.append(f"SET_GCODE_VARIABLE MACRO=_KAMP_Settings VARIABLE=flow_rate VALUE={a.kamp_flow:g}   ; small nozzle purge")
    out.append(l)
out.append(f"EXCLUDE_OBJECT_START NAME={obj}")
out += lb
out.append(f"; ===== vase mode from Z {a.split:g} (spiral, no seam) =====")
out.append(f"RESPOND MSG=\"Vase mode from Z {a.split:g}: one {a.vase_width:g} mm wall at {a.vase_speed:g} mm/s\"")
# Orca ends the lower part retracted but starts the vase slice as if primed: push back exactly the net
# retraction left at the end of the lower part, right before the spiral's first extrusion
net = 0.0
for l in lb:
    m = re.match(r"G1 [^;]*E(-?\d*\.?\d+)", l)
    if not m:
        continue
    e = float(m.group(1))
    if e > 0 and (" X" in l or " Y" in l):
        net = 0.0                                                    # an extrusion: primed again
    else:
        net += e                                                     # retract / unretract moves
first = next(i for i, l in enumerate(ub) if re.match(r"G1 [^;]*[XY][^;]*E\d", l))
fix = [f"G91", f"G1 Z1 F600", f"G90"]                                # lift off the lower part's top
if net < -1e-4:
    ub = ub[:first] + [f"G1 E{-net:.4f} F1800   ; unretract (lower part ended {net:.3f} mm retracted)"] + ub[first:]
out += fix
out.append("M106 S255   ; part fan full for the vase (the lower part's last layer left it off)")
# close the object before the upper slice's end section (fan off, filament end, PRINT_END)
ue = len(ub)
if "PRINT_END" in ub:
    pe = ub.index("PRINT_END"); ue = max(i for i in range(pe) if ub[i].startswith(";TYPE:Custom"))
out += ub[:ue]
out.append(f"EXCLUDE_OBJECT_END NAME={obj}")
out += ub[ue:]
out += tail
open(a.out, "w").write("\n".join(out) + "\n")
tl = lambda g: next((l for l in g if "estimated printing time (normal mode)" in l), "").split("=")[-1].strip()
print(f"{a.out}: lower {sum(1 for l in lb if l.startswith(';LAYER_CHANGE'))} layers ({tl(low)}), "
      f"vase {sum(1 for l in ub if l.startswith(';LAYER_CHANGE'))} layers ({tl(up)})")
