#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""Measure the real X/Y travel of a sensorless-homing CoreXY (Voron 2.4) between its two frame stops.

The max ends come from normal homing (position_endstop, e.g. 302). For the min end, one axis at a time
gets a temporary config/homing_tune.cfg (included just before SAVE_CONFIG) with homing_positive_dir
False and position_endstop 0, Klipper restarts, and the axis is homed towards 0. Distances come from the
motor step counters (GET_POSITION "mcu:", CoreXY x=(a+b)/2, y=(a-b)/2), anchored to a normal max-end
home, so both stall points are in one coordinate system. Each axis is measured at several positions of
the other axis (midspan: e.g. 50/150/250), REPEAT times, at both ends.

Flags: EARLY = the stall came far from the frame (> FAR mm inside the expected end); a repeat that
differs by more than TOL mm = SPREAD (a skip or a false stall). Needs Z homed (nozzle raised to Z_SAFE).
At the end the temporary file is removed, Klipper restarts and X/Y are homed normally (G28 X Y).
usage: travel_extents.py [--pos 50,150,250] [--repeat 2] [--bed 110] [--axes XY] [--ends max,min]
"""
import argparse, json, re, subprocess, sys, time, urllib.parse, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--moon", default="http://192.168.5.240:7125")
ap.add_argument("--ssh", default="voron")
ap.add_argument("--pos", default="50,150,250")
ap.add_argument("--repeat", type=int, default=2)
ap.add_argument("--bed", type=int, default=110)
ap.add_argument("--zsafe", type=float, default=60.0)
ap.add_argument("--tol", type=float, default=0.5)
ap.add_argument("--far", type=float, default=20.0)
ap.add_argument("--axes", default="XY")
ap.add_argument("--ends", default="max,min")
a = ap.parse_args()
SPM_A, SPM_B = 200 * 128 / 39.7, 200 * 128 / 39.66
CFG = "~/printer_data/config"
POS = [float(p) for p in a.pos.split(",")]

def log(s): print(time.strftime("%T"), s, flush=True)
def api(p, post=False, t=300):
    with urllib.request.urlopen(urllib.request.Request(a.moon + p, method="POST" if post else "GET"), timeout=t) as r:
        return json.load(r)
def g(s):
    try:
        api("/printer/gcode/script?script=" + urllib.parse.quote(s), True); return None
    except urllib.error.HTTPError as e:
        try: return json.load(e)["error"]["message"]
        except Exception: return str(e)
def ready():
    try: return api("/printer/info", t=5)["result"]["state"] == "ready"
    except Exception: return False
def steps():
    g("GET_POSITION")
    for x in reversed(api("/server/gcode_store?count=10")["result"]["gcode_store"]):
        m = re.search(r"mcu: stepper_x:(-?\d+) stepper_y:(-?\d+)", x["message"])
        if m:
            sa, sb = int(m.group(1)) / SPM_A, int(m.group(2)) / SPM_B; return (sa + sb) / 2, (sa - sb) / 2
    raise RuntimeError("no GET_POSITION reply")
def kin():
    p = api("/printer/objects/query?toolhead=position")["result"]["status"]["toolhead"]["position"]; return p[0], p[1]
class T:
    def anchor(self, x, y): sx, sy = steps(); self.o = (sx - x, sy - y)
    def true(self): sx, sy = steps(); return sx - self.o[0], sy - self.o[1]
tr = T()
def put(x, y):          # make Klipper's position the true one
    g(f"SET_KINEMATIC_POSITION X={x:.3f} Y={y:.3f} Z={a.zsafe} SET_HOMED=XYZ")
def restart(min_axis=None):
    g("G90"); g("G1 X150 Y150 F9000"); g("M400")
    tx, ty = tr.true()
    if min_axis:
        s = f"stepper_{min_axis.lower()}"
        body = (f"# TEMPORARY (tools/travel_extents.py): home {min_axis} towards 0\\n[{s}]\\n"
                f"position_endstop: 0\\nhoming_positive_dir: False\\n")
        sh = (f"printf '{body}' > {CFG}/homing_tune.cfg; grep -q '^\\[include homing_tune.cfg\\]' {CFG}/printer.cfg || "
              f"sed -i '/^#\\*# <-* SAVE_CONFIG -*>/i [include homing_tune.cfg]  # TEMPORARY travel measurement\\n' {CFG}/printer.cfg")
    else:
        sh = (f"sed -i '/^\\[include homing_tune.cfg\\]/,+1{{/^\\[include homing_tune.cfg\\]/d;/^$/d}}' {CFG}/printer.cfg; "
              f"rm -f {CFG}/homing_tune.cfg")
    subprocess.run(["ssh", a.ssh, sh], check=True)
    api("/printer/restart", True); time.sleep(5)
    while not ready(): time.sleep(2)
    g(f"M140 S{a.bed}"); g("SET_IDLE_TIMEOUT TIMEOUT=7200")
    put(tx, ty); tr.anchor(tx, ty)
    log(f"--- restarted ({'home ' + min_axis + ' towards 0' if min_axis else 'normal homing'}), position kept {tx:.2f},{ty:.2f}")

def stall(axis, other, to_min):
    """Home `axis` from the middle with the other axis at `other`; return the stall in true coordinates."""
    if axis == "X": g(f"G1 X150 Y{other:.1f} F9000")
    else: g(f"G1 X{other:.1f} Y150 F9000")
    g("M400")
    e = g(f"G28 {axis}")
    if e: return None, e
    g("M400")
    kx, ky = kin(); tx, ty = tr.true()
    k, t = (kx, tx) if axis == "X" else (ky, ty)
    # homing_override ends 290 after the endstop position: max end stall = 302 (moved back to 290), min end = 0
    s = (t - k) + (0.0 if to_min else 302.0)
    put(tx, ty)                                        # back to true coordinates for the next move
    return s, None

res = {}
try:
    if not ready(): sys.exit("Klipper not ready")
    th = api("/printer/objects/query?toolhead=homed_axes")["result"]["status"]["toolhead"]["homed_axes"]
    if "z" not in th:
        e = g("G28")
        th = api("/printer/objects/query?toolhead=homed_axes")["result"]["status"]["toolhead"]["homed_axes"]
        log(f"G28: {e or 'ok'} (homed: {th})")
        if "z" not in th: sys.exit("Z not homed")
    g(f"M140 S{a.bed}"); g("SET_IDLE_TIMEOUT TIMEOUT=7200"); g("G90"); g(f"G1 Z{a.zsafe} F600")
    if g("G28 X Y"): sys.exit("normal G28 X Y failed")
    g("M400"); tr.anchor(*kin())
    for end in a.ends.split(","):
        for axis in a.axes:
            if end == "min": restart(axis)
            for p in POS:
                vals = []
                for _ in range(a.repeat):
                    s, e = stall(axis, p, end == "min")
                    if e:
                        log(f"{axis} {end} at {'Y' if axis == 'X' else 'X'}={p:g}: ERROR {e}"); raise SystemExit(2)
                    vals.append(s)
                flag = ""
                expect = 0.0 if end == "min" else 302.0
                if max(abs(v - expect) for v in vals) > a.far: flag = " EARLY?"
                if max(vals) - min(vals) > a.tol: flag += " SPREAD"
                res[(axis, end, p)] = sum(vals) / len(vals)
                log(f"{axis} {end} end at {'Y' if axis == 'X' else 'X'}={p:5.0f}: stall {' '.join(f'{v:8.2f}' for v in vals)}{flag}")
            if end == "min": restart(None); g("G28 X Y"); g("M400"); tr.anchor(*kin())
    log("=== travel between the frame stops (mm) ===")
    for axis in "XY":
        for p in POS:
            mx, mn = res.get((axis, "max", p)), res.get((axis, "min", p))
            if mx is not None and mn is not None:
                log(f"  {axis} at {'Y' if axis == 'X' else 'X'}={p:5.0f}: min stall {mn:7.2f}, max stall {mx:7.2f}, travel {mx - mn:7.2f}")
finally:
    try:
        out = subprocess.run(["ssh", a.ssh, f"grep -c homing_tune {CFG}/printer.cfg; ls {CFG}/homing_tune.cfg 2>/dev/null"],
                             capture_output=True, text=True).stdout.split()
        if out and out[0] != "0":
            log("cleanup: removing the temporary include and restarting")
            restart(None); g("G28 X Y")
    except Exception as e:
        log(f"cleanup check failed: {e} - check config/printer.cfg for 'homing_tune'")
