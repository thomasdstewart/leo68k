PROJECT := hardware/leo68k
SCH := $(PROJECT).kicad_sch
PCB := $(PROJECT).kicad_pcb
OUT := build/review
LAYOUT := $(OUT)/layout
CROSS_COMPILE ?= m68k-linux-gnu-
MMU := $(OUT)/mmu
BOARD := $(OUT)/board
KICAD := HOME="$(CURDIR)/build/home" kicad-cli

.PHONY: check setup erc drc parity review snapshot test schematic check-schematic render
check: check-schematic erc drc test

schematic:
	python3 -m scripts.schematic

check-schematic:
	python3 -m scripts.schematic --check

setup:
	mkdir -p build/home $(OUT)
	$(KICAD) version > $(OUT)/kicad-version.txt
	grep '^9\.' $(OUT)/kicad-version.txt

erc: setup
	$(KICAD) sch erc --exit-code-violations -o $(OUT)/erc.rpt $(SCH)

# Check every physical connection and the complete schematic association.
drc: setup
	mkdir -p $(LAYOUT)
	$(KICAD) pcb drc --schematic-parity --exit-code-violations --format json -o $(LAYOUT)/drc.json $(PCB)

parity: drc

review: setup
	$(KICAD) sch export pdf -o $(OUT)/schematic.pdf $(SCH)
	python3 scripts/schematic_pdf.py $(OUT)/schematic.pdf
	$(KICAD) sch export netlist --format kicadxml -o $(OUT)/netlist.xml $(SCH)
	$(KICAD) sch export bom -o $(OUT)/bom.csv $(SCH)
	$(KICAD) pcb export pdf --mode-separate --layers F.Cu,In1.Cu,In2.Cu,B.Cu --common-layers Edge.Cuts -o $(OUT)/ $(PCB)
	pdfunite $(foreach layer,F_Cu In1_Cu In2_Cu B_Cu,$(OUT)/leo68k-$(layer).pdf) $(OUT)/board.pdf
	python3 scripts/pcb_pdf.py $(OUT)/board.pdf

# Review plots stay outside the public Pages and CI artifact directories.
.PHONY: plots
plots: drc
	mkdir -p build/plots
	$(KICAD) pcb export gerbers --no-protel-ext --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts -o build/plots/ $(PCB)
	$(KICAD) pcb export drill --excellon-separate-th --generate-map -o build/plots/ $(PCB)

.PHONY: layout
layout: review
	HOME="$(CURDIR)/build/home" /usr/bin/python3 -m scripts.layout
	$(KICAD) pcb export pos --format csv --units mm -o $(LAYOUT)/positions.csv $(PCB)
	$(KICAD) pcb export pdf --black-and-white --layers F.Fab,F.Silkscreen,Edge.Cuts -o $(LAYOUT)/front.pdf $(PCB)
	$(KICAD) pcb export pdf --black-and-white --mirror --layers B.Fab,B.Silkscreen,Edge.Cuts -o $(LAYOUT)/back.pdf $(PCB)
	pdfunite $(LAYOUT)/front.pdf $(LAYOUT)/back.pdf $(LAYOUT)/placement.pdf
	python3 scripts/pcb_pdf.py $(LAYOUT)/placement.pdf

# KiCad's ray tracing varies between runs. Reuse each view until the PCB changes.
render: setup
	@set -e; \
	hash=$$(sha256sum $(PCB) | cut -d' ' -f1); \
	previous=$$(cat $(PROJECT)-3d.sha256 2>/dev/null || true); \
	for face in front back; do \
		case $$face in front) side=top ;; back) side=bottom ;; esac; \
		image=$(PROJECT)-3d-$$face.png; \
		if [ "$$previous" != "$$hash" ] || [ ! -s "$$image" ]; then \
			$(KICAD) pcb render --side "$$side" --quality high --width 2400 --height 1700 \
				-o "$(OUT)/board-3d-$$face.png" $(PCB); \
			cp "$(OUT)/board-3d-$$face.png" "$$image"; \
		else \
			cp "$$image" "$(OUT)/board-3d-$$face.png"; \
		fi; \
	done; \
	echo "$$hash" > $(PROJECT)-3d.sha256

