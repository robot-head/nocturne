// Private, non-executable data in the console capsule. The font and mark
// are passed to the renderer as a read-only slice.
.section .data,"aw"
.balign 8
.globl glass_atlas
glass_atlas:
.incbin NOCTURNE_ATLAS
.if (. - glass_atlas) != 14320
.error "wrong atlas size"
.endif

.section .rodata,"a"
.globl glass_banner
glass_banner:
.incbin NOCTURNE_SPLASH
.byte 0
