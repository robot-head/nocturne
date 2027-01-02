//! Guest-local transport for the Vesper Wayland state machine. The
//! server runs in a separate process, with no terminal or workspace.
const std = @import("std");
const os = std.os.linux;
const interactive = @hasDecl(@import("root"), "wayland_seat");
const Region = extern struct { length: usize, capacity: usize, bytes: *anyopaque };
const View = extern struct { source: *Region, start: usize, length: usize };
extern fn vesper_wayland_step(words: *View, packet: *View, result: *View) u64;
extern fn vesper_wayland_input(words: *View, packet: *View, result: *View) u64;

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

    fn pop(self: *Channel) !i32 {
        if (self.used == 0) return error.Missing;
        const fd = self.pending[0];
        self.used -= 1;
        std.mem.copyForwards(i32, self.pending[0..self.used], self.pending[1..][0..self.used]);
        return fd;
    }

    fn take(self: *Channel, size: u64) !i32 {
        const fd = try self.pop();
        var meta: os.Stat = undefined;
        _ = try count(os.fstat(fd, &meta));
        if (!os.S.ISREG(meta.mode) or meta.size < size) return error.Pool;
        return fd;
    }
};

// A selection is a single approved text snapshot, never a source object
// or a host descriptor. All pipe endpoints stay inside the guest.
const Paste = struct {
    bytes: [4096]u8 = undefined,
    len: usize = 0,
    device: u32 = 0,

    fn clear(self: *Paste) void {
        @memset(self.bytes[0..self.len], 0);
        self.len = 0;
        self.device = 0;
    }

    fn publish(self: *Paste, socket: i32, device: u32, offer: u32) !void {
        const mime = "text/plain;charset=utf-8";
        var args = [_]u32{0} ** (1 + (mime.len + 4) / 4);
        args[0] = mime.len + 1;
        @memcpy(std.mem.sliceAsBytes(&args)[4..][0..mime.len], mime);
        self.device = device;
        try event(socket, device, 0, &.{offer});
        try event(socket, offer, 0, &args);
        try event(socket, device, 5, &.{offer});
    }

    fn deliver(self: *Paste, fd: i32, size: u32) !void {
        defer _ = os.close(fd);
        defer self.clear();
        if (self.device == 0 or size == 0 or size != self.len) return error.Offer;
        // PIPE_BUF on all three Linux targets is 4096. Issue one atomic
        // nonblocking write. A stalled client cannot hold the bridge.
        var meta: os.Stat = undefined;
        _ = try count(os.fstat(fd, &meta));
        if (!os.S.ISFIFO(meta.mode)) return error.Pipe;
        const flags = try count(os.fcntl(fd, os.F.GETFL, 0));
        if (flags & 3 != 1) return error.Pipe;
        const nonblock: u32 = @bitCast(os.O{ .NONBLOCK = true });
        _ = try count(os.fcntl(fd, os.F.SETFL, flags | nonblock));
        if (try count(os.write(fd, &self.bytes, self.len)) != self.len) return error.Short;
    }
};

fn present(fd: i32, output: i32, args: [9]u64) !void {
    const format: u32 = if (args[6] == 1) 0x34325258 else 0x34325241;
    const header = [_]u32{ @intCast(args[0]), @intCast(args[3]), @intCast(args[4]), format, 0, 0, 0, 0 };
    try write(output, std.mem.asBytes(&header));
    var rows: [65536]u8 = undefined;
    const width = args[3] * 4;
    const batch = if (args[5] == width) rows.len / width else 1;
    var i: usize = 0;
    while (i < args[4]) {
        // A client may truncate a pool after import. Never dereference a
        // mapping that could fault. Never return pitch padding to Glass.
        const count_rows = @min(args[4] - i, batch);
        const len = count_rows * width;
        const offset = args[2] + i * args[5];
        if (try count(os.pread(fd, &rows, len, @intCast(offset))) != len) return error.Short;
        try write(output, rows[0..len]);
        i += count_rows;
    }
}

