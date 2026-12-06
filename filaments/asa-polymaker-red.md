# Polymaker ASA (Red), 1.75mm

Box: print 230–260°C, bed 75–95°C, up to 200 mm/s, fan off. Dried 4 h before use.
Calibrated with calibration suite v5 (profile `ASA`), 2026-10-11; answers are saved on the
printer as `cal_polymaker_asa_red_*`.

| Setting | Value | How it was found |
|---|---|---|
| Nozzle temperature | 250°C, first layer too (was 240/245) | Temp tower 260→230°C: 240/245 looked cleanest, but thin parts printed at 240°C snapped along the layers; 250°C for layer strength (its slight overhang droop is helped by the overhang fan) |
| Bed temperature | 105°C | At the box's 95°C the tower's brim cooled and curled; flat at 105°C |
| Part fan | Off; 40% on bridges and overhangs past 50%; off for the first 3 layers | Box says off; bridges and overhangs printed cleanly with the overhang fan |
| Brim | 8mm on every part, 0.125mm gap to the part (process) | Full plates lift without it; the gap lets the brim snap off without the whitened line ASA leaves when a fused brim is torn off. Small tall parts can get a wider brim per object in Orca |
| Travel | Avoid crossing walls; retract + 0.4mm lift on every travel and layer change | So the nozzle does not clip edges that start to lift on full plates |
| Bridges / overhangs | 25 mm/s; overhangs 25/15/10 mm/s by steepness | Tower bridges clean at these speeds |
| Max volumetric speed | 16 mm³/s | Max-flow test, last good band |
| Pressure advance | 0.05 | PA triangles |
| Flow ratio | 100% | Flow blocks |
| Retraction (firmware) | 1.0mm @ 40mm/s, unretract 25mm/s | Retraction tower; unretract slowed from 30 so restarts after travel don't push a bulge |
| Wall speeds | Outer 100mm/s @ 2000mm/s², inner 150mm/s (process) | Bulges on layers with holes at the PLA speeds (outer 200, inner 300); PA was calibrated at 100mm/s |
| Tolerance | 0.4mm | Tolerance test: tightest hole the key fits |

ASA notes: print enclosed (doors and lid closed); a longer heat soak helps (at a 100°C+
bed PRINT_START soaks 20 min).

OrcaSlicer presets: `Voron ASA Polymaker` (filament, any Polymaker ASA colour; named `Voron ASA Polymaker Red`
until 2026-12-06), `Voron 0.20mm ASA` (process, 0.2/0.4 nozzle) and `Voron 0.40mm ASA 0.8 (untested)` (0.8 nozzle).

## 0.8 nozzle (Edmonton, 2026-12-06)

Tested with Polymaker ASA (grey), 250C, bed 105, 0.4 layers, 0.88-0.9 mm lines; print start taps at 180C
after a brush wipe (tools/zband.py, tools/papattern.py; files and notes in
gridfinity-toolbox/Edmonton/calibration/Polymaker_ASA/).
- First layer: Z band best at raw tap + 0.44-0.48 (owner) -> Edmonton tap_z_adjust -0.06.
- Flow: flow band 80-120% at tap + 0.46: lines join around 100%, squeeze out at 110-120% -> flow ratio stays 1.0.
- PA: patterns 0-0.08 at 30 mm/s / accel 3000 and 34 mm/s (12 mm3/s) / accel 10000: all tips looked the
  same (owner) -> PA stays 0.05. At the 12 mm3/s melt limit the 0.8's lines are slow and PA barely matters.
