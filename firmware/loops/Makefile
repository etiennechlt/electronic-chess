# Loop rig firmware (measurements/essai-boucles.md), bare CMSIS, no HAL.
# Build:   make                   (Nucleo-G431RB, build/loops.bin)
#          make MCU=STM32G474xx   (Nucleo-G474RE, build/STM32G474xx/loops.bin)
# Config:  make config            (regenerate src/rig_config.h from config/board.yaml)
# Test:    make test              (console logic, on this computer)

CROSS   ?= arm-none-eabi-
CC      := $(CROSS)gcc
OBJCOPY := $(CROSS)objcopy
SIZE    := $(CROSS)size
HOSTCC  ?= cc
PYTHON  ?= $(firstword $(wildcard ../../.venv/bin/python) python3)

MCU     ?= STM32G431xx
BUILD   := build$(if $(filter-out STM32G431xx,$(MCU)),/$(MCU))
TARGET  := $(BUILD)/loops

SRCS := src/startup.c src/main.c src/clock.c src/uart.c src/rig.c src/console.c
OBJS := $(SRCS:src/%.c=$(BUILD)/%.o)

# no floating point anywhere: the soft ABI keeps the FPU off
CPU     := -mcpu=cortex-m4 -mthumb -mfloat-abi=soft
CFLAGS  := $(CPU) -std=c11 -O2 -g -Wall -Wextra -ffunction-sections -fdata-sections \
           -fno-common -MMD -MP -D$(MCU) -Isrc -isystem vendor -isystem ../board/vendor
LDFLAGS := $(CPU) -T ld/loops.ld -nostartfiles --specs=nano.specs --specs=nosys.specs \
           -Wl,--gc-sections -Wl,-Map=$(TARGET).map

all: $(TARGET).bin
	$(SIZE) $(TARGET).elf

$(BUILD)/%.o: src/%.c
	@mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@

$(TARGET).elf: $(OBJS) ld/loops.ld
	$(CC) $(OBJS) $(LDFLAGS) -o $@

$(TARGET).bin: $(TARGET).elf
	$(OBJCOPY) -O binary $< $@

config:
	PYTHONPATH=../.. $(PYTHON) scripts/gen_config.py ../../config/board.yaml src/rig_config.h

test:
	@mkdir -p build
	$(HOSTCC) -std=c11 -Wall -Wextra -Werror -Isrc test/test_console.c src/console.c \
	  -o build/test_console
	build/test_console

flash: $(TARGET).bin
	@echo "Copy $(TARGET).bin onto the NUCLEO drive, or:"
	@echo "  st-flash write $(TARGET).bin 0x8000000"

clean:
	rm -rf build

-include $(OBJS:.o=.d)

.PHONY: all config test flash clean
