/* Run as a separate process from the single-user shell. */
#include <sys/wait.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>

int
main(void)
{
    struct timespec start, end, pause = { 0, 200000000 };
    if (clock_gettime(CLOCK_MONOTONIC, &start) || nanosleep(&pause, NULL) ||
        clock_gettime(CLOCK_MONOTONIC, &end))
        return 1;
    int ms = (end.tv_sec - start.tv_sec)*1000 + (end.tv_nsec - start.tv_nsec)/1000000;
    if (ms < 200 || ms > 1000)
        return 2;
    printf("clock %d ms\n", ms);

    int status;
    pid_t child = fork();
    if (child == 0)
        _exit(37);
    if (child < 0 || waitpid(child, &status, 0) != child ||
        !WIFEXITED(status) || WEXITSTATUS(status) != 37)
        return 3;
    printf("fork pid=%d child=%d exit=37\n", getpid(), child);

    volatile double a = 1.5, b = 2.25, c = a * b + 0.125;
    if (c != 3.5)
        return 4;
    puts("FPU 1.5 * 2.25 + 0.125 = 3.5");
    return 0;
}