fn keymap(socket: i32, keyboard: u32) !void {
    // This file comes from PID 1's private bridge root. It is the only
    // descriptor sent back to a client and is opened read-only.
    const map: i32 = @intCast(try count(os.open("keymap", .{ .CLOEXEC = true, .NOFOLLOW = true }, 0)));
    defer _ = os.close(map);
    var meta: os.Stat = undefined;
    _ = try count(os.fstat(map, &meta));
    if (!os.S.ISREG(meta.mode) or meta.size < 1 or meta.size > 16384) return error.Keymap;
    const rights = [_]u32{ 20, 0, os.SOL.SOCKET, 1, @intCast(map), 0 };
    const message = [_]u32{ keyboard, 16 << 16, 1, @intCast(meta.size) };
    const data = std.mem.asBytes(&message);
    const iov = [_]std.posix.iovec_const{.{ .base = data, .len = data.len }};
    const msg = os.msghdr_const{
        .name = null,
        .namelen = 0,
        .iov = &iov,
        .iovlen = 1,
        .control = &rights,
        .controllen = @sizeOf(@TypeOf(rights)),
        .flags = 0,
    };
    const n = try count(os.sendmsg(socket, &msg, os.MSG.NOSIGNAL));
    if (n == 0) return error.Closed;
    try write(socket, data[n..]);
}

fn readFull(output: i32, data: []u8) !void {
    var at: usize = 0;
    while (at < data.len) {
        const n = try count(os.read(output, data[at..].ptr, data.len - at));
        if (n == 0) return error.Closed;
        at += n;
    }
}

fn sendInput(socket: i32, state: *View, data: *[16]u8, output: i32, paste: *Paste) !void {
    var req: Region = undefined;
    var dst: Region = undefined;
    var args = [_]u64{0} ** 9;
    var packet = view(&req, data, data.len);
    var reply = view(&dst, &args, args.len);
    const action = vesper_wayland_input(state, &packet, &reply);
    if (action == 0) return error.Command;
    if (word(data) == 8) {
        const len = word(data[8..]);
        if (len == 0 or len > paste.bytes.len) return error.Offer;
        paste.clear();
        paste.len = len;
        try readFull(output, paste.bytes[0..len]);
        if (action == 1) return paste.clear();
        if (action != 8) return error.Offer;
        return paste.publish(socket, @intCast(args[0]), @intCast(args[1]));
    }
    if (action == 1) return;
    const surface: u32 = @intCast(args[0]);
    const keyboard: u32 = @intCast(args[1]);
    const pointer: u32 = @intCast(args[2]);
    const serial: u32 = @intCast(args[3]);
    const time: u32 = @intCast(args[4]);
    const a: u32 = @intCast(args[5]);
    const b: u32 = @intCast(args[6]);
    const flags = args[8];
    var flush = false;
    switch (action) {
        2, 7 => {
            if (action == 2 and a == 0 and paste.device != 0) {
                try event(socket, paste.device, 5, &.{0});
                paste.clear();
            }
            if (a == 0 and flags & 2 != 0) {
                if (flags & 8 != 0) try event(socket, pointer, 3, &.{ serial, time, 272, 0 });
                try event(socket, pointer, 1, &.{ serial, surface });
                flush = true;
            }
            if (action == 2 and keyboard != 0) {
                if (a == 1 and flags & 1 == 0) {
                    try event(socket, keyboard, 1, &.{ serial, surface, 0 });
                    try event(socket, keyboard, 4, &.{ serial, 0, 0, 0, 0 });
                } else if (a == 0 and flags & 1 != 0) {
                    try event(socket, keyboard, 2, &.{ serial, surface });
                }
            }
        },
        3 => {
            if (flags & 2 == 0) {
                try event(socket, pointer, 0, &.{ serial, surface, a << 8, b << 8 });
            } else {
                try event(socket, pointer, 2, &.{ time, a << 8, b << 8 });
            }
            flush = true;
        },
        4 => {
            try event(socket, pointer, 3, &.{ serial, time, a, b });
            flush = true;
        },
        5 => {
            try event(socket, pointer, 4, &.{ time, a, b << 8 });
            flush = true;
        },
        6 => {
            if (b != 0) try event(socket, keyboard, 4, &.{ serial, b, 0, 0, 0 });
            try event(socket, keyboard, 3, &.{ serial, time, a, 1 });
            try event(socket, keyboard, 3, &.{ serial, time, a, 0 });
            if (b != 0) try event(socket, keyboard, 4, &.{ serial, 0, 0, 0, 0 });
        },
        else => return error.Command,
    }
    if (flush and args[7] >= 5) try event(socket, pointer, 5, &.{});
}