snapshot: layout render
	cp $(OUT)/schematic.pdf $(PROJECT).pdf
	cp $(OUT)/board.pdf $(PROJECT)-board.pdf
	cp $(LAYOUT)/placement.pdf $(PROJECT)-assembly.pdf

.PHONY: mechanical
mechanical: drc
	HOME="$(CURDIR)/build/home" /usr/bin/python3 -m unittest discover -s tests -p test_mechanical.py -v

.PHONY: indicators
indicators: layout
	python3 -m sim.indicators
	HOME="$(CURDIR)/build/home" /usr/bin/python3 -m unittest discover -s tests -p test_indicators.py -v

.PHONY: map dram refresh local timing southbridge
southbridge:
	python3 -m scripts.southbridge

timing:
	python3 -m sim.report

local:
	python3 -m scripts.local

refresh:
	python3 -m scripts.refresh

dram:
	python3 -m scripts.dram

map:
	python3 -m scripts.gen_map

# SDK checkout stays outside the source tree. Pin TinyUSB via the SDK gitlink.
PICO_SDK_PATH ?= $(CURDIR)/build/pico/sdk
PICO_SDK_REV := a1438dff1d38bd9c65dbd693f0e5db4b9ae91779
.PHONY: pico-sdk firmware firmware-test sd-test
pico-sdk:
	test -d "$(PICO_SDK_PATH)/.git" || git clone --depth 1 --branch 2.2.0 https://github.com/raspberrypi/pico-sdk.git "$(PICO_SDK_PATH)"
	test "$$(git -C "$(PICO_SDK_PATH)" rev-parse HEAD)" = "$(PICO_SDK_REV)"
	git -C "$(PICO_SDK_PATH)" submodule update --init --depth 1 lib/tinyusb

firmware: map
	PICO_SDK_PATH="$(PICO_SDK_PATH)" cmake -G Ninja -S firmware/rp2354b -B build/pico/firmware -DCMAKE_BUILD_TYPE=Release
	cmake --build build/pico/firmware --parallel 4
	mkdir -p $(OUT)/firmware
	cp build/pico/firmware/leo_io.elf build/pico/firmware/leo_io.bin build/pico/firmware/leo_io.dis $(OUT)/firmware/
	arm-none-eabi-size $(OUT)/firmware/leo_io.elf
	/usr/bin/python3 -m scripts.check_firmware
	/usr/bin/python3 -m scripts.service_time

firmware-test: map
	/usr/bin/python3 -m unittest discover -s tests -p test_firmware.py -v

.PHONY: rom rom-test bringup
rom: map
	$(MAKE) -C rom

sd-test: monitor
	/usr/bin/python3 -m unittest discover -s tests -p test_sd.py -v

rom-test: rom
	/usr/bin/python3 -m unittest discover -s tests -p test_rom.py -v

bringup: rom
	/usr/bin/python3 -m sim.bringup

.PHONY: monitor monitor-test
monitor: map
	$(MAKE) -C rom monitor

monitor-test: monitor
	/usr/bin/python3 -m unittest discover -s tests -p test_monitor.py -v

test: drc layout rom monitor $(MMU)/supervisor.elf $(BOARD)/sd.img
	HOME="$(CURDIR)/build/home" /usr/bin/python3 -m unittest discover -s tests -v

.PHONY: site
node_modules/.install-stamp: package.json package-lock.json
	npm ci --ignore-scripts --no-audit --no-fund
	touch $@

site: layout render node_modules/.install-stamp
	hugo --cleanDestinationDir
	python3 scripts/check_site.py

# Engineering hold. Never publish plots or PCBA files to Pages.
.PHONY: jlc-review
jlc-review: check-schematic erc drc layout
	HOME="$(CURDIR)/build/home" /usr/bin/python3 -m scripts.jlcpcb

.PHONY: order-snapshot order-check
order-snapshot: jlc-review snapshot
	python3 -m scripts.order snapshot

