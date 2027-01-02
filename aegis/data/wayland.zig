//! Guest-local transport for the Vesper Wayland state machine. The
//! server runs in a separate process, with no terminal or workspace.
const std = @import("std");
const os = std.os.linux;
const Region = extern struct { length: usize, capacity: usize, bytes: *anyopaque };
const View = extern struct { source: *Region, start: usize, length: usize };
extern fn vesper_wayland_step(words: *View, packet: *View, result: *View) u64;

fn view(region: *Region, data: anytype, n: usize) View {
    region.* = .{ .length = n, .capacity = n, .bytes = @ptrCast(data) };
    return .{ .source = region, .start = 0, .length = n };
}

fn count(value: usize) !usize {
    if (os.E.init(value) != .SUCCESS) return error.System;
    return value;
}

fn write(fd: i32, bytes: []const u8) !void {
    var rest = bytes;
    while (rest.len != 0) {
        const n = try count(os.write(fd, rest.ptr, rest.len));
        if (n == 0) return error.Short;
        rest = rest[n..];
    }
}

fn event(fd: i32, id: u32, opcode: u16, args: []const u32) !void {
    var data: [16]u32 = undefined;
    const len: u32 = @intCast(2 + args.len);
    data[0] = id;
    data[1] = (len << 18) | opcode;
    @memcpy(data[2..len], args);
    try write(fd, std.mem.sliceAsBytes(data[0..len]));
}

fn advertise(fd: i32, id: u32, name: u32, interface: []const u8, version: u32) !void {
    var args = [_]u32{0} ** 10;
    const last = 2 + (interface.len + 4) / 4;
    args[0] = name;
    args[1] = @intCast(interface.len + 1);
    @memcpy(std.mem.sliceAsBytes(&args)[8..][0..interface.len], interface);
    args[last] = version;
    try event(fd, id, 0, args[0 .. last + 1]);
}

fn word(data: []const u8) u32 {
    return std.mem.readInt(u32, data[0..4], .little);
}

// SCM_RIGHTS descriptors are ordered independently of request boundaries.
// Keep a bounded FIFO across partial reads. On rejection the server exits,
// closing all received descriptors even for truncated ancillary data.
const Channel = struct {
    socket: i32,
    pending: [16]i32 = undefined,
    used: usize = 0,

    fn receive(self: *Channel, bytes: []u8) !void {
        var rest = bytes;
        while (rest.len != 0) {
            var ancillary: [80]u8 align(8) = undefined;
            var iov = [_]std.posix.iovec{.{ .base = rest.ptr, .len = rest.len }};
            var msg = os.msghdr{
                .name = null,
                .namelen = 0,
                .iov = &iov,
                .iovlen = 1,
                .control = &ancillary,
                .controllen = ancillary.len,
                .flags = 0,
            };
            const n = try count(os.recvmsg(self.socket, &msg, os.MSG.CMSG_CLOEXEC));
            if (n == 0) return error.Closed;
            if (msg.flags & (os.MSG.CTRUNC | os.MSG.TRUNC) != 0) return error.Truncated;
            const size = msg.controllen;
            if (size != 0) {
                if (size < 20 or size > ancillary.len) return error.Ancillary;
                const len = std.mem.readInt(u64, ancillary[0..8], .little);
                if (len < 20 or len > size or (len + 7) & ~@as(u64, 7) != size or len % 4 != 0 or
                    word(ancillary[8..]) != os.SOL.SOCKET or word(ancillary[12..]) != 1)
                    return error.Ancillary;
                var at: usize = 16;
                while (at < len) : (at += 4) {
                    if (self.used == self.pending.len) return error.Limit;
                    self.pending[self.used] = @intCast(word(ancillary[at..]));
                    self.used += 1;
                }
            }
            rest = rest[n..];
        }
    }

    fn take(self: *Channel, size: u64) !i32 {
        if (self.used == 0) return error.Missing;
        const fd = self.pending[0];
        self.used -= 1;
        std.mem.copyForwards(i32, self.pending[0..self.used], self.pending[1..][0..self.used]);
        var meta: os.Stat = undefined;
        _ = try count(os.fstat(fd, &meta));
        if (!os.S.ISREG(meta.mode) or meta.size < size) return error.Pool;
        return fd;
    }
};

fn present(fd: i32, output: i32, args: [9]u64) !void {
    const format: u32 = if (args[6] == 1) 0x34325258 else 0x34325241;
    const header = [_]u32{ @intCast(args[0]), @intCast(args[3]), @intCast(args[4]), format, 0, 0, 0, 0 };
    try write(output, std.mem.asBytes(&header));
    var row: [2048 * 4]u8 = undefined;
    const len = args[3] * 4;
    for (0..args[4]) |i| {
        // A client may truncate a pool after import. Never dereference a
        // mapping that could fault. Never return pitch padding to Glass.
        const offset = args[2] + i * args[5];
        if (try count(os.pread(fd, &row, len, @intCast(offset))) != len) return error.Short;
        try write(output, row[0..len]);
    }
}

pub fn serve(socket: i32, output: i32) !void {
    var stream = Channel{ .socket = socket };
    var handles = [_]i32{-1} ** 128;
    var words = [_]u64{0} ** 1024;
    var packet: [4096]u8 = undefined;
    var args = [_]u64{0} ** 9;
    var a: Region = undefined;
    var b: Region = undefined;
    var c: Region = undefined;
    var state = view(&a, &words, words.len);
    var result = view(&c, &args, args.len);
    while (true) {
        try stream.receive(packet[0..8]);
        const size = word(packet[4..]) >> 16;
        if (size < 8 or size > packet.len or size % 4 != 0) return error.Size;
        try stream.receive(packet[8..size]);
        var msg = view(&b, &packet, size);
        const action = vesper_wayland_step(&state, &msg, &result);
        const id: u32 = @intCast(args[0]);
        const arg: u32 = @intCast(args[1]);
        switch (action) {
            1 => {},
            2 => {
                try event(socket, arg, 0, &.{1});
                try event(socket, 1, 1, &.{arg});
            },
            3 => {
                try advertise(socket, arg, 1, "wl_compositor", 4);
                try advertise(socket, arg, 2, "wl_shm", 1);
                try advertise(socket, arg, 3, "xdg_wm_base", 1);
            },
            4 => {
                try event(socket, arg, 0, &.{0});
                try event(socket, arg, 0, &.{1});
            },
            5 => handles[arg] = try stream.take(args[2]),
            6 => handles[arg] = @intCast(try count(os.dup(handles[id]))),
            7 => {
                if (handles[id] != -1) _ = os.close(handles[id]);
                handles[id] = -1;
                try event(socket, 1, 1, &.{id});
            },
            8 => {
                try event(socket, @intCast(args[2]), 0, &.{ 0, 0, 0 });
                try event(socket, arg, 0, &.{1});
            },
            9 => {
                if (stream.used != 0) return error.Ancillary;
                try present(handles[arg], output, args);
                try event(socket, arg, 0, &.{});
                try event(socket, @intCast(args[7]), 1, &.{});
                return;
            },
            else => return error.Request,
        }
    }
}
