//! A separately mounted workspace. All clients have exited and been reaped
//! before snapshot() walks this tree. Never return links or device nodes.
const std = @import("std");
const os = std.os.linux;
const max_file = 32 * 1024;
const max_path = 31 * 41;
const max_items = 31;
var reply: [max_items * (8 + max_path + max_file)]u8 = undefined;

pub fn attach() !bool {
    var dir = std.fs.openDirAbsolute("/project", .{}) catch |err| switch (err) {
        error.FileNotFound => return false,
        else => return err,
    };
    dir.close();
    const bind = 4096;
    const remount = 32;
    const nosuid = 2;
    const nodev = 4;
    const dst = "/rootfs/workspace";
    if (os.mount("/project", dst, null, bind, 0) != 0 or
        os.mount("none", dst, null, bind | remount | nosuid | nodev, 0) != 0)
        return error.Mount;
    return true;
}

pub fn snapshot() ![]const u8 {
    var directory = try std.fs.openDirAbsolute("/project", .{ .iterate = true });
    defer directory.close();
    var walk = try directory.walk(std.heap.page_allocator);
    defer walk.deinit();
    var count: u32 = 0;
    var stream = std.io.fixedBufferStream(&reply);
    const writer = stream.writer();
    while (try walk.next()) |entry| {
        if (count == max_items or entry.path.len > max_path or entry.basename.len > 40)
            return error.TooLarge;
        count += 1;
        try writer.writeInt(u32, @intCast(entry.path.len), .little);
        try writer.writeAll(entry.path);
        switch (entry.kind) {
            .directory => try writer.writeInt(u32, std.math.maxInt(u32), .little),
            .file => {
                const file = try entry.dir.openFile(entry.basename, .{});
                defer file.close();
                const size = try file.getEndPos();
                if (size > max_file) return error.TooLarge;
                try writer.writeInt(u32, @intCast(size), .little);
                const start = stream.pos;
                if (try file.readAll(reply[start .. start + size]) != size) return error.Short;
                stream.pos += size;
            },
            else => return error.WrongKind,
        }
    }
    return stream.getWritten();
}
