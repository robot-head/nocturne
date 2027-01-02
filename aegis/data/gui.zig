//! PID 1 variant linked with the guest Wayland service.
pub const wayland_enabled = true;

pub fn main() void {
    @import("init.zig").main();
}
