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

# Separate image so the original stand-alone LED diagnostic stays byte-identical.
MON := ../build/review/monitor
MFLAGS := -m68030 -msoft-float -Os -std=c11 -ffreestanding -fno-pie -fno-pic \
          -fno-stack-protector -fstack-usage -Wall -Wextra -Werror -I $(INCLUDE)

.PHONY: monitor
monitor: $(MON)/monitor.bin $(MON)/sd.img
	cd $(MON) && sha256sum monitor.bin payload.elf sd.img > SHA256SUMS
	$(CROSS_COMPILE)objdump -h -d $(MON)/monitor.elf > $(MON)/monitor.lst

$(MON):
	mkdir -p $@

$(MON)/boot.o: boot.s Makefile $(INCLUDE)/leo68k_map.inc | $(MON)
	$(CROSS_COMPILE)as -m68030 --fatal-warnings --defsym MONITOR=1 -I $(INCLUDE) -o $@ $<

$(MON)/monitor.o: card.h

$(MON)/%.o: %.c Makefile $(INCLUDE)/leo68k_map.h | $(MON)
	$(CROSS_COMPILE)gcc $(MFLAGS) -c -o $@ $<

$(MON)/monitor.elf: $(MON)/boot.o $(MON)/monitor.o $(MON)/flash.o rom.ld
	$(CROSS_COMPILE)ld --fatal-warnings -T rom.ld -Map=$(MON)/monitor.map -o $@ $(filter %.o,$^)

$(MON)/monitor.bin: $(MON)/monitor.elf
	$(CROSS_COMPILE)objcopy -O binary --gap-fill 0xff $< $@

$(MON)/payload.elf: payload.s payload.ld Makefile $(INCLUDE)/leo68k_map.inc | $(MON)
	$(CROSS_COMPILE)as -m68030 --fatal-warnings -I $(INCLUDE) -o $(MON)/payload.o $<
	$(CROSS_COMPILE)ld --fatal-warnings -x -z max-page-size=0x100 -T payload.ld -o $@ $(MON)/payload.o

$(MON)/sd.img: $(MON)/payload.elf mkimage.py
	python3 mkimage.py $< $@
