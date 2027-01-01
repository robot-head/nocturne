#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT HUP INT TERM
pod="$temp/pod"
python3 -c 'import sys; sys.stdout.buffer.write(bytes(range(256))*32)' > "$temp/pages"
bin/pod "$pod" --admin new --nodes 3 >/dev/null
initial=$(bin/pod "$pod" --admin create 42 1 < "$temp/pages")
next=$(bin/pod "$pod" replicate "$initial" 3 --window hdm --trace "$temp/exchange" 2>"$temp/root")
bin/pod "$temp/exchange" audit "$(cat "$temp/root")" |
    python3 -c 'import json, sys; g = json.load(sys.stdin); assert g["state"]["replica"] == 3 and g["outcome"] == 0'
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
status=0
bin/pod "$pod" move "$recovered" 3 --cut persisted 2>"$temp/error" || status=$?
test "$status" = 3
if bin/pod "$pod" reconcile --ticks 1 2>/dev/null; then exit 1; fi
bin/pod "$pod" --admin reconcile --ticks 1 |
    python3 -c 'import json,sys; r=json.load(sys.stdin); assert r["pending_repairs"] == 4 and r["serviced"] == [42]'
bin/pod "$pod" --admin reconcile --ticks 42 |
    python3 -c 'import json,sys; r=json.load(sys.stdin); assert r["desired_epoch"] == r["observed_epoch"] and r["serviced"] == [42]*4'
bin/pod "$pod" --admin inspect 42 | python3 -c 'import json,sys; assert json.load(sys.stdin)["owner"] == 3'
bin/pod "$pod" --admin revoke 42
test "$(bin/pod "$pod" --admin recover 42)" = revoked
bin/pod "$pod" --admin collect
echo "pod loss and recovery passed"
if bin/pod "$pod" pipe-open 55 1 --service examples/vesh/slow.vesh 2>/dev/null; then exit 1; fi
lease=$(bin/pod "$pod" --admin pipe-open 55 1 --service examples/vesh/slow.vesh --capacity 1)
if bin/pod "$pod" pipe-stage "$lease" --offset 0 --rows 0 < "$temp/pages" 2>/dev/null; then exit 1; fi
lease=$(printf '1,2,80,4,5,6\r\n2,3,50,4,5,6' |
    bin/pod "$pod" pipe-stage "$lease" --offset 0 --rows 0 --final)
lease=$(bin/pod "$pod" move "$lease" 2 --window hdm)
status=0
bin/pod "$pod" pipe-step "$lease" --cut before-persist 2>"$temp/error" || status=$?
test "$status" = 3
test "$(bin/pod "$pod" --admin recover 55)" = "$lease"
bin/pod "$pod" pipe-status "$lease" |
    python3 -c 'import json,sys; s=json.load(sys.stdin); assert s["result"] is None and s["pages"] == 0'
status=0
bin/pod "$pod" pipe-step "$lease" --cut lost-reply 2>"$temp/error" || status=$?
test "$status" = 3
if bin/pod "$pod" pipe-step "$lease" 2>/dev/null; then exit 1; fi
done_pipe=$(bin/pod "$pod" --admin recover 55)
bin/pod "$pod" pipe-status "$done_pipe" |
    python3 -c 'import json,sys; s=json.load(sys.stdin); assert s["result"] == {"count":2,"sum":130} and s["pages"] == 1'
echo "pod pipe reduction and recovery passed"
job=$(bin/pod "$pod" --admin start 73 1 <pod/examples/sum.ves)
active=$(bin/pod "$pod" step "$job" --budget 24 | python3 -c 'import json, sys; print(json.load(sys.stdin)["lease"])')
moved=$(bin/pod "$pod" move "$active" 2)
bin/pod "$pod" record "$moved" "$temp/debug" --budget 1024 <pod/examples/sum.ves > "$temp/final"
python3 - "$temp" <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, "scripts")
from chronicle import Trace
folder = Path(sys.argv[1])
result = json.loads((folder/"final").read_bytes())
trace = Trace.load(Path("pod/examples/sum.ves").read_bytes(), (folder/"debug").read_bytes(),
                   bytes.fromhex(result["trace"]))
assert not trace.assertions() and trace.events[0].capsule == 2
assert result["frame"]["word"] == 42 and result["frame"]["status"] == 2
print(f"migrated Vesper word task used {result['frame']['ticks']} instructions")
PY
