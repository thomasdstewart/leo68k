/* Exercise the guest resolver and IPv4 stack via a controlled UDP echo peer. */
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <err.h>
#include <netdb.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

int
main(int argc, char **argv)
{
    struct addrinfo hints = { .ai_family = AF_INET, .ai_socktype = SOCK_DGRAM };
    struct addrinfo *info;
    int error = getaddrinfo(argc > 1 ? argv[1] : "echo.test.", "7007", &hints, &info);
    if (error)
        errx(1, "DNS: %s", gai_strerror(error));
    printf("DNS %s\n", inet_ntoa(((struct sockaddr_in *)info->ai_addr)->sin_addr));
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0 || connect(fd, info->ai_addr, info->ai_addrlen))
        err(1, "UDP connect");
    freeaddrinfo(info);
    struct pollfd p = { .fd = fd, .events = POLLIN };
    unsigned char sent[256], received[257];
    for (unsigned i = 0; i < sizeof sent; i++)
        sent[i] = i;
    for (int attempt = 1; attempt <= 4; attempt++) {
        if (write(fd, sent, sizeof sent) != sizeof sent)
            err(1, "UDP send");
        int ready = poll(&p, 1, 2000);
        if (ready < 0)
            err(1, "poll");
        if (!ready)
            continue;
        if (read(fd, received, sizeof received) != sizeof sent ||
            memcmp(sent, received, sizeof sent))
            errx(1, "bad echo");
        printf("UDP 256 bytes OK attempt %d\n", attempt);
        return 0;
    }
    errx(1, "no reply");
}
