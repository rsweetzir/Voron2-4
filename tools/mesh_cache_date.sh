#!/bin/sh
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
# Runs on the printer's Pi from cron (@reboot and hourly). Klipper macros have no clock, so this
# writes today's date (YYYYMMDD) into save_variables 'mesh_cache_date' for the mesh cache
# (_ADAPTIVE_MESH in shared/print_flow.cfg: meshes are reused only on the day they were scanned).
# It also moves the printer-<date>.cfg copies that every SAVE_CONFIG leaves in config/ (the mesh
# cache saves after prints) into config/backups/save_config/ once they are a day old.
# Install on the Pi:  install -m 755 mesh_cache_date.sh ~/bin/
#   crontab: @reboot sleep 60; ~/bin/mesh_cache_date.sh   and   7 * * * * ~/bin/mesh_cache_date.sh
MOON=${MOON:-http://localhost:7125}
CFG=${CFG:-$HOME/printer_data/config}
today=$(date +%Y%m%d)
i=0
while [ $i -lt 30 ]; do                       # Klipper may still be starting after a reboot
    state=$(curl -s -m 5 "$MOON/printer/info" | sed -n 's/.*"state": *"\([a-z]*\)".*/\1/p')
    if [ "$state" = ready ]; then
        cur=$(curl -s -m 5 "$MOON/printer/objects/query?save_variables" | sed -n 's/.*"mesh_cache_date": *\([0-9]*\).*/\1/p')
        [ "$cur" = "$today" ] && break
        curl -s -m 10 -X POST "$MOON/printer/gcode/script?script=SAVE_VARIABLE%20VARIABLE=mesh_cache_date%20VALUE=$today" >/dev/null
        break
    fi
    i=$((i + 1)); sleep 10
done
mkdir -p "$CFG/backups/save_config"
find "$CFG" -maxdepth 1 -name 'printer-[0-9]*_[0-9]*.cfg' -mtime +0 -exec mv {} "$CFG/backups/save_config/" \;
