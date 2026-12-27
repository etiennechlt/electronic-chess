/* Reset code and vector table. No interrupt is used: everything polls, so
 * nothing can come between a burst and its record. */

#include <stdint.h>

extern uint32_t _etext, _sdata, _edata, _sbss, _ebss, _estack, _second_block;

int main(void);

void Reset_Handler(void) {
    /* Erratum ES0431 2.2.6: the first access to each 16 KB of memory after a
     * reset may be lost, so it must not be a write that matters. */
    (void)*(volatile uint32_t *)&_sdata;
    (void)*(volatile uint32_t *)&_second_block;
    const uint32_t *from = &_etext;
    for (uint32_t *to = &_sdata; to < &_edata; to++) {
        *to = *from++;
    }
    for (uint32_t *to = &_sbss; to < &_ebss; to++) {
        *to = 0u;
    }
    main();
    for (;;) {
    }
}

static void Fault_Handler(void) {
    for (;;) {
    }
}

typedef void (*handler_t)(void);

__attribute__((section(".isr_vector"), used)) static const handler_t vectors[16] = {
    (handler_t)&_estack,
    Reset_Handler,
    Fault_Handler, /* NMI */
    Fault_Handler, /* hard fault */
    Fault_Handler, /* memory management */
    Fault_Handler, /* bus fault */
    Fault_Handler, /* usage fault */
};
