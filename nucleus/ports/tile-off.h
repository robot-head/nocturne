// No tile register access on these boards. Link every entry to the
// fail-stop handler, including any unexpected capability probe.
.irp op,begin,leave,product,save,svcr,trap,verify,version
    .globl tile_\op
    .set tile_\op, stop_bad_mapping
.endr
