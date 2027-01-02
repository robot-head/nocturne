//! Minimal PID 1 in the *guest* Linux initramfs. No shell, libc,
//! dynamic loader, filesystem shares or capabilities from the host.
const std = @import("std");
const workspace = @import("workspace.zig");
const gui = @hasDecl(@import("root"), "wayland_enabled");
const streaming = @hasDecl(@import("root"), "wayland_stream");
const max_pixels = 4 << 20;
const os = std.os.linux;
const Str = [*:0]const u8;
const max_output = 1 << 20;
const max_vec = 1024;
const bind_mount = 4096;
const rdonly = 1;
const nosuid = 2;
const nodev = 4;
const remount = 32;

fn finish() noreturn {
    _ = os.tcdrain(1);
    _ = os.reboot(.MAGIC1, .MAGIC2, .POWER_OFF, null);
    _ = os.reboot(.MAGIC1, .MAGIC2, .RESTART, null);
    os.exit(127);
}

fn stop(reason: []const u8) noreturn {
    _ = os.write(2, reason.ptr, reason.len);
    if (os.getpid() != 1) os.exit(126);
    finish();
}

fn checked(rc: usize, reason: []const u8) usize {
    if (os.E.init(rc) != .SUCCESS) stop(reason);
    return rc;
}

fn send(data: []const u8) void {
    var off: usize = 0;
    while (off < data.len) {
        const n = checked(os.write(1, data[off..].ptr, data.len - off), "serial");
        if (n == 0) finish();
        off += n;
    }
}

fn sendFile(fd: i32, len: usize) void {
    var buf: [8192]u8 = undefined;
    _ = checked(os.lseek(fd, 0, 0), "rewind");
    var left = len;
    while (left != 0) {
        const n = checked(os.read(fd, &buf, @min(left, buf.len)), "read");
        if (n == 0) finish();
        send(buf[0..n]);
        left -= n;
    }
}

fn string(buf: *[]const u8) Str {
    const end = std.mem.indexOfScalar(u8, buf.*, 0) orelse stop("string");
    const s = buf.*[0..end :0];
    buf.* = buf.*[end + 1 ..];
    return s.ptr;
}

fn limit(tag: os.rlimit_resource, value: usize) void {
    _ = checked(os.setrlimit(tag, &.{ .cur = value, .max = value }), "rlimit");
}

fn isolate(root: Str, uid: u32, gid: u32) void {
    _ = checked(os.chroot(root), "chroot");
    _ = checked(os.chdir("/"), "root");
    _ = checked(os.setgroups(0, &.{}), "groups");
    _ = checked(os.setgid(gid), "gid");
    _ = checked(os.setuid(uid), "uid");
    _ = checked(os.prctl(@intFromEnum(os.PR.SET_NO_NEW_PRIVS), 1, 0, 0, 0), "privileges");
    limit(.CORE, 0);
    limit(.NOFILE, 128);
}

const Bridge = struct {
    socket: i32,
    output: i32,
    pid: i32,

    fn port(name: Str) i32 {
        for (0..300) |_| {
            const fd = os.open(name, .{ .ACCMODE = .RDWR, .CLOEXEC = true }, 0);
            switch (os.E.init(fd)) {
                .SUCCESS => return @intCast(fd),
                .NOENT, .NODEV => std.Thread.sleep(10 * std.time.ns_per_ms),
                else => stop("virtio port"),
            }
        }
        stop("missing virtio port");
    }

    fn start(io: [3]i32) Bridge {
        var pair: [2]i32 = undefined;
        _ = checked(os.socketpair(os.AF.UNIX, os.SOCK.STREAM | os.SOCK.CLOEXEC, 0, &pair), "socketpair");
        const output: i32 = if (streaming) port("/dev/vport0p1") else @intCast(checked(os.memfd_create("frame", os.MFD.CLOEXEC), "frame"));
        const pid = checked(os.fork(), "bridge");
        if (pid == 0) {
            _ = os.close(pair[0]);
            for (io, 0..) |fd, i| {
                _ = os.close(fd);
                _ = os.close(@intCast(i));
            }
            isolate("/bridge", 65533, 65533);
            limit(.FSIZE, max_pixels + 32);
            limit(.CPU, 4);
            limit(.NPROC, 1);
            @import("wayland.zig").serve(pair[1], output, streaming) catch os.exit(125);
            os.exit(0);
        }
        _ = os.close(pair[1]);
        if (streaming) _ = os.close(output);
        return .{ .socket = pair[0], .output = output, .pid = @intCast(pid) };
    }

    fn complete(self: Bridge) void {
        var status: u32 = 0;
        _ = checked(os.waitpid(self.pid, &status, 0), "bridge wait");
        if (status != 0) stop("Wayland presentation failed");
    }

    fn emit(self: Bridge) void {
        const length = checked(os.lseek(self.output, 0, 2), "frame size");
        if (length < 36 or length > max_pixels + 32) stop("frame overflow");
        const size: u32 = @intCast(length);
        send("\nNOC-WAYLAND-1\n");
        send(std.mem.asBytes(&size));
        sendFile(self.output, length);
    }
};

