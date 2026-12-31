#include "serial.h"
#include "pico/stdlib.h"
#include "pico/rand.h"
#include "pico/multicore.h"
#include "hardware/clocks.h"
#include "hardware/i2c.h"
#include "hardware/spi.h"
#include "hardware/structs/systick.h"
#include "hardware/structs/busctrl.h"
#include "hardware/sync.h"
#include "tusb.h"
#include "devices.h"
#include "southbridge.pio.h"

// GPIOs from spec/rp2354b.csv. RAW_ACK is driven exclusively by SM0.
enum { OFFER = 25, PENDING = 26, RESET_N, RAW_ACK, READY, IRQ, RESET_KEY,
       SD_RX = 32, CS, SD_CLK, SD_TX, ESP_RX, ESP_TX, SDA, SCL,
       SW0, SW1, LAMP0, LAMP1, CD_N, ESP_EN, RTC_INT_N, VBUS };
static bridge_t bridge;
static atomic_uint longest;

static void output(unsigned pin, bool high) {
    gpio_init(pin);
    gpio_put(pin, high);
    gpio_set_dir(pin, GPIO_OUT);
}

// Core 1 owns the register image and both PIO FIFOs. No device waits or IRQs.
// Preserve unique timing labels and keep the polling gap within the linked budget.
static void __attribute__((optimize("O1"))) bus_core(void) {
    save_and_disable_interrupts();
    unsigned offset = pio_add_program(pio0, &leo_io_program);
    pio_sm_config c = leo_io_program_get_default_config(offset);
    sm_config_set_in_pins(&c, 0);
    sm_config_set_in_pin_count(&c, 26);
    sm_config_set_out_pins(&c, 16, 8);
    sm_config_set_set_pins(&c, RAW_ACK, 1);
    sm_config_set_in_shift(&c, false, false, 32);
    sm_config_set_out_shift(&c, true, false, 32);
    pio_sm_init(pio0, 0, offset, &c);
    pio_sm_set_pins_with_mask(pio0, 0, 0, (1u << RAW_ACK) | (0xffu << 16));
    for (unsigned pin = 0; pin <= RAW_ACK; ++pin)
        if (pin != RESET_N) pio_gpio_init(pio0, pin);
    pio_sm_set_consecutive_pindirs(pio0, 0, 16, 8, true);
    pio_sm_set_consecutive_pindirs(pio0, 0, RAW_ACK, 1, true);
    while (gpio_get(PENDING) || gpio_get(RAW_ACK) || !gpio_get(RESET_N)) tight_loop_contents();
    systick_hw->rvr = 0xffffff;
    systick_hw->cvr = 0;
    systick_hw->csr = 5; // Core clock, no exception.
    // SysTick counts down at clk_sys. Keep the shared APB timer out of the loop.
    uint32_t tick = systick_hw->cvr;
    // SRAM arbitration is bounded only with exclusive high priority
    // (RP2350 section 2.1.1). Keep READY low if setup did not stick.
    if (!busctrl_hw->priority_ack || busctrl_hw->priority != BUSCTRL_BUS_PRIORITY_PROC1_BITS)
        for (;;) tight_loop_contents();
    pio_sm_set_enabled(pio0, 0, true);
    gpio_put(READY, true);
    // One background operation per empty poll. Keep IRQ after each TX.
    enum { CHECK_TICK = BRIDGE_PHASES + 1, PANEL_SAMPLE, TIMER_TICK };
    unsigned phase = 0, peak = 0;

    uint32_t last_poll = systick_hw->cvr;
    for (;;) {
        uint32_t start = systick_hw->cvr;
        __asm volatile (".global bus_poll\nbus_poll:" ::: "memory");
        if (!pio_sm_is_rx_fifo_empty(pio0, 0)) {
            uint32_t request = pio_sm_get(pio0, 0);
            uint8_t reply = bridge_access(&bridge, request, gpio_get(OFFER));
            pio_sm_put(pio0, 0, reply);
            __asm volatile (".global bus_tx\nbus_tx:" ::: "memory");
            // Include the full interval since the preceding poll. This
            // overestimates waiting when the word arrived late in the gap.
            uint32_t submitted = systick_hw->cvr;
            unsigned elapsed = (last_poll - submitted) & 0xffffff;
            if (elapsed > peak) longest = peak = elapsed;
            last_poll = submitted;
            gpio_put(IRQ, bridge_irq(&bridge) != 0);
            continue;
        } else if (phase < BRIDGE_PHASES) {
            bridge_poll(&bridge, phase);
            ++phase;
        } else if (phase == TIMER_TICK) {
            bridge_timer(&bridge);
            phase = PANEL_SAMPLE;
        } else if (phase == PANEL_SAMPLE) {
            bridge_panel(&bridge, gpio_get_all64() >> SW0);
            phase = 0;
        } else if (phase == CHECK_TICK) {
            phase = 0;
            if (((tick - start) & 0xffffff) >= (REG(CLOCK_MHZ) * 1000u)) {
                tick -= REG(CLOCK_MHZ) * 1000u;
                phase = TIMER_TICK;
            }
        } else {
            gpio_put(IRQ, bridge_irq(&bridge) != 0);
            ++phase;
        }
        last_poll = start;
    }
}