// A complete frame is one credit. Input never releases a pending buffer.
fn advance(socket: i32, output: i32, state: *View, paste: *Paste, waiting: bool) !?u32 {
    while (true) {
        var data: [16]u8 = undefined;
        try readFull(output, data[0..8]);
        switch (word(&data)) {
            0 => return null,
            1 => if (waiting) return word(data[4..]) else return error.Unexpected,
            else => {
                if (!interactive) return error.Command;
                try readFull(output, data[8..]);
                try sendInput(socket, state, &data, output, paste);
                if (!waiting) return 0;
            },
        }
    }
}

fn inputReady(socket: i32, output: i32) !bool {
    var fds = [_]os.pollfd{
        .{ .fd = socket, .events = os.POLL.IN, .revents = 0 },
        .{ .fd = output, .events = os.POLL.IN, .revents = 0 },
    };
    _ = try count(os.poll(&fds, fds.len, -1));
    return fds[1].revents != 0;
}

fn closeWindow(socket: i32, top: u32) !void {
    try event(socket, top, 1, &.{});
    // A client may flush wl_buffer.destroy while dispatching release.
    // Closing with unread requests resets a UNIX stream before the peer
    // gets the close event. Drain only the bounded teardown traffic.
    var fds = [_]os.pollfd{.{ .fd = socket, .events = os.POLL.IN, .revents = 0 }};
    var data: [4096]u8 = undefined;
    for (0..16) |_| {
        if (try count(os.poll(&fds, 1, 1000)) == 0) return error.Teardown;
        if (try count(os.read(socket, &data, data.len)) == 0) return;
    }
    return error.Teardown;
}

pub fn serve(socket: i32, output: i32, comptime streaming: bool) !void {
    var stream = Channel{ .socket = socket };
    var paste = Paste{};
    var handles = [_]i32{-1} ** 128;
    var words = [_]u64{0} ** 1024;
    var packet: [4096]u8 = undefined;
    var args = [_]u64{0} ** 9;
    var a: Region = undefined;
    var b: Region = undefined;
    var c: Region = undefined;
    var state = view(&a, &words, words.len);
    var result = view(&c, &args, args.len);
    if (interactive) words[8] = 1;
    var top: u32 = 0;
    while (true) {
        if (interactive and top != 0 and try inputReady(socket, output)) {
            if (try advance(socket, output, &state, &paste, false) == null) {
                try closeWindow(socket, top);
                return;
            }
            continue;
        }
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
                try advertise(socket, arg, 3, "xdg_wm_base", 2);
                if (interactive) {
                    try advertise(socket, arg, 4, "wl_seat", 6);
                    try advertise(socket, arg, 5, "wl_data_device_manager", 3);
                }
            },
            4 => {
                try event(socket, arg, 0, &.{0});
                try event(socket, arg, 0, &.{1});
            },
            5 => handles[arg] = try stream.take(args[2]),
            6 => handles[arg] = @intCast(try count(os.dup(handles[id]))),
            7 => {
                if (id == paste.device) paste.clear();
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
                if (streaming) {
                    const len: u32 = @intCast(32 + 4 * args[3] * args[4]);
                    try write(output, std.mem.asBytes(&len));
                }
                try present(handles[arg], output, args);
                top = @intCast(args[7]);
                const tick = if (streaming) try advance(socket, output, &state, &paste, true) else null;
                try event(socket, arg, 0, &.{});
                if (tick) |time| {
                    const callback: u32 = @intCast(args[8]);
                    if (callback != 0) {
                        try event(socket, callback, 0, &.{time});
                        try event(socket, 1, 1, &.{callback});
                    }
                    continue;
                }
                try closeWindow(socket, top);
                return;
            },
            10 => {
                try event(socket, arg, 0, &.{3});
                if (args[2] >= 2) try event(socket, arg, 1, &.{ 9, 0x74636f4e, 0x656e7275, 0 });
            },
            11 => {
                try keymap(socket, arg);
                if (args[2] >= 4) try event(socket, arg, 5, &.{ 0, 0 });
            },
            12 => try paste.deliver(try stream.pop(), arg),
            13 => _ = os.close(try stream.pop()),
            14 => paste.clear(),
            else => return error.Request,
        }
    }
}
