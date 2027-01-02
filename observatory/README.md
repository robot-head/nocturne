# Observatory

Run `bin/vesperglass --app observatory --sys --trace`. In GlassTerm try
`spawn scan = vscan "timeout" within 15s; await_job scan`, then switch
back to Observatory. **Tab** switches between tasks and spans. **Space**
freezes the view. Pick a row or ring sector and press **Enter** (or
click the center) to focus on one job. **Esc** returns to tasks.
Scrolling and Page Up/Down move through the sample.

The inner ring identifies jobs, the outer ring shows status, and the
white arc follows the selection. Each visible row gets equal angle.
Bars compare checkpoint counts or elapsed time within the visible page.
Nested stage times may overlap. The compact layout retains the list.

* `--sys` grants the session's Prism task ledger. Checks are cooperative
  checkpoints. Depth is the observed call depth. Cache and escrow are
  bytes. The trend averages the preceding trend and the new check count
  since the last sample, rounding down. A new foreground command resets
  the prompt trend.
* `--trace` grants a rolling window of the last 256 Prism spans. The
  session publishes stage names and timings without arguments, paths
  or host process IDs. The prompt uses job number zero across commands.

Neither grant implies the other. Opening a window creates no grant.
The sampler checks its authority even when paused. Closing the window
discards its snapshot. The shell owns the underlying ring.

The hosted poll interval is 250 ms. Vesper's guarded clock advances a
`TaskTile` per sample. The native bridge uses the pure Pulse meter.
The [executable test](../tests/observatory/src/lib.ves) compares it to
the periodic `@realtime` calculation at the extremes of u64. Neither the
display nor the hosted sampler claims a real-time deadline. Device
counters and a live Nucleus derivation tree need additional providers.
