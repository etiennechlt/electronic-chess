/* What the hardware files of the loop rig share. */

#ifndef BOARD_H
#define BOARD_H

#include <stdbool.h>
#include <stdint.h>

#include "rig_config.h"
#include "stm32g4xx.h"

#define TICKS_PER_US (SYSCLK_HZ / 1000000u)

static inline void gpio_analog(GPIO_TypeDef *port, uint32_t pin) {
    port->MODER |= 3u << (2u * pin);
}

static inline void gpio_alternate(GPIO_TypeDef *port, uint32_t pin, uint32_t function) {
    const uint32_t shift = 4u * (pin & 7u);
    volatile uint32_t *select = &port->AFR[pin >> 3u];
    *select = (*select & ~(0xFu << shift)) | (function << shift);
    port->MODER = (port->MODER & ~(3u << (2u * pin))) | (2u << (2u * pin));
}

/* clock.c: true on the crystal, false on the internal oscillator */
bool clock_init(void);
void delay_us(uint32_t us);

/* uart.c */
void uart_init(void);
void uart_put(char c);
char uart_get(void);

/* rig.c: one burst on a row loop, one record of LISTEN_SAMPLES on a column
 * loop; false when the converter never answered */
void rig_init(void);
bool rig_listen(uint32_t period_ticks, uint32_t row, uint32_t column, uint32_t gain,
                uint16_t *samples);

#endif
