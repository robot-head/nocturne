#include <stdio.h>
#include <unistd.h>
static _Thread_local int local = 29;

int main(int argc, char **argv) {
    char name[32];
    if (argc != 2 && argc != 3) return 20;
    FILE *input = argc == 3 ? fopen(argv[2], "r") : stdin;
    if (!input || !fgets(name, sizeof(name), input)) return 21;
    if (input != stdin && fclose(input)) return 22;
    fputs("musl ", stdout);
    fputs(argv[1], stdout);
    fputs(" ", stdout);
    fputs(name, stdout);
    fputs(local == 29 ? "tls ok\n" : "bad tls\n", stderr);
    return local++;
}
