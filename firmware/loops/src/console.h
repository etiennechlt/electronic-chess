/* Text console of the loop rig, free of any hardware access so that it
 * runs on a PC too (test/test_console.c).
 *
 *   i                          identity and timing
 *   s <class> <gain> [square]  one burst and one record per square
 *   h                          help
 *
 * A scan answers one "# scan" line, one line per square (name, samples,
 * sum of the samples), then "# end". Anything wrong answers "# error". */

#ifndef CONSOLE_H
#define CONSOLE_H

#include <stdbool.h>
#include <stdint.h>

#include "rig_config.h"

#define CONSOLE_LINE_MAX 32u

/* One burst on `row`, one record of LISTEN_SAMPLES on `column`; false when
 * the converter never answered. */
typedef bool (*console_listen_t)(uint32_t period_ticks, uint32_t row, uint32_t column,
                                 uint32_t gain, uint16_t *samples);

typedef struct {
    void (*put)(char c);
    console_listen_t listen;
    bool crystal; /* clocked by the crystal, or by the internal oscillator */
    char line[CONSOLE_LINE_MAX];
    uint32_t length;
    bool overflow;
} console_t;

void console_feed(console_t *con, char c);
void console_identity(const console_t *con);

#endif
