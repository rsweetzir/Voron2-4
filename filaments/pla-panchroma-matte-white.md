# Polymaker Panchroma Matte PLA, Cotton White, 1.75 mm, 1 kg (Edmonton, 0.2 mm nozzle)

For fine dollhouse parts (switches, fixtures, doorknobs). Polymaker: 190–230 °C, bed 25–60 °C, fan on
(full), up to 24 mm³/s on a 0.4 nozzle, dry 55 °C 6 h if needed; slightly more abrasive than plain PLA.

Status: **temperature (215 °C), overhang speeds, flow (94 %) and max volumetric speed (6 mm³/s) chosen**;
bridge speed still to calibrate (190C: max volumetric 5 mm³/s, PA 0.045, 2026-12-04).

| Setting | Value | How it was found |
|---|---|---|
| Nozzle temperature | **215 °C** (first layer too) | 0.2-nozzle Orca temp tower 215→190 °C on a raft, 0.08 mm layers, slicer retraction + wipe, part fan 50% (2026-12-02): 215 looked best. 230 °C discoloured the filament on slow prints; fast prints jammed (0.2 nozzle) |
| Bed | 60 °C | Polymaker 25–60 |
| Part fan | 100% (overhangs too) | Overhangs failed on the tower at 50% fan (fan was capped to protect the heater at 230 °C; at 215 °C there is more headroom) |
| Extruder | rotation_distance 22.679 confirmed | 100 mm fed at 215 °C, 0.5 mm/s: exactly 100 mm (2026-12-03), no clicking |
| Flow ratio | **0.94** (provisional) | 16-square grid (tools/flowgrid.py, 74-104 %, 1 bottom + 8 gyroid 50 % + 5 top, 0.08 mm, 2026-12-03): 74-80 % open; 84, 86, 90, 94, 98-102 % closed; but 88, 92, 96 % had open grids between smooth neighbours (intermittent dropouts, worst in the right column), so the lowest-smooth rule (84 %) was not trusted; 94 % = start of the mostly-smooth run. Earlier 8-square test (92-106 %) unreadable (label dots too thin) |
| Max volumetric speed | **6 mm³/s** | E-shaped spiral single wall (tools/flowspiral.py, 0.08 mm layers, 2026-12-03): 0.22 mm lines 1→5 mm³/s and 0.30 mm lines 4→7 mm³/s both clean to the top (limited by the 300 mm/s max velocity, not the hotend); heater ≤ 87 %, temperature held 214.8-214.9 °C. Matte finish turns slightly translucent/glossier as flow rises |
| Retraction | slicer 0.5 mm @ 35/30, 1.5 mm wipe (70% before), z-hop 0.2 | Blobbing on the tower with firmware retraction; set in the printer profile `Voron 2.4 300 0.2 Slicer Retraction` |
| Pressure advance | **0.045** (2026-12-04, 190C) | 190C chevron pattern 0.03-0.07 (Panchroma_Matte_White_PA_pattern_0.2nozzle_0.08_190C_0.03-0.07.gcode, 100 mm/s, accel 3000, flow 94%): chevron 7 = 0.045 best (owner); a small PA wave had shown on the 190C max-flow spiral at 0.05. Before that, at 215C, 0.05 (2026-12-03): Was 0.04, carried over from the 0.4-nozzle PLA profiles; the speed-test wall showed a vertical stripe moving ~9 mm further from the corner as speed rose, so PA was off. Tower 0-0.12 (Panchroma_Matte_White_PA_tower_0.2nozzle_0.08_215C_0-0.12.gcode): corner grooves stop at about 0.05; top third (0.08+) grooved. Chevron pattern 0.03-0.07, 100 mm/s, accel 3000 (Panchroma_Matte_White_PA_pattern_0.2nozzle_0.08_215C_0.03-0.07.gcode): 0.03-0.035 tips slightly rounded, 0.045-0.0525 sharp and even, from about 0.0575 the three lines separate after the tip (too much). Set in the filament start G-code. |
| Overhang speed | 20 / 15 / 10 / 8 mm/s (Orca's 1/4 / 2/4 / 3/4 / 4/4 overhang groups) | Overhang speed test 2026-12-02 (fins 40/50/60/70 deg, bands 5-25 mm/s, 215 C, fan 100%): 40-50 deg clean up to 15 mm/s, rough from 20; 60 deg best at 10 (15 borderline); 70 deg droops at every speed, even 5 mm/s, so design out or support anything that steep. At 0.08 mm layers and 0.22 mm lines 40-50 deg fall in Orca's 2/4 group, 60 deg in 3/4, 70 deg in 4/4 |

Hotend notes: K1-style high-temperature kit in the V6 heatbreak: 60 W heater, NTC 100K B3950 thermistor
(Klipper `Generic 3950`), PID 47.396/4.861/115.529 at 240 °C; the silicone sock was torn (patched, new one
ordered). At 230 °C the heater needed 46/64/93% power with the part fan at 0/50/100%.

OrcaSlicer presets: printer `Voron 2.4 300 0.2 Slicer Retraction`, process `Voron 0.08mm PLA 0.2`,
filament `Voron PLA Panchroma Matte White`.

## Seam ooze and retraction (2026-12-04)

The large seam was ooze/stringing, built up as hairs at the seam on every travel. Two 10 mm towers 40 mm apart (`tools/retracttower.py`), 0.08 mm layers, PA 0.05, flow 94%:

| Test | Result |
|---|---|
| 215C, retract length 0.2-1.2 mm @ 35 mm/s, no wipe | hair columns full height, no change with length |
| retract 0.6 mm @ 40 + 1.5 mm wipe, temp 220 -> 200C | hairs at every band, perhaps slightly less at 200-205 |
| 215C, retract 0.8 mm, speed 20-70 mm/s, no wipe | hairs full height |
| **190C**, retract 0.8 mm, speed 20-70 mm/s, no wipe | **clean at every speed** |

Found on the way: Klipper's derived extrude-only limits (79.8 mm/s, 798 mm/s^2) capped a 0.6 mm retract at ~22 mm/s; now max_extrude_only_velocity 120 / accel 5000 in ebb_extruder.cfg. The filament was not wet (sealed bag -> dryer, 22% RH, no popping) and the nozzle does not leak.

Set: nozzle 190C, first layer 195C; retraction stays 0.5 mm @ 35 mm/s (speed made no difference). Max volumetric lowered 6 -> 3 mm^3/s until it is re-measured at 190C (6 was measured at 215C).

**2026-12-04, 190C max flow:** E-spiral 0.22 mm lines 1->5 mm^3/s (Panchroma_Matte_White_maxflow_E_spiral_0.2nozzle_0.08_190C_1-5mm3s.gcode) ran clean to the top, so max volumetric is **5 mm^3/s** (the highest measured at 190C; the real limit may be higher, untested). A small pressure-advance wave was still visible: PA 0.05 was tuned at 215C, re-checked at 190C: 0.045 (chevron 7 of the 190C pattern). Open question: the hotend uses the Generic 3950 curve since 2026-12-02; if it reads low, the real nozzle temperature is higher than set, which would also explain the ooze at 'only' 200-215C.

## 0.8 nozzle (2026-12-06)

One filament profile for both nozzles (owner): PA stays **0.045**. The 0.8 chevron pattern (PA 0-0.08, 0.4 mm
layers, 0.88 mm lines, 30 mm/s = 10.6 mm³/s, 210 °C, `Panchroma_Matte_White_PA_pattern_0.8nozzle_0.4_210C_0-0.08.gcode`)
was only seen in a distant photo: PA 0-0.01 tips slightly round, no notch anywhere up to 0.08, so 0.045 is
inside the good range but not pinned down. Re-test with close-up photos if 0.8 corners bulge or gap.
The profile's 5 mm³/s cap and 190 °C come from the 0.2 tests: on the 0.8 they hold prints to ~14 mm/s.
