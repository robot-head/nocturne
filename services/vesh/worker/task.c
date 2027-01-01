#include <stdint.h>
#include <stddef.h>

extern uint64_t invoke(uint64_t, uint64_t, uint64_t, uint64_t);
extern uint64_t vesper_worker_run(void);
extern _Noreturn void exit(int);

uint64_t receive_word(void) { return invoke(5, 2, 0, 0); }
uint64_t reply_word(uint64_t value) { return invoke(5, 3, value, 0); }

// A bounds diagnostic cannot write to the client's console.
long write(int fd, const void *text, size_t size) { return -1; }

_Noreturn void task(void) {
    exit((int)vesper_worker_run());
}
