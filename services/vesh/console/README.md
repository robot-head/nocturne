# Serial Vesh

`bin/nocturne run` boots the RV64 virt board. Select `aarch64` or
`x86_64` for the other ports. Use `--harts 1` through `--harts 4` on
RV64. See the [RV64](../../../nucleus/rv64/) and
[Arm and x86](../../../nucleus/ports/) guides for QEMU and Zig versions.

```sh
bin/nocturne run riscv64 --harts 2
bin/nocturne test aarch64
bin/nocturne build x86_64 -o build/my-images
(cd build/my-images/x86_64 && sha256sum -c SHA256SUMS)
sh build/my-images/x86_64/boot.sh
```

`build` and `test` default to all three machines. The export contains the
linked board, two admitted user ELFs, a transcript, checksums and a
standalone QEMU launcher. The x86 launcher uses the Multiboot binary and
accepts the board's success status 33. Checksums detect accidental changes.
Authenticate the distribution separately before running a copied launcher.

The [Vesper entry](src/lib.ves) runs in U-mode, EL0 or CPL3. The
[shared entry stub](../../../nucleus/user/entry.S) and [C glue](task.c)
provide trap entry, bounded byte access to the task's frame and compiler
support functions. The loader checks the three segments of each ELF
before the build embeds them. The shell has no filesystem, network, process launch or
raw device grant. Its only scratch storage is a 4096-byte frame retyped on
login. The wallet changes after a successful mapping syscall.

Try these commands after the splash.

```text
prism sysinfo
frame put "twilight | dawn"
prism vscan "i"
frame unmap
prism ps-cap
frame map
frame show
prism pulse-top
frame scrub
exit
```

`prism vscan "i"` returns `matches=2 2 4`. The [second task](../worker/)
receives a copy of only the live note and the decoded pattern using a
[word endpoint](../../../prism/endpoint/). It calls the same literal
scanner as the host. Offsets are zero-based bytes and include overlapping
matches. A scan needs a nonempty pattern and a mapped note. The service
has its own user root and stack, with no console, disk or frame grant.

`prism ps-cap` lists the two roles. `prism pulse-top` reads both tasks'
timer counts and the dispatcher's switch, preemption and reply counters.
A reply completes one packet. A search takes several packets. The
[board tests](../../../nucleus/dispatcher/) exercise the separate roots,
faults and timeout paths.

The note survives an unmap and remap. A scrub clears every byte. Exit
remaps the page if necessary, clears it, unmaps it and retires the
donation. The kernel powers off QEMU. The shell also accepts `help`,
`echo TEXT`, backspace, Ctrl-C to cancel a line and Ctrl-D at an empty
prompt to exit. The [shared scanner](../../syntax/) handles quoting. This
profile accepts a single word or quoted string for TEXT. Pipes, variable
expansion and the rest of the [host Vesh](../) language are unavailable.

Input is printable 7-bit ASCII. An invalid byte or more than 160 bytes
invalidates the whole line. On a pipe, `bin/nocturne run` accepts up to
64 KiB, sends a final exit and checks the returned boot and retirement
markers. For a standalone launcher, include `exit` explicitly. The
automated session checks 36 responses and 73 worker replies, including
rejected input,
the [brand](../../../brand/) strokes, timer monotonicity and the state of
the mapping. A live proof count requires an attestation service, so the
serial card reports its absence.
