/* Text console of the loop rig: parsing, scan order and formatting. */

#include "console.h"

#include <stddef.h>
#include <string.h>

typedef struct {
    const char *name;
    uint32_t period_ticks;
} class_t;

static const class_t classes[N_CLASSES] = CLASS_TABLE;

typedef struct {
    uint32_t klass, gain;
    uint32_t first, count; /* squares, numbered row by row */
} request_t;

static void put_text(const console_t *con, const char *text) {
    while (*text) {
        con->put(*text++);
    }
}

static void put_number(const console_t *con, uint32_t value) {
    char digits[11];
    uint32_t at = sizeof digits - 1u;
    digits[at] = '\0';
    do {
        digits[--at] = (char)('0' + value % 10u);
        value /= 10u;
    } while (value);
    put_text(con, &digits[at]);
}

static void put_field(const console_t *con, const char *key, uint32_t value) {
    con->put(' ');
    put_text(con, key);
    con->put('=');
    put_number(con, value);
}

static void put_end_of_line(const console_t *con) {
    put_text(con, "\r\n");
}

static void put_timing(const console_t *con) {
    put_field(con, "fs_hz", SYSCLK_HZ / ADC_CLOCK_DIV / ADC_CYCLES_PER_SAMPLE);
    put_field(con, "samples", LISTEN_SAMPLES);
    put_field(con, "cycles", BURST_CYCLES);
    put_field(con, "blanking_ns", BLANKING_NS);
}

static void put_clock(const console_t *con) {
    put_text(con, con->crystal ? " clock=crystal" : " clock=internal");
    put_end_of_line(con);
}

static void put_error(const console_t *con, const char *text) {
    put_text(con, "# error ");
    put_text(con, text);
    put_end_of_line(con);
}

static void put_end(const console_t *con) {
    put_text(con, "# end");
    put_end_of_line(con);
}

static void put_square(const console_t *con, uint32_t square) {
    con->put((char)('a' + square % RIG_SQUARES));
    con->put((char)('1' + square / RIG_SQUARES));
}

void console_identity(const console_t *con) {
    put_text(con, "# loops");
    put_timing(con);
    put_clock(con);
    put_end(con);
}

static void put_help(const console_t *con) {
    put_text(con, "# i identity | s <class> <gain 1 2 4 8> [square] scan | h help");
    put_end_of_line(con);
    for (uint32_t k = 0; k < N_CLASSES; k++) {
        put_text(con, "# class ");
        put_number(con, k);
        con->put(' ');
        put_text(con, classes[k].name);
        put_end_of_line(con);
    }
    put_end(con);
}

/* Next word of a line, cut in place; NULL when there is none left. */
static char *next_word(char **rest) {
    char *at = *rest;
    while (*at == ' ') {
        at++;
    }
    if (*at == '\0') {
        *rest = at;
        return NULL;
    }
    char *word = at;
    while (*at != ' ' && *at != '\0') {
        at++;
    }
    if (*at == ' ') {
        *at++ = '\0';
    }
    *rest = at;
    return word;
}

/* Small decimal number, or `invalid` for anything else. */
static uint32_t parse_number(const char *word, uint32_t invalid) {
    uint32_t value = 0u;
    if (!word || strlen(word) > 2u) {
        return invalid;
    }
    for (; *word; word++) {
        if (*word < '0' || *word > '9') {
            return invalid;
        }
        value = 10u * value + (uint32_t)(*word - '0');
    }
    return value;
}

/* Returns the reason a scan request is refused, NULL when it is valid. */
static const char *parse_request(char *rest, request_t *request) {
    request->klass = parse_number(next_word(&rest), N_CLASSES);
    if (request->klass >= N_CLASSES) {
        return "class must be 0 to 11";
    }
    request->gain = parse_number(next_word(&rest), 0u);
    if (request->gain != 1u && request->gain != 2u && request->gain != 4u && request->gain != 8u) {
        return "gain must be 1, 2, 4 or 8";
    }
    request->first = 0u;
    request->count = RIG_SQUARES * RIG_SQUARES;
    const char *square = next_word(&rest);
    if (!square) {
        return NULL;
    }
    uint32_t column = (uint32_t)(square[0] - 'a');
    uint32_t row = square[1] ? (uint32_t)(square[1] - '1') : RIG_SQUARES;
    if (strlen(square) != 2u || column >= RIG_SQUARES || row >= RIG_SQUARES || next_word(&rest)) {
        return "square must be a1 to c3";
    }
    request->first = row * RIG_SQUARES + column;
    request->count = 1u;
    return NULL;
}

static void put_record(const console_t *con, uint32_t square, const uint16_t *samples) {
    uint32_t sum = 0u;
    put_square(con, square);
    for (uint32_t i = 0; i < LISTEN_SAMPLES; i++) {
        con->put(',');
        put_number(con, samples[i]);
        sum += samples[i];
    }
    con->put(',');
    put_number(con, sum);
    put_end_of_line(con);
}

static void scan(const console_t *con, const request_t *request) {
    static uint16_t samples[LISTEN_SAMPLES];
    const class_t *klass = &classes[request->klass];
    put_text(con, "# scan");
    put_field(con, "class", request->klass);
    put_text(con, " name=");
    put_text(con, klass->name);
    put_field(con, "burst_hz", (SYSCLK_HZ + klass->period_ticks / 2u) / klass->period_ticks);
    put_timing(con);
    put_field(con, "gain", request->gain);
    put_clock(con);
    for (uint32_t square = request->first; square < request->first + request->count; square++) {
        if (!con->listen(klass->period_ticks, square / RIG_SQUARES, square % RIG_SQUARES,
                         request->gain, samples)) {
            put_text(con, "# error converter timeout on ");
            put_square(con, square);
            put_end_of_line(con);
            return;
        }
        put_record(con, square, samples);
    }
    put_end(con);
}

static void execute(const console_t *con, char *line) {
    char *rest = line;
    const char *word = next_word(&rest);
    request_t request;
    if (!word) {
        return;
    }
    if (strcmp(word, "i") == 0) {
        console_identity(con);
    } else if (strcmp(word, "h") == 0) {
        put_help(con);
    } else if (strcmp(word, "s") == 0) {
        const char *refused = parse_request(rest, &request);
        if (refused) {
            put_error(con, refused);
        } else {
            scan(con, &request);
        }
    } else {
        put_error(con, "unknown command, h for help");
    }
}

void console_feed(console_t *con, char c) {
    if (c != '\r' && c != '\n') {
        if (con->length + 1u < CONSOLE_LINE_MAX) {
            con->line[con->length++] = c;
        } else {
            con->overflow = true;
        }
        return;
    }
    con->line[con->length] = '\0';
    if (con->overflow) {
        put_error(con, "line too long");
    } else {
        execute(con, con->line);
    }
    con->length = 0u;
    con->overflow = false;
}
