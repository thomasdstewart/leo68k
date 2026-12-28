/* Single-user diagnostic only. No login, daemons or network. */
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>

static void
shell(void)
{
    char *args[] = { "sh", "-i", NULL };
    char *env[] = { "PATH=/bin", "HOME=/", "TERM=dumb", "PS1=leo# ", NULL };

    /* NetBSD revokes the controlling terminal when its session leader exits. */
    if (setsid() < 0)
        _exit(1);
    int fd = open("/dev/console", O_RDWR);
    if (fd < 0)
        _exit(1);
    for (int i = 0; i < 3; i++)
        if (dup2(fd, i) < 0)
            _exit(1);
    if (fd > 2)
        close(fd);
    if (ioctl(0, TIOCSCTTY, NULL) < 0) {
        perror("console session");
        _exit(1);
    }
    execve("/bin/sh", args, env);
    perror("exec /bin/sh");
    _exit(127);
}

int
main(void)
{
    for (;;) {
        pid_t child = fork();
        if (child == 0)
            shell();
        if (child > 0) {
            pid_t done;
            do {
                done = wait(NULL);
            } while (done != child && (done > 0 || errno == EINTR));
        }
        sleep(1);
    }
}
