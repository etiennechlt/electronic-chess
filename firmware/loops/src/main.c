/* Loop rig on a Nucleo-G431RB: a console that sends bursts and returns
 * raw records. Everything is worked out on the computer. */

#include "board.h"
#include "console.h"

int main(void) {
    const bool crystal = clock_init();
    uart_init();
    rig_init();
    static console_t console;
    console = (console_t){.put = uart_put, .listen = rig_listen, .crystal = crystal};
    console_identity(&console);
    for (;;) {
        console_feed(&console, uart_get());
    }
}
