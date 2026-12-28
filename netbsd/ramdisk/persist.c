/* Exercise a disposable FFS root. Refuse an initially writable mount. */
#include <sys/param.h>
#include <sys/mount.h>
#include <sys/statvfs.h>
#include <ufs/ufs/ufsmount.h>
#include <err.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static void
remount(int flags)
{
    struct ufs_args args = { .fspec = "/dev/leosd0a" };
    if (mount(MOUNT_FFS, "/", MNT_UPDATE | flags, &args, sizeof(args)))
        err(1, "remount");
}

int
main(int argc, char **argv)
{
    struct statvfs st;
    if (argc != 2 || (strcmp(argv[1], "write") && strcmp(argv[1], "read")))
        errx(1, "persist write | read");
    if (statvfs("/", &st) || !(st.f_flag & ST_RDONLY))
        errx(1, "expected read-only root");
    puts("root read-only");
    const char path[] = "/step17";
    const char message[] = "leo68k persistent root";
    char buffer[sizeof(message)];
    int fd;
    if (!strcmp(argv[1], "write")) {
        fd = open(path, O_WRONLY | O_CREAT | O_EXCL, 0600);
        if (fd >= 0 || errno != EROFS)
            errx(1, "expected EROFS on fresh root");
        remount(0);
        fd = open(path, O_WRONLY | O_CREAT | O_EXCL, 0600);
        if (fd < 0 || write(fd, message, sizeof(message)) != sizeof(message) ||
            fsync(fd) || close(fd))
            err(1, "write");
        sync();
        remount(MNT_RDONLY);
        if (statvfs("/", &st) || !(st.f_flag & ST_RDONLY))
            errx(1, "failed to restore read-only root");
        puts("write fsync sync read-only OK");
    }
    fd = open(path, O_RDONLY);
    if (fd < 0 || read(fd, buffer, sizeof(buffer)) != sizeof(buffer) ||
        memcmp(buffer, message, sizeof(message)) || read(fd, buffer, 1) != 0 || close(fd))
        errx(1, "readback failed");
    puts("persistent data OK");
    return 0;
}
