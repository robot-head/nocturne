// Reading the supervisor's UART must fault. With no upcall installed,
// the kernel must terminate this task with BAD_ADDRESS.
.section .user, "ax"
li t0, 0x10000000
lbu t1, 0(t0)
li a7, 4
li a0, 3
li a1, 42
ecall
