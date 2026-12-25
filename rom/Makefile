# The parent makefile generates the board constants before invoking this build.
CROSS_COMPILE ?= m68k-linux-gnu-
OUT := ../build/review/rom
IMAGE := $(OUT)/leo68k
INCLUDE := ../build/include

.PHONY: all
all: $(IMAGE).bin $(IMAGE).lst
	cd $(OUT) && sha256sum leo68k.bin > leo68k.bin.sha256

$(IMAGE).o: boot.s $(INCLUDE)/leo68k_map.inc
	mkdir -p $(OUT)
	$(CROSS_COMPILE)as -m68030 --fatal-warnings -I $(INCLUDE) -o $@ $<

$(IMAGE).elf: $(IMAGE).o rom.ld
	$(CROSS_COMPILE)ld --fatal-warnings -T rom.ld -Map=$(IMAGE).map -o $@ $<

$(IMAGE).bin: $(IMAGE).elf
	$(CROSS_COMPILE)objcopy -O binary --gap-fill 0xff $< $@

$(IMAGE).lst: $(IMAGE).elf
	$(CROSS_COMPILE)objdump -h $< > $@
	$(CROSS_COMPILE)objdump -s -j .vectors $< >> $@
	$(CROSS_COMPILE)objdump -m m68k:68030 -d $< >> $@
