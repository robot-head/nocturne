//! Wayland input is only linked for the explicitly granted live seat.
pub const wayland_enabled = true;
pub const wayland_stream = true;
pub const wayland_seat = true;

pub fn main() void {
    @import("init.zig").main();
}
