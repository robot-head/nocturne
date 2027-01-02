// The one-shot renderer calls this before reading its input. No path,
// network, signal-sending, process, or executable mapping is needed.
#define _GNU_SOURCE
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <unistd.h>

#if defined(__linux__) || defined(__APPLE__)
#include <sys/resource.h>
#endif

#if defined(__linux__)
#include <errno.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sched.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/syscall.h>

#if defined(__x86_64__) && !defined(__ILP32__)
#define MACHINE AUDIT_ARCH_X86_64
#elif defined(__aarch64__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#define MACHINE AUDIT_ARCH_AARCH64
#elif defined(__riscv) && __riscv_xlen == 64 && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#define MACHINE AUDIT_ARCH_RISCV64
#endif
#endif

#ifdef MACHINE
#define READ(field) BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, field))
#define EQUAL(k, yes, no) BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, k, yes, no)
#define RETURN(x) BPF_STMT(BPF_RET | BPF_K, x)
#define PASS RETURN(SECCOMP_RET_ALLOW)
#define DENY RETURN(SECCOMP_RET_KILL_PROCESS)
#define ALLOW(call) EQUAL(SYS_##call, 0, 1), PASS
#define ONLY(call, arg, value) \
    EQUAL(SYS_##call, 0, 4), READ(args[arg]), EQUAL(value, 0, 1), PASS, DENY
#define NO_EXEC BPF_JUMP(BPF_JMP | BPF_JSET | BPF_K, PROT_EXEC, 0, 1), DENY

// glibc's 1:1 pthread creation flags. No optional tracing, parent, namespace,
// vfork or exit signal flags. The threads inherit this same syscall filter.
#define THREAD (CLONE_VM | CLONE_FS | CLONE_FILES | CLONE_SIGHAND | CLONE_THREAD | \
                CLONE_SYSVSEM | CLONE_SETTLS | CLONE_PARENT_SETTID | CLONE_CHILD_CLEARTID)

static struct sock_filter rules[] = {
    READ(arch), EQUAL(MACHINE, 1, 0), DENY,
    READ(nr),
    ONLY(read, 0, STDIN_FILENO),
    ONLY(write, 0, STDOUT_FILENO),
    ALLOW(exit),
    ALLOW(exit_group),
    ALLOW(brk),
    ALLOW(munmap),
    ALLOW(mremap),
    ALLOW(madvise),
    EQUAL(SYS_mprotect, 0, 4), READ(args[2]), NO_EXEC, PASS,
    EQUAL(SYS_mmap, 0, 8), READ(args[2]), NO_EXEC,
    READ(args[3]), BPF_STMT(BPF_ALU | BPF_AND | BPF_K, MAP_TYPE | MAP_ANONYMOUS),
    EQUAL(MAP_PRIVATE | MAP_ANONYMOUS, 0, 1), PASS, DENY,
    // Only thread creation and synchronization for the Pulse join.
#ifdef SYS_clone3
    // A pointer to clone_args cannot be checked with classic BPF.
    EQUAL(SYS_clone3, 0, 1), RETURN(SECCOMP_RET_ERRNO | ENOSYS),
#endif
    ONLY(clone, 0, THREAD),
    ALLOW(set_robust_list),
#ifdef SYS_rseq
    ALLOW(rseq),
#endif
    ALLOW(futex),
    ALLOW(rt_sigaction),
    ALLOW(rt_sigprocmask),
    ALLOW(rt_sigreturn),
    DENY,
};

#endif

#if defined(MACHINE) || defined(__APPLE__)
static int limit(int resource, rlim_t max) {
    struct rlimit r;
    if (getrlimit(resource, &r)) return -1;
    if (r.rlim_cur > max) r.rlim_cur = max;
    r.rlim_max = r.rlim_cur;
    return setrlimit(resource, &r);
}
#endif

int32_t confine_renderer(void) {
#ifdef MACHINE
    // glibc may seed the allocator's process-wide cache on first use.
    // Complete that work before sealing the process and receiving input.
    void *initial = malloc(1);
    if (!initial) return -1;
    *(volatile uint8_t *)initial = 0;
    free(initial);
    const struct sock_fprog program = {
        .len = sizeof rules / sizeof rules[0],
        .filter = rules,
    };
    if (limit(RLIMIT_CORE, 0) || limit(RLIMIT_AS, 512UL << 20) ||
        limit(RLIMIT_CPU, 8) || limit(RLIMIT_NOFILE, 3) ||
        prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) ||
        prctl(PR_SET_DUMPABLE, 0, 0, 0, 0)) return -1;
    // A nonzero thread ID indicates that synchronization failed.
    return syscall(SYS_seccomp, SECCOMP_SET_MODE_FILTER,
                   SECCOMP_FILTER_FLAG_TSYNC, &program) == 0 ? 0 : -1;
#elif defined(__APPLE__)
    void *initial = malloc(1);
    if (!initial) return -1;
    *(volatile uint8_t *)initial = 0;
    free(initial);
    if (limit(RLIMIT_CORE, 0) || limit(RLIMIT_CPU, 8) || limit(RLIMIT_NOFILE, 3))
        return -1;
    return 0;
#else
    return -1;
#endif
}

int64_t read_pipe(uint8_t *data, size_t size) {
    return read(STDIN_FILENO, data, size);
}

int64_t write_pipe(const uint8_t *data, size_t size) {
    return write(STDOUT_FILENO, data, size);
}
