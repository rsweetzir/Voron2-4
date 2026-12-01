#!/usr/bin/env python3
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
"""Eddy tap threshold sweep (Klipper probe_eddy_current tap), run from the Mac against Moonraker.

For each tap_threshold a temporary config/homing_tune.cfg (included just before SAVE_CONFIG) overrides
[probe_eddy_current btt_eddy] tap_threshold, Klipper restarts, bed and nozzle are re-heated (taps are
made at print-start conditions, e.g. ASA: nozzle 180, bed 110), X/Y are homed and Z is homed
contactless (_EDDY skip_tap, no tap), then PROBE_ACCURACY METHOD=tap runs at the bed centre.
Logged per threshold: every tap's result or Klipper's rejection (slope delta / depress distance),
and range / stddev. At the end the include is removed, Klipper restarts and the printer is homed
contactless (bed hot, nozzle off).
usage: tap_tune.py [--th 20,25,30,35,40] [--samples 5] [--nozzle 180] [--bed 110]
"""
import argparse, json, re, subprocess, sys, time, urllib.parse, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--moon", default="http://192.168.5.240:7125")
ap.add_argument("--ssh", default="voron")
ap.add_argument("--th", default="20,25,30,35,40")
ap.add_argument("--samples", type=int, default=5)
ap.add_argument("--nozzle", type=int, default=180)
ap.add_argument("--bed", type=int, default=110)
ap.add_argument("--chip", default="btt_eddy")
a = ap.parse_args()
CFG = "~/printer_data/config"

def log(s): print(time.strftime("%T"), s, flush=True)
def api(p, post=False, t=600):
    with urllib.request.urlopen(urllib.request.Request(a.moon + p, method="POST" if post else "GET"), timeout=t) as r:
        return json.load(r)
def g(s, t=600):
    try:
        api("/printer/gcode/script?script=" + urllib.parse.quote(s), True, t); return None
    except urllib.error.HTTPError as e:
        try: return json.load(e)["error"]["message"]
        except Exception: return str(e)
def ready():
    try: return api("/printer/info", t=5)["result"]["state"] == "ready"
    except Exception: return False
def console_since(t0):
    return [x["message"] for x in api("/server/gcode_store?count=200")["result"]["gcode_store"] if x["time"] >= t0]
def setup(th):
    if th is None:
        sh = (f"sed -i '/^\\[include homing_tune.cfg\\]/,+1{{/^\\[include homing_tune.cfg\\]/d;/^$/d}}' {CFG}/printer.cfg; "
              f"rm -f {CFG}/homing_tune.cfg")
    else:
        body = f"# TEMPORARY (tools/tap_tune.py)\\n[probe_eddy_current {a.chip}]\\ntap_threshold: {th}\\n"
        sh = (f"printf '{body}' > {CFG}/homing_tune.cfg; grep -q '^\\[include homing_tune.cfg\\]' {CFG}/printer.cfg || "
              f"sed -i '/^#\\*# <-* SAVE_CONFIG -*>/i [include homing_tune.cfg]  # TEMPORARY tap threshold sweep\\n' {CFG}/printer.cfg")
    subprocess.run(["ssh", a.ssh, sh], check=True)
    api("/printer/restart", True); time.sleep(5)
    while not ready(): time.sleep(2)
    g("SET_IDLE_TIMEOUT TIMEOUT=7200"); g(f"M140 S{a.bed}")

def home_contactless():
    if g("G28 X Y"): raise SystemExit("G28 X Y failed")
    g("SET_GCODE_VARIABLE MACRO=_EDDY VARIABLE=skip_tap VALUE=1")
    e = g("G28 Z")
    if e: raise SystemExit(f"contactless G28 Z failed: {e}")

rows = []
try:
    for th in [int(x) for x in a.th.split(",")]:
        setup(th)
        cur = api("/printer/objects/query?configfile=settings")["result"]["status"]["configfile"]["settings"][f"probe_eddy_current {a.chip}"]["tap_threshold"]
        home_contactless()
        g(f"M190 S{a.bed}"); g(f"M109 S{a.nozzle}")
        g("G90"); g("G1 X150 Y150 Z5 F6000"); g("M400")
        t0 = time.time() - 1
        e = g(f"PROBE_ACCURACY METHOD=tap SAMPLES={a.samples}")
        msgs = console_since(t0)
        taps = [m for m in msgs if "bed will contact" in m or "Unable to detect tap" in m]
        res = next((m for m in msgs if "probe accuracy results" in m), "")
        log(f"tap_threshold {cur:g}: {'ERROR ' + e if e else 'ok'}")
        for m in taps: log("    " + m.replace("// ", "").replace("!! ", "")[:120])
        if res: log("    " + res.replace("// ", "")[:200])
        rows.append(dict(th=cur, error=e, taps=taps, result=res))
        g("G1 Z15 F600")
finally:
    log("cleanup: removing the temporary include, restarting, contactless homing")
    try:
        setup(None); home_contactless(); g("G1 Z15 F600"); g("M104 S0")
    except BaseException as ex:
        log(f"cleanup: {ex}")
    json.dump(rows, open("/tmp/tap_tune.json", "w"), indent=1)
    log("done")
