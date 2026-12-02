# Polymaker Panchroma Matte PLA, Cotton White, 1.75 mm, 1 kg (Edmonton, 0.2 mm nozzle)

For fine dollhouse parts (switches, fixtures, doorknobs). Polymaker: 190–230 °C, bed 25–60 °C, fan on
(full), up to 24 mm³/s on a 0.4 nozzle, dry 55 °C 6 h if needed; slightly more abrasive than plain PLA.

Status: **temperature chosen (215 °C)**; overhang speed, pressure advance and flow still to calibrate on
the 0.2 mm nozzle.

| Setting | Value | How it was found |
|---|---|---|
| Nozzle temperature | **215 °C** (first layer too) | 0.2-nozzle Orca temp tower 215→190 °C on a raft, 0.08 mm layers, slicer retraction + wipe, part fan 50% (2026-12-02): 215 looked best. 230 °C discoloured the filament on slow prints; fast prints jammed (0.2 nozzle) |
| Bed | 60 °C | Polymaker 25–60 |
| Part fan | 100% (overhangs too) | Overhangs failed on the tower at 50% fan (fan was capped to protect the heater at 230 °C; at 215 °C there is more headroom) |
| Max volumetric speed | 2.5 mm³/s | 0.2 mm nozzle (the 24 mm³/s figure is for 0.4) |
| Retraction | slicer 0.5 mm @ 35/30, 1.5 mm wipe (70% before), z-hop 0.2 | Blobbing on the tower with firmware retraction; set in the printer profile `Voron 2.4 300 0.2 Slicer Retraction` |
| Pressure advance | 0.04 (not yet calibrated for 0.2) | carried over from the 0.4-nozzle PLA profiles |
| Overhang speed | to do | see the overhang test |

Hotend notes: K1-style high-temperature kit in the V6 heatbreak: 60 W heater, NTC 100K B3950 thermistor
(Klipper `Generic 3950`), PID 47.396/4.861/115.529 at 240 °C; the silicone sock was torn (patched, new one
ordered). At 230 °C the heater needed 46/64/93% power with the part fan at 0/50/100%.

OrcaSlicer presets: printer `Voron 2.4 300 0.2 Slicer Retraction`, process `Voron 0.08mm PLA 0.2`,
filament `Voron PLA Panchroma Matte White`.
