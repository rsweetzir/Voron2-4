#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""Sensorless X/Y homing sweep (Voron 2.4 CoreXY, TMC2209): homing speed x StallGuard threshold.

Run from the Mac against Moonraker while the bed heat-soaks (the frame and belts warm as at a print
start). Needs X/Y homed with the known-good settings first (G28), the nozzle well above the bed.

For each homing speed a temporary config/homing_tune.cfg (included just before the SAVE_CONFIG block)
overrides [stepper_x]/[stepper_y] homing_speed, and Klipper restarts (homing_speed is read only at
startup; the bed target is set again after each restart). For each SGTHRS value, from sensitive (high)
down, X and Y are homed REPEAT times from the bed centre through the normal homing override.

Where did it stop? The true carriage position is tracked from the motor step counts (GET_POSITION
"mcu:" values, CoreXY: x=(a+b)/2, y=(a-b)/2), anchored to the known-good G28 before the run and kept
across restarts by parking at X150 Y150 (motors off cannot move the carriage). After each home the
script compares the real stop with the reference stop (current settings): within TOL = at the frame,
short of it = EARLY (too sensitive). Klipper's position is corrected after every early stop, so no move
is made from a wrong position. A homing error ("No trigger") = MISS (not sensitive enough): the axis is
re-homed with the last value that stopped at the frame, and that speed's sweep ends. A speed's sweep also
ends after STOP_AFTER consecutive frame stops (lower values only risk grinding against the frame).

