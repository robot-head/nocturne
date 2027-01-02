#include <stdio.h>
#include <unistd.h>
static _Thread_local int local = 29;

int main(int argc, char **argv) {
    char name[32];
    if (argc != 2 || !fgets(name, sizeof(name), stdin)) return 21;
    fputs("musl ", stdout);
    fputs(argv[1], stdout);
    fputs(" ", stdout);
    fputs(name, stdout);
    fputs(local == 29 ? "tls ok\n" : "bad tls\n", stderr);
    return local++;
}
