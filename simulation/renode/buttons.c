#include "hal/gpio_ll.h"
#include "hal/spi_ll.h"
#include "soc/uart_reg.h"
#include "soc/gpio_reg.h"

enum { A = 11, B = 12, BL = 38, CS = 41, DC = 45 };

static void uart(char c) {
    REG_WRITE(UART_FIFO_REG(0), c);
}

static void send(int data, unsigned count, uint32_t bytes) {
    gpio_ll_set_level(&GPIO, DC, data);
    spi_ll_set_mosi_bitlen(&GPSPI2, count * 8);
    spi_ll_write_buffer(&GPSPI2, (const uint8_t *)&bytes, count * 8);
    GPSPI2.dma_int_clr.trans_done = 1;
    spi_ll_master_user_start(&GPSPI2);
    while (!spi_ll_usr_is_done(&GPSPI2)) {}
}

void exercise(void) {
    gpio_ll_output_enable(&GPIO, BL);
    gpio_ll_output_enable(&GPIO, CS);
    gpio_ll_output_enable(&GPIO, DC);
    gpio_ll_set_level(&GPIO, CS, 1);
    spi_ll_enable_mosi(&GPSPI2, 1);
    int previous = -1;
    for (;;) {
        // Snapshot both pins on one APB read, including when A and B change together.
        uint32_t low = ~REG_READ(GPIO_IN_REG);
        int buttons = ((low >> A) & 1) | (((low >> B) & 1) << 1);
        if (buttons == previous) continue;
        gpio_ll_set_level(&GPIO, BL, buttons != 0);
        gpio_ll_set_level(&GPIO, CS, 0);
        if (previous < 0) {
            send(0, 1, 0x11);
            send(0, 1, 0x3a);
            send(1, 1, 0x55);
            send(0, 1, 0x29);
        }
        send(0, 1, 0x2a);
        send(1, 4, 0x35003400);
        send(0, 1, 0x2b);
        send(1, 4, 0x28002800);
        send(0, 1, 0x2c);
        send(1, 4, (buttons & 1 ? 0x000000f8 : 0) | (buttons & 2 ? 0x1f000000 : 0));
        gpio_ll_set_level(&GPIO, CS, 1);
        uart('0' + buttons);
        uart('\n');
        previous = buttons;
    }
}
