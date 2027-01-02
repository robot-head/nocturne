// One bounded storage grant and one readback buffer per queue.
// All arithmetic is modulo 2^32. No shader or pointer crosses the ABI.
struct Input {
    magic: u32,
    sequence: u32,
    operation: u32,
    width: u32,
    values: array<u32>,
}

@group(0) @binding(0) var<storage, read> data: Input;
@group(0) @binding(1) var<storage, read_write> result: array<u32>;
var<workgroup> sums: array<u32, 256>;

// Exclusive prefix offsets for tile binning. A lane owns at most 16
// consecutive elements. Scan the lane sums, then expand each run.
@compute @workgroup_size(256)
fn scan(@builtin(local_invocation_index) lane: u32) {
    let run = (data.width + 255u) / 256u;
    let start = lane * run;
    let end = min(start + run, data.width);
    var total = 0u;
    for (var i = start; i < end; i++) {
        total += data.values[i];
    }
    sums[lane] = total;
    for (var stride = 1u; stride < 256u; stride *= 2u) {
        workgroupBarrier();
        var earlier = 0u;
        if (lane >= stride) {
            earlier = sums[lane - stride];
        }
        workgroupBarrier();
        sums[lane] += earlier;
    }
    var offset = sums[lane] - total;
    for (var i = start; i < end; i++) {
        result[i] = offset;
        offset += data.values[i];
    }
}

// Two row-major NxN unsigned matrices. The trusted host controls N.
@compute @workgroup_size(8, 8)
fn product(@builtin(global_invocation_id) id: vec3<u32>) {
    let n = data.width;
    if (id.x >= n || id.y >= n) { return; }
    var total = 0u;
    for (var i = 0u; i < n; i++) {
        total += data.values[id.y*n+i] * data.values[n*n+i*n+id.x];
    }
    result[id.y*n+id.x] = total;
}
