#include <string.h>
#include "driver/uart.h"
#include "esp_event.h"
#include "esp_wifi.h"
#include "esp_netif.h"
#include "nvs_flash.h"
#include "lwip/tcpip.h"
#include "gateway.h"

/* J6.3 is the carrier RX input, J6.4 its TX output. */
#define RADIO_UART UART_NUM_1
#define TX_PIN 5
#define RX_PIN 4

static ppp_pcb *peer;

static u32_t transmit(ppp_pcb *pcb, const void *buf, u32_t len, void *ctx)
{
    return uart_write_bytes(RADIO_UART, buf, len) == (int)len ? len : 0;
}

static void create_link(void *arg)
{
    peer = gateway_init(transmit);
}

static void service(void *arg)
{
    gateway_poll();
}

static void change(void *arg)
{
    gateway_uplink(arg != NULL);
}

static void event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        ESP_ERROR_CHECK(esp_wifi_connect());
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        ESP_ERROR_CHECK(tcpip_callback_wait(change, NULL));
        ESP_ERROR_CHECK(esp_wifi_connect());
    } else if (base == IP_EVENT && id == IP_EVENT_STA_LOST_IP) {
        ESP_ERROR_CHECK(tcpip_callback_wait(change, NULL));
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *ip = data;
        if (ip->ip_changed)
            ESP_ERROR_CHECK(tcpip_callback_wait(change, NULL));
        ESP_ERROR_CHECK(tcpip_callback_wait(change, peer));
    }
}

void app_main(void)
{
    /* Provision namespace leo in the module NVS offline. Never erase it
     * on error or fall back to an unsecured network. */
    ESP_ERROR_CHECK(nvs_flash_init());
    nvs_handle_t config;
    ESP_ERROR_CHECK(nvs_open("leo", NVS_READONLY, &config));
    wifi_config_t sta = {0};
    size_t n = sizeof(sta.sta.ssid);
    ESP_ERROR_CHECK(nvs_get_str(config, "ssid", (char *)sta.sta.ssid, &n));
    n = sizeof(sta.sta.password);
    ESP_ERROR_CHECK(nvs_get_str(config, "password", (char *)sta.sta.password, &n));
    nvs_close(config);
    if (!sta.sta.ssid[0] || n < 9)
        return;
    sta.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;

    uart_config_t uart = {
        .baud_rate = 115200, .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE, .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE, .source_clk = UART_SCLK_DEFAULT
    };
    ESP_ERROR_CHECK(uart_driver_install(RADIO_UART, 4096, 4096, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(RADIO_UART, &uart));
    ESP_ERROR_CHECK(uart_set_pin(RADIO_UART, TX_PIN, RX_PIN, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    if (!esp_netif_create_default_wifi_sta())
        abort();
    ESP_ERROR_CHECK(tcpip_callback_wait(create_link, NULL));
    if (!peer)
        abort();
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, ESP_EVENT_ANY_ID, event, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &sta));
    memset(&sta, 0, sizeof sta);
    ESP_ERROR_CHECK(esp_wifi_start());

    uint8_t bytes[256];
    for (;;) {
        int count = uart_read_bytes(RADIO_UART, bytes, sizeof bytes, pdMS_TO_TICKS(50));
        if (count > 0)
            pppos_input_tcpip(peer, bytes, count);
        ESP_ERROR_CHECK(tcpip_callback_wait(service, NULL));
    }
}
