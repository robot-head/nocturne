# Crucible-Linux

The hosted Linux backend uses the [Aegis Tier 2 adapter](../../aegis/#running-linux-under-qemu).

Add `--stage2` to `crucible dev --linux` or `crucible exec` to start
the pinned kernel under the [Nocturne monitor](../../nucleus/hv/).
Use `--devbox-stage2` alongside `--devbox PROJECT STORE KERNEL` in Vesh
or GlassTerm. The caller selects this mode for each session. The same
four pins, directory grants, output checks and transaction rules apply.
There is no automatic retry in another emulator on failure. A direct
Linux boot in QEMU remains the default. The VMX path uses Bochs and
defaults to a 300-second timeout.

Install a signed image for your architecture, supply a trusted local
Linux kernel and put a project descriptor in a directory. The commands
below use the BusyBox image from the Aegis integration test.

~~~sh
mkdir demo/project
printf '{}\n' > demo/project/devcontainer.json
bin/crucible lock --linux demo/project --image 1 --store demo/linux-store \
  --kernel demo/bzImage > demo/project/Crucible-linux.lock

bin/crucible dev --linux demo/project --store demo/linux-store \
  --kernel demo/bzImage -- /bin/busybox uname -m
~~~

The lock contains the full BLAKE3 digests of the signed package,
Castore rootfs, kernel and project descriptor. Use one of `Loom.toml`,
`flake.lock` or `devcontainer.json`. If several exist, choose one with
`--manifest`. The descriptor is opaque. Crucible does not run setup
commands from it. Neither the descriptor nor the lock may supply
host paths to the process. Check the pins into the project and
review changes whenever inputs change.

For a session that can run the pinned tools without installing
packages or changing files, see [Vesh Linux tools](../../services/vesh/#linux-tools).

## Capturing a Linux window

To run a [Wayland client](../../aegis/wayland/), select a signed Tier 2
image containing the application and its libraries. Build the Vello
renderer with `sh scripts/build-vello.sh`. Request a display in the lock
and grant the capture explicitly at launch.

~~~sh
bin/crucible lock --linux --wayland demo/project --image 1 \
  --store demo/gui-store --kernel demo/bzImage > demo/project/Crucible-linux.lock
bin/crucible dev --linux demo/project --store demo/gui-store \
  --kernel demo/bzImage --wayland-png weston.png -- /usr/bin/weston-simple-shm
~~~

Both flags must agree. The lock contains only a boolean. The launch
command supplies the output path. A GUI lock cannot silently enable
the display for Vesh pipelines. A headless lock rejects a request for
a capture. GPU and subpage requests remain disabled.

The command saves the first shared-memory frame with trusted chrome
and asks the client to close. An unsuccessful client exits without an
image. A failed capture prevents workspace publication. The PNG and
Oxbow are separate outputs, so a later workspace conflict can leave a
complete PNG. The default host timeout for this profile is 300 seconds.
For an animated client in direct QEMU, add `--wayland-frame N` to
capture a later frame through the [VirtIO display port](../../aegis/wayland/#streaming-in-direct-qemu).
The same display-enabled lock can open a [live VesperGlass window](../../vesperglass/#presenting-a-linux-window).

## Editing an Oxbow project

~~~sh
bin/oxbow demo/dev.ox new --blocks 256
bin/oxbow demo/dev.ox mkdir src
printf 'one\n' | bin/oxbow demo/dev.ox put src/input

bin/crucible exec demo/project --store demo/linux-store --kernel demo/bzImage \
  --volume demo/dev.ox --cwd src --commit -- \
  /bin/busybox sh -c 'echo two >>input'
bin/oxbow demo/dev.ox get src/input
~~~

Both `exec` and `dev --linux` take the guest executable and its
arguments after `--`. The executable replaces the OCI entrypoint
and Cmd. Use `--stdin` for a bounded byte stream. Each invocation
starts a fresh VM. The project descriptor directory is never mounted.
An optional non-root Oxbow directory appears at `/workspace` inside
the VM. The guest gets a private copy and no block device or host
directory handle. The default discards its changes.

`--commit` grants creation and updates. Add `--delete` to also grant
removals. A successful process must return an entire valid workspace.
The adapter stages the difference through a directory wallet in
an Oxbow semisolate. A matching Vesper lease and an unchanged parent
root are required for one atomic publication. New files have read
and write permission. Existing files keep their permissions. A
failed job, cancellation, malformed reply, type change, missing
permission or stale parent cannot publish a partial edit.

This path uses the Oxbow v1 limits of 31 total directory slots,
40-byte names and 32 KiB per file. Files and directories are supported.
Guest links and special objects in the returned project are rejected.
The VM copies project data on entry and exit. The hosted path does
not provide the manuscript's startup latency, hardware stage-2
isolation, GPU channels or graphical forwarding.

Run `sh scripts/test-aegis.sh` for policy, lock, transport and
transaction checks. The [Aegis test variables](../../aegis/) enable
the additional signed-image boot and guest workspace test.
