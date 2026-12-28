#include "gateway.h"
#include "lwip/lwip_napt.h"

static struct netif serial;
static ppp_pcb *link_pcb;
static int online, listening;

static void status(ppp_pcb *pcb, int error, void *ctx)
{
    (void)ctx;
    if (error == PPPERR_NONE) {
        if (!online || !ip_napt_enable_netif(&serial, 1))
            ppp_close(pcb, 1);
    } else {
        /* netif is already down here. Drop mappings on peer restart. */
        if (serial.napt)
            ip_napt_enable_no(serial.num, 0);
        listening = 0;
    }
}

ppp_pcb *gateway_init(pppos_output_cb_fn output)
{
    link_pcb = pppos_create(&serial, output, status, NULL);
    return link_pcb;
}

void gateway_poll(void)
{
    if (!online || listening || !link_pcb)
        return;
    ip4_addr_t local, guest, dns;
    IP4_ADDR(&local, 10, 68, 0, 1);
    IP4_ADDR(&guest, 10, 68, 0, 2);
    IP4_ADDR(&dns, 1, 1, 1, 1);
    /* The guest may spend minutes in ROM. Never fill its FIFO before open. */
    ppp_set_silent(link_pcb, 1);
    ppp_set_ipcp_ouraddr(link_pcb, &local);
    ppp_set_ipcp_hisaddr(link_pcb, &guest);
    ppp_set_ipcp_dnsaddr(link_pcb, 0, &dns);
    listening = ppp_listen(link_pcb) == ERR_OK;
}

void gateway_uplink(int available)
{
    online = available;
    if (!online && listening) {
        if (serial.napt)
            ip_napt_enable_netif(&serial, 0);
        ppp_close(link_pcb, 1);
    }
    gateway_poll();
}