uint32_t now_us(void) { return time_us_32(); }
uint32_t session_token(void) { return get_rand_32(); }
// A removal edge stays latched even if a different card is already in J5.
bool card_present(void) {
    return !gpio_get(CD_N) &&
        !(io_bank0_hw->intr[CD_N / 8] & (GPIO_IRQ_EDGE_RISE << (4 * (CD_N % 8))));
}
void clear_removal(void) { gpio_acknowledge_irq(CD_N, GPIO_IRQ_EDGE_RISE); }
void card_select(bool active) { gpio_put(CS, !active); }
void card_speed(unsigned hz) { spi_set_baudrate(spi0, hz); }
uint8_t card_byte(uint8_t tx) {
    uint8_t rx;
    spi_write_read_blocking(spi0, &tx, &rx, 1);
    return rx;
}

bool rtc_read(uint8_t reg, uint8_t *data, unsigned len) {
    return i2c_write_timeout_us(i2c1, 0x68, &reg, 1, true, 1000) == 1 &&
           i2c_read_timeout_us(i2c1, 0x68, data, len, false, 1000) == (int)len;
}

bool rtc_write(uint8_t reg, const uint8_t *data, unsigned len) {
    uint8_t frame[8] = {reg};
    if (len > 7) return false;
    for (unsigned i = 0; i < len; ++i) frame[i+1] = data[i];
    return i2c_write_timeout_us(i2c1, 0x68, frame, len + 1, false, 1000) == (int)len + 1;
}

int channel_read(unsigned id) {
    if (id == NETWORK) return uart_is_readable(uart1) ? uart_getc(uart1) : -1;
    return tud_cdc_n_read_char(id == MANAGEMENT);
}

unsigned channel_space(unsigned id) {
    if (id == NETWORK) return uart_is_writable(uart1);
    return tud_cdc_n_write_available(id == MANAGEMENT);
}

void channel_write(unsigned id, uint8_t byte) {
    if (id == NETWORK) uart_putc_raw(uart1, byte);
    else tud_cdc_n_write_char(id == MANAGEMENT, byte);
}

void reset_key(bool high) {
    gpio_put(RESET_KEY, high);
    busy_wait_us_32(75);
}

void management_reset(void) {
    if (!gpio_get(RESET_N) || !gpio_get(READY) || !gpio_get(VBUS)) return;
    uint32_t flags = save_and_disable_interrupts();
    reset_sequence();
    restore_interrupts(flags);
}

static serial_clock_t clock_state;

void tud_cdc_line_state_cb(uint8_t itf, bool dtr, bool rts) {
    (void)rts;
    if (itf == 1 && !dtr) {
        clock_state.matched = 0;
        bridge.upload.aborted = true;
        if (!bridge.upload.pending) bridge.upload.chars = 0;
        tud_cdc_n_read_flush(itf);
    }
}

void pump_serial(void) {
    static bool usb;
    if (gpio_get(VBUS) && !usb) usb = tud_init(0);
    if (!gpio_get(VBUS) && usb) {
        tud_disconnect();
        tud_deinit(0);
        usb = false;
    }
    if (usb) tud_task_ext(0, false);
    if (usb && !tud_cdc_n_connected(1)) tud_cdc_n_read_flush(1);
    serial_poll(&bridge, &clock_state, now_us(), usb && tud_cdc_n_connected(0),
                usb && tud_cdc_n_connected(1), gpio_get(READY), longest);
    if (usb) {
        tud_cdc_n_write_flush(0);
        tud_cdc_n_write_flush(1);
    }
}

int main(void) {
    set_sys_clock_khz((REG(CLOCK_MHZ) * 1000u), true);
    busctrl_hw->priority = BUSCTRL_BUS_PRIORITY_PROC1_BITS;
    while (!busctrl_hw->priority_ack) tight_loop_contents();
    output(RESET_KEY, false);
    output(READY, false);
    output(IRQ, false);
    gpio_init(RESET_N);
    output(LAMP0, false);
    output(LAMP1, false);
    gpio_init(SW0);
    gpio_init(SW1);
    gpio_init(VBUS);
    gpio_init(CD_N);
    // RN17 and RN18 provide the pull-ups on the expansion connectors.
    const uint8_t pulled_up[] = {SW0, SW1, CD_N, SD_RX, CS, SD_TX, SDA, SCL, ESP_RX, ESP_TX, RTC_INT_N};
    for (unsigned i = 0; i < sizeof pulled_up; i++) gpio_disable_pulls(pulled_up[i]);
    output(CS, true);
    spi_init(spi0, 400000);
    gpio_set_function(SD_RX, GPIO_FUNC_SPI);
    gpio_set_function(SD_CLK, GPIO_FUNC_SPI);
    gpio_set_function(SD_TX, GPIO_FUNC_SPI);
    i2c_init(i2c1, 400000);
    gpio_set_function(SDA, GPIO_FUNC_I2C);
    gpio_set_function(SCL, GPIO_FUNC_I2C);
    uart_init(uart1, 115200);
    gpio_set_function(ESP_RX, GPIO_FUNC_UART);
    gpio_set_function(ESP_TX, GPIO_FUNC_UART);
    output(ESP_EN, true);
    clear_removal();
    bridge_reset(&bridge);
    multicore_launch_core1(bus_core);
    card_t card = {0};
    for (;;) {
        pump_serial();
        devices_poll(&bridge, &card);
        unsigned lamps = bridge.lamps;
        gpio_put(LAMP0, lamps & 1);
        gpio_put(LAMP1, lamps & 2);
    }
}
