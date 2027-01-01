// dav1d's portable sources link pthread entry points even with one tile
// context and one frame context. There is exactly one wasm32 thread.
// Keep once/lock semantics and trap any attempt to wait for another thread.
#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <string.h>

int pthread_once(pthread_once_t *once, void (*init)(void)) {
    if (*once == PTHREAD_ONCE_INIT) {
        *once = 1;
        init();
        *once = 2;
    } else if (*once != 2) __builtin_trap();
    return 0;
}

int pthread_attr_init(pthread_attr_t *attr) { memset(attr, 0, sizeof *attr); return 0; }
int pthread_attr_destroy(pthread_attr_t *attr) { return 0; }
int pthread_attr_setstacksize(pthread_attr_t *attr, size_t size) { return 0; }
int pthread_create(pthread_t *thread, const pthread_attr_t *attr,
                   void *(*entry)(void *), void *data) { return EAGAIN; }
int pthread_join(pthread_t thread, void **value) { __builtin_trap(); }

int pthread_mutex_init(pthread_mutex_t *lock, const pthread_mutexattr_t *attr) {
    memset(lock, 0, sizeof *lock);
    return 0;
}

int pthread_mutex_trylock(pthread_mutex_t *lock) {
    uint8_t *held = (uint8_t *)lock;
    if (*held) return EBUSY;
    *held = 1;
    return 0;
}

int pthread_mutex_lock(pthread_mutex_t *lock) {
    if (pthread_mutex_trylock(lock)) __builtin_trap();
    return 0;
}

int pthread_mutex_unlock(pthread_mutex_t *lock) {
    uint8_t *held = (uint8_t *)lock;
    if (!*held) __builtin_trap();
    *held = 0;
    return 0;
}

int pthread_mutex_destroy(pthread_mutex_t *lock) {
    if (*(uint8_t *)lock) __builtin_trap();
    return 0;
}

int pthread_cond_init(pthread_cond_t *cv, const pthread_condattr_t *attr) {
    memset(cv, 0, sizeof *cv);
    return 0;
}

int pthread_cond_wait(pthread_cond_t *cv, pthread_mutex_t *lock) { __builtin_trap(); }
int pthread_cond_signal(pthread_cond_t *cv) { return 0; }
int pthread_cond_broadcast(pthread_cond_t *cv) { return 0; }
int pthread_cond_destroy(pthread_cond_t *cv) { return 0; }
