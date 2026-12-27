/* Console on the serial port of the ST-Link.
 *
 * Nobody reads while an answer goes out, so the receiver keeps up to eight
 * characters by itself. One more sets an overrun flag, and RM0440 40.5.6
 * loses everything received until that flag is cleared. */

#include "board.h"

#if CONSOLE_USART != 2
#error "only USART2 reaches the ST-Link of the Nucleo boards"
#endif

#define USART2_FUNCTION 7u

void uart_init(void) {
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    RCC->APB1ENR1 |= RCC_APB1ENR1_USART2EN;
    (void)RCC->APB1ENR1;
    USART2->BRR = (SYSCLK_HZ + CONSOLE_BAUD / 2u) / CONSOLE_BAUD;
    USART2->CR1 = USART_CR1_FIFOEN | USART_CR1_TE | USART_CR1_RE; /* before UE */
    USART2->CR1 |= USART_CR1_UE;
    gpio_alternate(CONSOLE_TX, USART2_FUNCTION);
    gpio_alternate(CONSOLE_RX, USART2_FUNCTION);
}

void uart_put(char c) {
    while (!(USART2->ISR & USART_ISR_TXE)) {
    }
    USART2->TDR = (uint8_t)c;
}

char uart_get(void) {
    while (!(USART2->ISR & USART_ISR_RXNE)) {
        USART2->ICR = USART_ICR_ORECF;
    }
    return (char)USART2->RDR;
}
