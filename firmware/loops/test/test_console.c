/* Host-side test of the rig console:
 * cc -Isrc test/test_console.c src/console.c && ./a.out */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "console.h"

static char out[64 * 1024];
static size_t out_len;
static struct {
    uint32_t period_ticks, row, column, gain;
} calls[16];
static uint32_t n_calls;
static uint32_t fail_at; /* 1-based call that times out, 0 for never */

static void put(char c) {
    assert(out_len + 1u < sizeof out);
    out[out_len++] = c;
    out[out_len] = '\0';
}

/* Each square answers with its own steady value: 100, 101, ... */
static bool listen(uint32_t period_ticks, uint32_t row, uint32_t column, uint32_t gain,
                   uint16_t *samples) {
    assert(n_calls < 16u);
    calls[n_calls].period_ticks = period_ticks;
    calls[n_calls].row = row;
    calls[n_calls].column = column;
    calls[n_calls].gain = gain;
    n_calls++;
    for (uint32_t i = 0; i < LISTEN_SAMPLES; i++) {
        samples[i] = (uint16_t)(100u + 3u * row + column);
    }
    return n_calls != fail_at;
}

static void send(console_t *con, const char *text) {
    out_len = 0;
    out[0] = '\0';
    n_calls = 0;
    while (*text) {
        console_feed(con, *text++);
    }
}

static uint32_t count(const char *needle) {
    uint32_t n = 0;
    for (const char *at = strstr(out, needle); at; at = strstr(at + 1, needle)) {
        n++;
    }
    return n;
}

static void test_a_scan_reads_the_nine_squares_row_by_row(console_t *con) {
    send(con, "s 0 1\n");
    assert(n_calls == 9u);
    assert(calls[0].row == 0u && calls[0].column == 0u);
    assert(calls[1].row == 0u && calls[1].column == 1u);
    assert(calls[8].row == 2u && calls[8].column == 2u);
    assert(calls[4].period_ticks == 785u && calls[4].gain == 1u);
    assert(strncmp(out, "# scan class=0 name=black_pawn burst_hz=216561 ", 47) == 0);
    assert(strstr(out, " gain=1 clock=crystal\r\n"));
    assert(strstr(out, "\r\nb1,101,101,"));
    assert(strstr(out, "\r\na2,103,103,"));
    /* the last field is the sum: 224 samples of 108 */
    assert(strstr(out, ",108,24192\r\n# end\r\n"));
    assert(count("\n") == 11u);
}

static void test_one_square_can_be_read_alone(console_t *con) {
    send(con, "s 11 8 c2\n");
    assert(n_calls == 1u);
    assert(calls[0].period_ticks == 278u && calls[0].gain == 8u);
    assert(calls[0].row == 1u && calls[0].column == 2u);
    assert(strstr(out, "name=white_king"));
    assert(strstr(out, "\r\nc2,105,"));
    assert(count("\n") == 3u);
}

static void test_wrong_commands_are_named_and_send_no_burst(console_t *con) {
    static const char *const wrong[][2] = {
        {"x\n", "# error unknown command"},
        {"s\n", "# error class"},
        {"s 12 1\n", "# error class"},
        {"s zero 1\n", "# error class"},
        {"s 4294967296 1\n", "# error class"},
        {"s 0\n", "# error gain"},
        {"s 0 3\n", "# error gain"},
        {"s 0 1 d1\n", "# error square"},
        {"s 0 1 b4\n", "# error square"},
        {"s 0 1 b22\n", "# error square"},
        {"s 0 1 b2 b3\n", "# error square"},
        {"scan 0 1\n", "# error unknown command"},
    };
    for (size_t i = 0; i < sizeof wrong / sizeof wrong[0]; i++) {
        send(con, wrong[i][0]);
        assert(n_calls == 0u);
        assert(strncmp(out, wrong[i][1], strlen(wrong[i][1])) == 0);
        assert(count("\n") == 1u);
    }
}

static void test_a_silent_converter_stops_the_scan(console_t *con) {
    fail_at = 5u;
    send(con, "s 0 1\n");
    fail_at = 0u;
    assert(n_calls == 5u);
    assert(strstr(out, "# error converter timeout on b2\r\n"));
    assert(!strstr(out, "# end"));
}

static void test_line_endings_and_long_lines(console_t *con) {
    send(con, "\r\n\n");
    assert(out_len == 0u);
    send(con, "s 0 1 a1\r\n");
    assert(n_calls == 1u);
    send(con, "sssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssssss 0 1\n");
    assert(n_calls == 0u && strncmp(out, "# error line too long", 21) == 0);
    send(con, "s 0 1 a1\n");
    assert(n_calls == 1u);
}

static void test_identity_reports_a_missing_crystal(console_t *con) {
    send(con, "i\n");
    assert(strcmp(out, "# loops fs_hz=2236842 samples=224 cycles=4 blanking_ns=8000 "
                       "clock=crystal\r\n# end\r\n") == 0);
    con->crystal = false;
    send(con, "i\n");
    con->crystal = true;
    assert(strstr(out, "clock=internal"));
}

int main(void) {
    console_t con = {.put = put, .listen = listen, .crystal = true};
    test_a_scan_reads_the_nine_squares_row_by_row(&con);
    test_one_square_can_be_read_alone(&con);
    test_wrong_commands_are_named_and_send_no_burst(&con);
    test_a_silent_converter_stops_the_scan(&con);
    test_line_endings_and_long_lines(&con);
    test_identity_reports_a_missing_crystal(&con);
    puts("console: all tests passed");
    return 0;
}
