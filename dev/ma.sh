#!/bin/bash
D="$(cd "$(dirname "$0")" && pwd)"
rm -f "$D/out.txt"
if [ -n "$1" ]; then cp "$1" "$D/cmd.tmp"; else cat > "$D/cmd.tmp"; fi
mv "$D/cmd.tmp" "$D/cmd.lua"
for i in $(seq 1 ${MAWAIT:-100}); do [ -f "$D/out.txt" ] && { cat "$D/out.txt"; echo; exit 0; }; sleep 0.1; done
echo "TIMEOUT (bridge not running?)"; rm -f "$D/cmd.lua"; exit 1
