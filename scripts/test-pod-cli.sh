#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT HUP INT TERM
pod="$temp/pod"
python3 -c 'import sys; sys.stdout.buffer.write(bytes(range(256))*32)' > "$temp/pages"
bin/pod "$pod" --admin new --nodes 3 >/dev/null
initial=$(bin/pod "$pod" --admin create 42 1 < "$temp/pages")
next=$(bin/pod "$pod" replicate "$initial" 3 --window hdm)
if bin/pod "$pod" read "$initial" > "$temp/stale" 2>/dev/null; then exit 1; fi
test ! -s "$temp/stale"
status=0
bin/pod "$pod" move "$next" 2 --cut lost-reply 2>"$temp/error" || status=$?
test "$status" = 3
recovered=$(bin/pod "$pod" --admin recover 42)
test "${recovered##*.}" = 3
bin/pod "$pod" read "$recovered" > "$temp/read"
cmp "$temp/pages" "$temp/read"
bin/pod "$pod" --admin inspect 42 | python3 -c 'import json, sys; g = json.load(sys.stdin); assert g["owner"] == 2 and g["mask"] == 0'
bin/pod "$pod" --admin revoke 42
test "$(bin/pod "$pod" --admin recover 42)" = revoked
bin/pod "$pod" --admin collect
echo "pod loss and recovery passed"
