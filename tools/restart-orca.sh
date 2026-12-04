#!/bin/sh
# SPDX-License-Identifier: MIT  (c) 2026 The Voron2-4 authors, see LICENSE
# Reload OrcaSlicer after preset changes in orca/: copy the presets in (install-orca-presets.sh),
# quit Orca politely and start it again. Orca only reads user presets at startup.
# Never force-quits: if Orca has an unsaved project it shows its save dialog and stays open;
# this script then stops and says so, so no work is lost.
set -e
"$(dirname "$0")/install-orca-presets.sh"
if pgrep -xq OrcaSlicer; then
    osascript -e 'tell application "OrcaSlicer" to quit' >/dev/null 2>&1 || true
    i=0
    while pgrep -xq OrcaSlicer; do
        i=$((i + 1))
        if [ $i -ge 30 ]; then
            echo "OrcaSlicer did not quit within 30 s (unsaved project / save dialog?). Not restarted." >&2
            exit 1
        fi
        sleep 1
    done
fi
open -a OrcaSlicer
echo "OrcaSlicer restarted with the presets from orca/."
