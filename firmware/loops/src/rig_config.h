/* Generated from config/board.yaml by scripts/gen_config.py. Do not edit. */
#ifndef RIG_CONFIG_H
#define RIG_CONFIG_H

#define SYSCLK_HZ 170000000u
#define CONSOLE_BAUD 921600u
#define CONSOLE_USART 2
#define CONSOLE_TX GPIOA, 2u
#define CONSOLE_RX GPIOA, 3u

/* burst on a row loop, then silence, then one record on a column loop */
#define BURST_CYCLES 4u
#define BLANKING_NS 8000u
#define SETTLE_US 1000u
#define LISTEN_SAMPLES 224u

/* converter clock and sampling time, as register codes */
#define ADC_CLOCK_DIV 4u
#define ADC_CKMODE 3u
#define ADC_CYCLES_PER_SAMPLE 19u
#define ADC_SAMPLING 1u

/* name, burst period in ticks of the core clock */
#define N_CLASSES 12u
#define CLASS_TABLE { \
    {"black_pawn", 785u}, \
    {"black_knight", 717u}, \
    {"black_bishop", 649u}, \
    {"black_rook", 591u}, \
    {"black_queen", 536u}, \
    {"black_king", 491u}, \
    {"white_pawn", 447u}, \
    {"white_knight", 412u}, \
    {"white_bishop", 372u}, \
    {"white_rook", 336u}, \
    {"white_queen", 304u}, \
    {"white_king", 278u} }

/* timer 1 channel, port, pin */
#define RIG_SQUARES 3u
#define ROW_TABLE { \
    {1u, GPIOA, 8u}, \
    {2u, GPIOA, 9u}, \
    {3u, GPIOA, 10u} }

/* port, pin, converter, input, op-amp, its input, converter and input hearing it */
#define COLUMN_TABLE { \
    {GPIOA, 1u, ADC1, 2u, OPAMP1, 0u, ADC1, 13u}, \
    {GPIOB, 0u, ADC1, 15u, OPAMP2, 2u, ADC2, 16u}, \
    {GPIOA, 7u, ADC2, 4u, OPAMP1, 2u, ADC1, 13u} }

#endif
