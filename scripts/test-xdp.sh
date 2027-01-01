#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
sh scripts/vesper-source.sh
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
for name in ingress checksum; do
    "$vesper" build "drivers/xdp/$name.ves" --target bpf --simple -o "$scratch/$name.o"
    "$vesper" ebpf check "$scratch/$name.o" --stack-budget 512 --disassemble > "$scratch/$name.out"
    grep 'worst case .* of 512 byte budget (ok)' "$scratch/$name.out"
done
# A byte-swapped EtherType, reservation, commit and discard must all survive emission.
grep -q 'op: Add, .*src: Imm(18)' "$scratch/ingress.out"
grep -q 'Endian { kind: ToBe, bits: 16' "$scratch/ingress.out"
for helper in 131 132 133; do
    grep -q "Call(Helper($helper))" "$scratch/ingress.out"
done
grep -q 'Call(Helper(181))' "$scratch/checksum.out"

if "$vesper" ebpf check "$scratch/ingress.o" --stack-budget 32 > "$scratch/limit" 2>&1; then
    echo "incorrectly accepted low eBPF stack limit" >&2
    exit 1
fi
grep -q 'silicon.stack.budget_exceeded' "$scratch/limit"
sed 's/Alerts::discard(sink slot);/return XdpAction::Drop;/' drivers/xdp/ingress.ves > "$scratch/leak.ves"
if "$vesper" build "$scratch/leak.ves" --target bpf --simple -o "$scratch/leak.o" > "$scratch/error" 2>&1; then
    echo "accepted an abandoned ring reservation" >&2
    exit 1
fi
grep -q "E0302.*linear value 'slot'" "$scratch/error"
echo "rejected insufficient stack and a leaked XDP alert"

check_package tests/xdp
mkdir "$scratch/tests"
ln -s "$root/build" "$scratch/build"
cp -R tests/xdp "$scratch/tests/"
python3 scripts/xdp.py "$scratch/ingress.o" "$scratch/checksum.o" >> "$scratch/tests/xdp/src/lib.ves"
native_package "$scratch/tests/xdp"
echo "replayed both XDP ELF sections and inspected the final ring headers and records"
