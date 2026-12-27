/* The rig console on this computer, over standard input and output, with
 * a made-up converter: sample i of a square is 100 x row + 10 x column +
 * i % 7. Lets the Python side talk to the real parser and formatter
 * (tests/test_looplink.py). */
#include <stdio.h>
#include <unistd.h>

#include "console.h"

static void put(char c) {
    if (write(STDOUT_FILENO, &c, 1) != 1) {
        _exit(1);
    }
}

static bool listen(uint32_t period_ticks, uint32_t row, uint32_t column, uint32_t gain,
                   uint16_t *samples) {
    for (uint32_t i = 0; i < LISTEN_SAMPLES; i++) {
        samples[i] = (uint16_t)(100u * row + 10u * column + i % 7u);
    }
    /* gain 8 on the white king stands for a converter that never answers */
    return !(period_ticks == 278u && gain == 8u);
}

int main(void) {
    console_t console = {.put = put, .listen = listen, .crystal = true};
    char c;
    while (read(STDIN_FILENO, &c, 1) == 1) {
        console_feed(&console, c);
    }
    return 0;
}