order-check: jlc-review
	python3 -m scripts.order compare

# Local engineering evidence only. The DC mesh additionally needs SciPy and Pillow.
.PHONY: verify-candidate
verify-candidate: power-controller check timing bringup pico-sdk firmware jlc-review site
	cd build/jlcpcb && sha256sum --quiet -c SHA256SUMS
	HOME="$(CURDIR)/build/home" OPENBLAS_NUM_THREADS=1 /usr/bin/python3 -m scripts.distribution
	/usr/bin/python3 -m scripts.candidate

# NetBSD downloads are opt-in. The normal test suite uses a tiny local Git repo.
.PHONY: netbsd-source netbsd-check
netbsd-source:
	python3 netbsd/source.py --fetch

netbsd-check:
	python3 netbsd/source.py

# Opt-in full cross-build. The ordinary checks need no NetBSD checkout.
.PHONY: netbsd-reference netbsd-audit
netbsd-reference: netbsd-check
	python3 -m netbsd.reference
	$(MAKE) netbsd-audit

netbsd-audit: netbsd-check monitor
	grep -Fx "NetBSD/src $$(cat netbsd/revision)" build/netbsd/virt68k/versions.txt
	cd build/netbsd/virt68k && sha256sum -c SHA256SUMS
	LEO_TEST_GENERIC=1 PYTHONPATH="tests:$$PYTHONPATH" /usr/bin/python3 -m unittest -v test_monitor.MonitorTests.test_reserved_text

# Freestanding linked supervisor test, independent of the full NetBSD tree.
.PHONY: mmu-test
$(MMU)/supervisor.elf: netbsd/mmu.s netbsd/mmu.ld
	mkdir -p $(MMU)
	$(CROSS_COMPILE)as --fatal-warnings -m68030 -o $(MMU)/supervisor.o $<
	$(CROSS_COMPILE)ld --fatal-warnings -T netbsd/mmu.ld -o $@ $(MMU)/supervisor.o
	$(CROSS_COMPILE)objdump -hd $@ > $(MMU)/supervisor.lst

mmu-test: $(MMU)/supervisor.elf
	/usr/bin/python3 -m unittest discover -s tests -p test_mmu.py -v

.PHONY: board-test
$(BOARD)/board.elf: netbsd/board.s rom/payload.ld map
	mkdir -p $(BOARD)
	$(CROSS_COMPILE)as --fatal-warnings -m68030 -I build/include -o $(BOARD)/board.o $<
	$(CROSS_COMPILE)ld --fatal-warnings -z max-page-size=0x100 -T rom/payload.ld -o $@ $(BOARD)/board.o
	$(CROSS_COMPILE)objdump -hd $@ > $(BOARD)/board.lst

$(BOARD)/sd.img: $(BOARD)/board.elf rom/mkimage.py
	python3 rom/mkimage.py $< $@

board-test: rom monitor $(BOARD)/sd.img
	/usr/bin/python3 -m unittest discover -s tests -p test_board.py -v

# Steps 15E and 15F use the Step 15B cross tools. Keep downloads out of normal CI.
LEO_KERNEL := build/netbsd/leo68k
.PHONY: netbsd-kernel netbsd-boot
netbsd-kernel: map
	python3 -m netbsd.kernel
	$(MAKE) netbsd-boot

netbsd-boot: monitor
	cd $(LEO_KERNEL) && sha256sum -c SHA256SUMS
	python3 -m netbsd.elf $(LEO_KERNEL)/netbsd
	python3 rom/mkimage.py $(LEO_KERNEL)/netbsd $(LEO_KERNEL)/sd.img
	/usr/bin/python3 -m netbsd.boot

# Step 16. Explicit opt-in for the cross sysroot and separate 68030 emulator.
SHELL_OUT := build/netbsd/shell
SHELL_CORE := build/netbsd/hatari/obj/src/hatari
.PHONY: netbsd-userland netbsd-shell-kernel netbsd-emulator netbsd-shell-image netbsd-shell-test netbsd-shell netbsd-shell-run
netbsd-userland:
	python3 -m netbsd.userland