fn launch(io: [3]i32, socket: i32, gpu: i32) noreturn {
    for (io, 0..) |fd, i| _ = checked(os.dup2(fd, @intCast(i)), "dup");
    if (gui) _ = checked(os.dup2(socket, 3), "Wayland socket");
    if (gpu >= 0) _ = checked(os.dup2(gpu, 4), "GPU channel");
    const control: i32 = @intCast(checked(os.open("/control", .{ .CLOEXEC = true }, 0), "control"));
    var buf: [65536]u8 = undefined;
    const size = checked(os.read(control, &buf, buf.len), "config");
    if (size < 20) stop("size");
    const uid = std.mem.readInt(u32, buf[0..4], .little);
    const gid = std.mem.readInt(u32, buf[4..8], .little);
    const argc = std.mem.readInt(u32, buf[8..12], .little);
    const envc = std.mem.readInt(u32, buf[12..16], .little);
    const cpu = std.mem.readInt(u32, buf[16..20], .little);
    if (uid == 0 or gid == 0 or argc == 0 or argc > max_vec or envc > max_vec or cpu == 0) stop("config");
    var data: []const u8 = buf[20..size];
    const cwd = string(&data);
    const exe = string(&data);
    var argv: [max_vec:null]?Str = undefined;
    var envp: [max_vec:null]?Str = undefined;
    for (argv[0..argc]) |*p| p.* = string(&data);
    for (envp[0..envc]) |*p| p.* = string(&data);
    argv[argc] = null;
    envp[envc] = null;
    if (data.len != 0) stop("trailing");
    if (gui and uid == 65533) stop("reserved Wayland identity");
    isolate("/rootfs", uid, gid);
    _ = checked(os.chdir(cwd), "cwd");
    _ = os.syscall1(.umask, 0o022);
    limit(.FSIZE, if (gui) max_pixels else max_output);
    limit(.CPU, cpu);
    limit(.NPROC, 64);
    _ = os.execve(exe, &argv, &envp);
    stop("execve");
}

fn readonly(src: Str, dst: Str, flags: u32) void {
    _ = checked(os.mount(src, dst, null, bind_mount, 0), "bind");
    _ = checked(os.mount("none", dst, null, bind_mount | remount | rdonly | nosuid | flags, 0), "remount");
}

pub fn main() void {
    if (os.getpid() != 1) os.exit(125);
    var tty: os.termios = undefined;
    _ = checked(os.tcgetattr(1, &tty), "console");
    tty.oflag.OPOST = false;
    _ = checked(os.tcsetattr(1, .NOW, &tty), "raw");
    readonly("/rootfs", "/rootfs", nodev);
    readonly("/devices", "/rootfs/dev", 0);
    if (gui) {
        _ = checked(os.mount("tmpfs", "/rootfs/dev/shm", "tmpfs", nosuid | nodev | 8, @intFromPtr("size=16m,mode=1777")), "shm");
    }
    const project = workspace.attach() catch stop("workspace");
    _ = checked(os.mount("tmpfs", "/rootfs/tmp", "tmpfs", nosuid | nodev, @intFromPtr("size=16m,mode=1777")), "tmpfs");
    const io = [3]i32{
        @intCast(checked(os.open("/input", .{ .CLOEXEC = true }, 0), "stdin")),
        @intCast(checked(os.memfd_create("out", os.MFD.CLOEXEC), "stdout")),
        @intCast(checked(os.memfd_create("err", os.MFD.CLOEXEC), "stderr")),
    };
    // Only PID 1 can see /dev/vport*. The immutable /gpu marker lives
    // outside the image root and is installed by the launcher only.
    const marker = os.open("/gpu", .{ .CLOEXEC = true }, 0);
    const compute = switch (os.E.init(marker)) {
        .SUCCESS => blk: {
            _ = os.close(@intCast(marker));
            break :blk true;
        },
        .NOENT => false,
        else => stop("GPU grant"),
    };
    if (streaming or compute) _ = checked(os.mount("devtmpfs", "/dev", "devtmpfs", nosuid, 0), "devtmpfs");
    const bridge = if (gui) Bridge.start(io) else null;
    const gpu: i32 = if (compute) Bridge.port("/dev/vport0p2") else -1;
    const pid = checked(os.fork(), "fork");
    if (pid == 0) launch(io, if (gui) bridge.socket else -1, gpu);
    if (gpu >= 0) _ = os.close(gpu);
    if (gui) _ = os.close(bridge.socket);
    var status: u32 = 0;
    _ = checked(os.waitpid(@intCast(pid), &status, 0), "wait");
    if (gui and status == 0) bridge.complete();
    _ = os.kill(-1, os.SIG.KILL);
    var unused: u32 = 0;
    while (os.E.init(os.waitpid(-1, &unused, 0)) == .SUCCESS) {}
    const out = checked(os.lseek(io[1], 0, 2), "stdout");
    const err = checked(os.lseek(io[2], 0, 2), "stderr");
    if (out > max_output or err > max_output) stop("overflow");
    const changed = if (project and status == 0)
        workspace.snapshot() catch stop("invalid workspace result")
    else
        null;
    const header = [_]u32{ status, @intCast(out), @intCast(err) };
    send("\nNOC-AEGIS-1\x00");
    send(std.mem.asBytes(&header));
    sendFile(io[1], out);
    sendFile(io[2], err);
    if (changed) |files| {
        const size: u32 = @intCast(files.len);
        send("\nNOC-PROJECT-1\n");
        send(std.mem.asBytes(&size));
        send(files);
    }
    if (gui and !streaming and status == 0) bridge.emit();
    send("\nNOC-END-1\n");
    finish();
}
