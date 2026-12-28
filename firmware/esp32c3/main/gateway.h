#pragma once
#include "lwip/opt.h"
#include "netif/ppp/pppos.h"

/* Call on the lwIP thread. The PCB lives for the lifetime of the board. */
ppp_pcb *gateway_init(pppos_output_cb_fn output);
void gateway_uplink(int online);
void gateway_poll(void);
