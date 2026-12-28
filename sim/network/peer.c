/* Linux endpoint. Raw virtual UART on stdin/stdout, isolated datagram
 * socket as an IP-only station uplink. No system routes or TUN needed. */
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include "lwip/init.h"
#include "lwip/ip4.h"
#include "lwip/timeouts.h"
#include "gateway.h"

static int uplink;
u32_t sys_now(void)
{
    struct timespec time;
    clock_gettime(CLOCK_MONOTONIC, &time);
    return (u32_t)(time.tv_sec*1000 + time.tv_nsec/1000000);
}

u32_t sys_jiffies(void) { return sys_now(); }

static u32_t serial_send(ppp_pcb *pcb, const void *buf, u32_t len, void *ctx)
{
    return write(STDOUT_FILENO, buf, len) == len ? len : 0;
}

static err_t send_ip(struct netif *n, struct pbuf *p, const ip4_addr_t *dest)
{
    uint8_t bytes[1500];
    if (p->tot_len > sizeof bytes || pbuf_copy_partial(p, bytes, p->tot_len, 0) != p->tot_len)
        return ERR_BUF;
    return write(uplink, bytes, p->tot_len) == p->tot_len ? ERR_OK : ERR_IF;
}

static err_t start_station(struct netif *n)
{
    n->name[0] = 's';
    n->name[1] = 't';
    n->mtu = 1500;
    n->output = send_ip;
    return ERR_OK;
}

int main(int argc, char **argv)
{
    if (argc != 2 || (uplink = atoi(argv[1])) < 3)
        return 2;
    struct pollfd fds[] = {{0, POLLIN, 0}, {uplink, POLLIN, 0}};
    lwip_init();
    struct netif station = {0};
    ip4_addr_t addr, mask, router;
    IP4_ADDR(&addr, 192, 0, 2, 2);
    IP4_ADDR(&mask, 255, 255, 255, 0);
    IP4_ADDR(&router, 192, 0, 2, 1);
    if (!netif_add(&station, &addr, &mask, &router, NULL, start_station, ip4_input))
        return 1;
    netif_set_default(&station);
    netif_set_link_up(&station);
    netif_set_up(&station);
    ppp_pcb *pcb = gateway_init(serial_send);
    if (!pcb)
        return 1;
    gateway_uplink(1);
    for (;;) {
        if (poll(fds, 2, 10) < 0)
            return 1;
        uint8_t bytes[1600];
        if (fds[0].revents) {
            int n = read(0, bytes, sizeof bytes);
            if (n <= 0)
                return 0;
            pppos_input(pcb, bytes, n);
        }
        if (fds[1].revents) {
            int n = read(uplink, bytes, sizeof bytes);
            if (n < 1)
                return 1;
            if (n == 1) {
                if (bytes[0]) netif_set_link_up(&station);
                else netif_set_link_down(&station);
                gateway_uplink(bytes[0] != 0);
                if (write(uplink, bytes, 1) != 1)
                    return 1;
            } else {
                struct pbuf *p = pbuf_alloc(PBUF_RAW, n, PBUF_RAM);
                if (!p || pbuf_take(p, bytes, n) != ERR_OK)
                    return 1;
                station.input(p, &station);
            }
        }
        sys_check_timeouts();
        gateway_poll();
    }
}