netbsd-shell-kernel: map
	python3 -m netbsd.kernel SHELL

netbsd-emulator: map
	python3 -m sim.shell.build

netbsd-shell-image:
	python3 -m netbsd.ramdisk

netbsd-shell-test: monitor
	python3 -m sim.shell.boot

netbsd-shell: netbsd-shell-kernel
	$(MAKE) netbsd-shell-image
	$(MAKE) netbsd-shell-test

netbsd-shell-run: monitor
	cd $(SHELL_OUT) && sha256sum -c SHA256SUMS
	@if test -t 0; then \
		saved=$$(stty -g) || exit 1; \
		trap 'stty "$$saved"' EXIT HUP INT TERM; \
		stty -echo -icanon min 1 time 0 || exit 1; \
	fi; \
	$(SHELL_CORE) $(OUT)/monitor/monitor.bin $(SHELL_OUT)/sd.img

# Step 17. Only the simulator's disposable copy is writable.
.PHONY: netbsd-sd-kernel netbsd-sd-image netbsd-sd-test netbsd-sd
netbsd-sd-kernel: map
	python3 -m netbsd.kernel SDROOT

netbsd-sd-image:
	python3 -m netbsd.ramdisk --sd

netbsd-sd-test: monitor
	python3 -m sim.shell.sd

netbsd-sd: netbsd-sd-kernel
	$(MAKE) netbsd-sd-image
	$(MAKE) netbsd-sd-test

# Step 18. Keep the ESP-IDF and NetBSD builds outside the offline tests.
ESP_OUT := build/esp32c3
ESP_IDF_REV := ea1c174c1cbb7348bd8ba0ff1eb306246938dd80
ESP_LWIP_REV := fd432e4ee2cfb7f7f1c7eb7227e0173412e7b84e
.PHONY: esp-check esp32c3 esp-peer network-test netbsd-pppd netbsd-network-kernel
.PHONY: netbsd-network-image netbsd-usb-test netbsd-network-test netbsd-network

esp-check:
	test -n "$(IDF_PATH)"
	test "$$(git -C "$(IDF_PATH)" rev-parse HEAD)" = "$(ESP_IDF_REV)"
	test "$$(git -C "$(IDF_PATH)/components/lwip/lwip" rev-parse HEAD)" = "$(ESP_LWIP_REV)"

esp32c3: esp-check
	cmake -G Ninja -B $(ESP_OUT) -S firmware/esp32c3 -DIDF_TARGET=esp32c3 -DPYTHON="$$(command -v python3)" $(ESP_CMAKE_ARGS)
	cmake --build $(ESP_OUT) --parallel 3
	cd $(ESP_OUT) && sha256sum bootloader/bootloader.bin partition_table/partition-table.bin leo_gateway.bin >SHA256SUMS

esp-peer: esp-check
	python3 -m sim.network.build

network-test:
	/usr/bin/python3 -m unittest discover -s tests -p test_network.py -v

netbsd-pppd:
	python3 -m netbsd.pppd

netbsd-network-kernel: map
	python3 -m netbsd.kernel NETWORK

netbsd-network-image:
	python3 -m netbsd.ramdisk --network

netbsd-usb-test: monitor
	python3 -m sim.network.boot --usb-only

netbsd-network-test: monitor esp-peer
	python3 -m sim.network.boot

netbsd-network: netbsd-network-kernel netbsd-pppd
	$(MAKE) netbsd-network-image
	$(MAKE) netbsd-network-test

# External LEO-PD-01 controller, separate from the RP2354B data firmware.
.PHONY: power-controller
power-controller:
	mkdir -p build/power
	arm-none-eabi-gcc -std=c11 -Os -mcpu=cortex-m4 -mthumb -Wall -Wextra -Werror \
		-ffreestanding -nostdlib -T firmware/power/f401.ld firmware/power/controller.c -o build/power/control.elf
	arm-none-eabi-size build/power/control.elf
	arm-none-eabi-objcopy -O binary build/power/control.elf build/power/control.bin
