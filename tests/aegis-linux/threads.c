#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <unistd.h>

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t cv = PTHREAD_COND_INITIALIZER;
static _Thread_local unsigned cookie = 73;
static int value;

static void *worker(void *expected) {
    if (cookie != 73 || gettid() == getpid()) return (void *)1;
    cookie = 42;
    if (pthread_mutex_lock(&lock)) return (void *)2;
    value = cookie;
    if (pthread_cond_signal(&cv)) return (void *)3;
    if (pthread_mutex_unlock(&lock)) return (void *)4;
    sched_yield();
    return cookie == 42 ? expected : (void *)5;
}

int main(void) {
    pthread_t thread;
    pthread_attr_t attr;
    void *result = NULL;
    cookie = 99;
    if (pthread_attr_init(&attr) || pthread_attr_setstacksize(&attr, 32768)) return 11;
    for (uintptr_t i = 16; i < 19; ++i) {
        if (pthread_mutex_lock(&lock)) return 12;
        value = 0;
        if (pthread_create(&thread, &attr, worker, (void *)i)) return 13;
        while (!value) if (pthread_cond_wait(&cv, &lock)) return 14;
        if (value != 42 || pthread_mutex_unlock(&lock)) return 15;
        if (pthread_join(thread, &result) || result != (void *)i || cookie != 99) return 16;
    }
    if (pthread_attr_destroy(&attr)) return 17;
    return write(1, "thread joined\n", 14) != 14;
}
