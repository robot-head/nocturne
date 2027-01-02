//! Direct QEMU guest with a private, flow-controlled display port.
pub const wayland_enabled = true;
pub const wayland_stream = true;

pub fn main() void {
    @import("init.zig").main();
}
