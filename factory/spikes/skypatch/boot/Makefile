# Bare-metal bootloader spike, arm-zephyr-eabi-gcc from the Zephyr SDK.
#   make -C boot OUT=/tmp/sk/boot
OUT ?= build
READELF ?= $(shell find /opt/zephyr-sdk -name arm-zephyr-eabi-readelf -type f 2>/dev/null | head -1)
CROSS_CC ?= $(if $(READELF),$(READELF:readelf=gcc),arm-zephyr-eabi-gcc)
OBJCOPY ?= $(if $(READELF),$(READELF:readelf=objcopy),arm-zephyr-eabi-objcopy)
CFLAGS := -std=c11 -mcpu=cortex-m4 -mthumb -Os -g -Wall -Wextra -Werror -ffreestanding -fno-builtin
LDFLAGS := -T boot.ld -nostdlib -Wl,--gc-sections -Wl,--build-id=none

all: $(OUT)/boot.elf $(OUT)/boot.bin

$(OUT)/boot.elf: boot.c boot.ld
	@mkdir -p $(OUT)
	$(CROSS_CC) $(CFLAGS) $(LDFLAGS) -o $@ boot.c
	$(READELF) -l $@ | grep -q "LOAD" || { echo "boot.elf has no LOAD segment"; exit 1; }

# boot.bin is the raw image for the LoadBinary route; the chain loads boot.elf.
$(OUT)/boot.bin: $(OUT)/boot.elf
	$(OBJCOPY) -O binary $< $@

clean:
	rm -rf $(OUT)

.PHONY: all clean