usage: homing_tune.py [--speeds 20,30,40,50,60] [--sg 120,110,...] [--repeat 2] [--bed 110]
At the end the include is removed and Klipper restarted; home (G28) before printing.
"""
import argparse, json, re, subprocess, sys, time, urllib.parse, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--moon", default="http://192.168.5.240:7125")
ap.add_argument("--ssh", default="voron")
ap.add_argument("--speeds", default="20,30,40,50,60")
ap.add_argument("--sg", default="120,110,100,90,80,70,60,50")
ap.add_argument("--repeat", type=int, default=2)
ap.add_argument("--bed", type=int, default=110)
ap.add_argument("--tol", type=float, default=0.5, help="mm from the reference stop that still counts as the frame")
ap.add_argument("--stop-after", type=int, default=5)
ap.add_argument("--rd-a", type=float, default=39.7)       # stepper_x rotation_distance
ap.add_argument("--rd-b", type=float, default=39.66)      # stepper_y rotation_distance
ap.add_argument("--usteps", type=int, default=128)
a = ap.parse_args()
SPM_A, SPM_B = 200 * a.usteps / a.rd_a, 200 * a.usteps / a.rd_b
CFG = "~/printer_data/config"

def log(s):
    print(time.strftime("%T"), s, flush=True)

def api(path, post=False, timeout=60):
    req = urllib.request.Request(a.moon + path, method="POST" if post else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)

def gcode(script, timeout=300):
    try:
        api("/printer/gcode/script?script=" + urllib.parse.quote(script), post=True, timeout=timeout)
        return None
    except urllib.error.HTTPError as e:
        try:
            return json.load(e)["error"]["message"]
        except Exception:
            return str(e)

def ready():
    try:
        return api("/printer/info", timeout=5)["result"]["state"] == "ready"
    except Exception:
        return False

def physical():
    """True carriage position from the step counters (needs an anchor)."""
    gcode("GET_POSITION")
    for x in reversed(api("/server/gcode_store?count=10")["result"]["gcode_store"]):
        m = re.search(r"mcu: stepper_x:(-?\d+) stepper_y:(-?\d+)", x["message"])
        if m:
            sa, sb = int(m.group(1)) / SPM_A, int(m.group(2)) / SPM_B
            return (sa + sb) / 2, (sa - sb) / 2
    raise RuntimeError("no GET_POSITION reply")

def kin():
    p = api("/printer/objects/query?toolhead=position")["result"]["status"]["toolhead"]["position"]
    return p[0], p[1]

class Track:
    """Map step-counter positions to true XY: true = counters - off (fixed while the MCU counts)."""
    def anchor(self, tx, ty):           # the carriage is truly at tx, ty now
        px, py = physical(); self.ox, self.oy = px - tx, py - ty
    def true(self):
        px, py = physical(); return px - self.ox, py - self.oy

def set_speed(speed):
    body = f"# TEMPORARY (tools/homing_tune.py): sensorless homing speed sweep\\n[stepper_x]\\nhoming_speed: {speed}\\n[stepper_y]\\nhoming_speed: {speed}\\n"
    sh = (f"printf '{body}' > {CFG}/homing_tune.cfg; "
          f"grep -q '^\\[include homing_tune.cfg\\]' {CFG}/printer.cfg || "
          f"sed -i '/^#\\*# <-* SAVE_CONFIG -*>/i [include homing_tune.cfg]  # TEMPORARY homing sweep\\n' {CFG}/printer.cfg")
    subprocess.run(["ssh", a.ssh, sh], check=True)

def cleanup():
    sh = (f"sed -i '/^\\[include homing_tune.cfg\\]/,+1{{/^\\[include homing_tune.cfg\\]/d;/^$/d}}' {CFG}/printer.cfg; "
          f"rm -f {CFG}/homing_tune.cfg; grep -c homing_tune {CFG}/printer.cfg || true")
    subprocess.run(["ssh", a.ssh, sh], check=True)

def restart_keep_position(tr, speed):
    # park at the centre so the carriage position is known across the restart
    gcode("G90"); gcode("G1 X150 Y150 F9000"); gcode("M400")
    tx, ty = tr.true()
    set_speed(speed)
    api("/printer/restart", post=True)
    time.sleep(5)
    while not ready():
        time.sleep(2)
    gcode(f"M140 S{a.bed}"); gcode("SET_IDLE_TIMEOUT TIMEOUT=7200")
    gcode(f"SET_KINEMATIC_POSITION X={tx:.3f} Y={ty:.3f} Z=50 SET_HOMED=XYZ")   # Z is not moved; homed so XY moves are allowed
    tr.anchor(tx, ty)
    hs = api("/printer/objects/query?configfile=settings")["result"]["status"]["configfile"]["settings"]
    log(f"--- homing_speed {hs['stepper_x']['homing_speed']:g} / {hs['stepper_y']['homing_speed']:g} mm/s "
        f"(restarted, bed {a.bed}C, position kept {tx:.2f},{ty:.2f})")

def home(tr, axis, sg, ref):
    gcode(f"SET_TMC_FIELD STEPPER=stepper_x FIELD=SGTHRS VALUE={sg}")
    gcode(f"SET_TMC_FIELD STEPPER=stepper_y FIELD=SGTHRS VALUE={sg}")
    gcode("G90"); gcode("G1 X150 Y150 F9000"); gcode("M400")
    t0 = time.time()
    err = gcode(f"G28 {axis}")
    dt = time.time() - t0
    if err:
        return "MISS", None, dt, err
    gcode("M400")
    tx, ty = tr.true()
    kx, ky = kin()
    d = (kx - tx) if axis == "X" else (ky - ty)     # >0: Klipper thinks it is further than it is = stopped early
    off = d - ref
    if off < -a.tol:
        # SKIP: the stall came late, at the frame, after the motors skipped: Klipper's homed position is
        # right (the carriage is at the frame) but the step counters are not: re-anchor the tracking
        tr.anchor(kx, ky)
    elif abs(d) > 0.01:
        gcode(f"SET_KINEMATIC_POSITION X={tx:.3f} Y={ty:.3f} Z=50 SET_HOMED=XYZ")   # early stop: true position
    return ("frame" if abs(off) <= a.tol else ("EARLY" if off > 0 else "SKIP")), off, dt, None

def main():
    speeds = [int(s) for s in a.speeds.split(",")]
    sgs = [int(s) for s in a.sg.split(",")]
    if not ready():
        sys.exit("Klipper not ready")
    th = api("/printer/objects/query?toolhead=homed_axes")["result"]["status"]["toolhead"]["homed_axes"]
    if "x" not in th or "y" not in th:
        sys.exit("home X/Y first (G28) with the current settings")
    gcode(f"M140 S{a.bed}"); gcode("SET_IDLE_TIMEOUT TIMEOUT=7200")
    gcode("G90"); gcode("G1 Z50 F600"); gcode("G1 X150 Y150 F9000"); gcode("M400")
    tr = Track(); tr.anchor(*kin())                        # trusted: homed with the known-good settings
    # reference stops: the current settings (config speed, SGTHRS from config)
    ref = {}
    cfgsg = api("/printer/objects/query?configfile=settings")["result"]["status"]["configfile"]["settings"]["tmc2209 stepper_x"]["driver_sgthrs"]
    for ax in "XY":
        ds = []
        for _ in range(a.repeat + 1):
            r = home(tr, ax, cfgsg, 0.0)
            if r[0] == "MISS":
                sys.exit(f"reference home {ax} failed: {r[3]}")
            ds.append(r[1])
        ref[ax] = sum(ds) / len(ds)
        log(f"reference {ax}: SGTHRS {cfgsg}, stop offset {ref[ax]:+.3f} mm (spread {max(ds) - min(ds):.3f})")
    results = []
    def try_sg(sp, ax, sg):
        stops = []
        for _ in range(a.repeat):
            stops.append(home(tr, ax, sg, ref[ax]))
            if stops[-1][0] in ("MISS", "SKIP"):
                break                              # never repeat a setting that failed
        kinds = [s[0] for s in stops]
        offs = [s[1] for s in stops if s[1] is not None]
        tm = sum(s[2] for s in stops) / len(stops)
        bad = [k for k in kinds if k in ("MISS", "SKIP")]
        verdict = bad[0] if bad else ("frame" if all(k == "frame" for k in kinds) else "EARLY")
        spread = (max(offs) - min(offs)) if len(offs) > 1 else 0.0
        log(f"  {ax} {sp:>3} mm/s SGTHRS {sg:>3}: {verdict:5} offsets "
            f"{' '.join(f'{o:+.2f}' for o in offs) or '-'} spread {spread:.3f} mm  G28 {tm:.1f}s")
        results.append(dict(axis=ax, speed=sp, sg=sg, verdict=verdict, offsets=offs, spread=spread, t=tm))
        return verdict
    def rehome(ax, sg):
        gcode(f"SET_TMC_FIELD STEPPER=stepper_x FIELD=SGTHRS VALUE={sg}")
        gcode(f"SET_TMC_FIELD STEPPER=stepper_y FIELD=SGTHRS VALUE={sg}")
        e = gcode(f"G28 {ax}")
        if e:
            return False
        gcode("M400"); tr.anchor(*kin())           # a proper home: Klipper's position is the truth again
        log(f"  re-homed {ax} at SGTHRS {sg}, tracking re-anchored")
        return True
    def back_to_default():
        log("  no proven setting at this speed: back to the normal config and G28 X Y")
        cleanup(); api("/printer/restart", post=True); time.sleep(5)
        while not ready():
            time.sleep(2)
        gcode(f"M140 S{a.bed}"); gcode("SET_IDLE_TIMEOUT TIMEOUT=7200")
        for ax in "XY":
            if gcode(f"G28 {ax}"):
                raise SystemExit(f"default G28 {ax} failed: stop and check the printer")
        gcode("M400"); tr.anchor(*kin())
        gcode(f"SET_KINEMATIC_POSITION X={kin()[0]:.3f} Y={kin()[1]:.3f} Z=50 SET_HOMED=XYZ")
    try:
        for sp in speeds:
            restart_keep_position(tr, sp)
            for ax in "XY":
                tested, good = {}, []
                failed = False
                # coarse, from sensitive (harmless false stalls) down to the first frame stop
                first = None
                for sg in [s for s in sgs]:
                    v = tested[sg] = try_sg(sp, ax, sg)
                    if v == "frame":
                        first = sg; good.append(sg); break
                    if v in ("MISS", "SKIP"):
                        failed = True; break
                if first is None:
                    log(f"  {ax} {sp} mm/s: no setting stopped at the frame")
                    back_to_default() if failed else None
                    continue
                # refine the false-stall edge upwards in steps of 3 (below the last coarse EARLY)
                sg = first + 3
                while sg not in tested and sg < 255:
                    v = tested[sg] = try_sg(sp, ax, sg)
                    if v != "frame":
                        break
                    good.append(sg); sg += 3
                # and the skip edge downwards in steps of 3, stopping at the first failure
                sg, run = first - 3, 1
                while sg > 0 and run < a.stop_after + 1:
                    v = tested[sg] = try_sg(sp, ax, sg)
                    if v == "frame":
                        good.append(sg); run += 1; sg -= 3; continue
                    if v in ("MISS", "SKIP"):
                        if not rehome(ax, min(good)):
                            back_to_default()
                    break
                lo, hi = min(good), max(good)
                log(f"  => {ax} {sp} mm/s: clean frame stops SGTHRS {lo}..{hi}, middle {round((lo + hi) / 2)}")
    finally:
        log("cleanup: removing homing_tune.cfg and its include, restarting Klipper")
        try:
            gcode("G90"); gcode("G1 X150 Y150 F9000"); gcode("M400")
        except Exception:
            pass
        cleanup()
        try:
            api("/printer/restart", post=True)
            time.sleep(5)
            while not ready():
                time.sleep(2)
            gcode(f"M140 S{a.bed}")
        except Exception as e:
            log(f"restart after cleanup: {e}")
        json.dump(dict(ref=ref, results=results), open("/tmp/homing_tune_results.json", "w"), indent=1)
        log("done: results in /tmp/homing_tune_results.json; G28 before printing")

main()
