PROJECT := hardware/leo68k
SCH := $(PROJECT).kicad_sch
PCB := $(PROJECT).kicad_pcb
OUT := build/review
LAYOUT := $(OUT)/layout
STUDY := $(LAYOUT)/study.kicad_pcb
KICAD := HOME="$(CURDIR)/build/home" kicad-cli

.PHONY: check setup erc drc parity review snapshot test schematic check-schematic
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

# Enable parity automatically with the first footprint. The Step 9 board
# is the bare mechanical envelope. The strict check is always callable.
drc: setup
	if grep -Eq '^[[:space:]]*\(footprint[[:space:]]' $(PCB) ; then \
		$(KICAD) pcb drc --schematic-parity --exit-code-violations -o $(OUT)/drc.rpt $(PCB) ; \
	else \
		echo "Outline only. Schematic parity pending layout (make parity)." ; \
		$(KICAD) pcb drc --exit-code-violations -o $(OUT)/drc.rpt $(PCB) ; \
	fi

parity: setup
	$(KICAD) pcb drc --schematic-parity --exit-code-violations -o $(OUT)/parity.rpt $(PCB)

review: setup
	$(KICAD) sch export pdf -o $(OUT)/schematic.pdf $(SCH)
	python3 scripts/schematic_pdf.py $(OUT)/schematic.pdf
	$(KICAD) sch export netlist --format kicadxml -o $(OUT)/netlist.xml $(SCH)
	$(KICAD) sch export bom -o $(OUT)/bom.csv $(SCH)
	$(KICAD) pcb export pdf --layers F.Cu,In1.Cu,In2.Cu,B.Cu,Edge.Cuts -o $(OUT)/board.pdf $(PCB)

# Review only. Leave all unconnected items in the report. The layout tests
# check placement violations separately from the production DRC and parity.
.PHONY: layout
layout: review
	HOME="$(CURDIR)/build/home" /usr/bin/python3 -m scripts.layout
	$(KICAD) pcb drc --format json -o $(LAYOUT)/drc.json $(STUDY)
	$(KICAD) pcb export pos --format csv --units mm -o $(LAYOUT)/positions.csv $(STUDY)
	$(KICAD) pcb export pdf --black-and-white --layers F.Fab,Edge.Cuts -o $(LAYOUT)/front.pdf $(STUDY)
	$(KICAD) pcb export pdf --black-and-white --mirror --layers B.Fab,Edge.Cuts -o $(LAYOUT)/back.pdf $(STUDY)
	pdfunite $(LAYOUT)/front.pdf $(LAYOUT)/back.pdf $(LAYOUT)/placement.pdf

snapshot: review
	cp $(OUT)/schematic.pdf $(PROJECT).pdf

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
.PHONY: pico-sdk firmware firmware-test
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

rom-test: rom
	/usr/bin/python3 -m unittest discover -s tests -p test_rom.py -v

bringup: rom
	/usr/bin/python3 -m sim.bringup

.PHONY: monitor monitor-test
monitor: map
	$(MAKE) -C rom monitor

monitor-test: monitor
	/usr/bin/python3 -m unittest discover -s tests -p test_monitor.py -v

test: layout rom monitor
	HOME="$(CURDIR)/build/home" /usr/bin/python3 -m unittest discover -s tests -v

.PHONY: site
node_modules/.install-stamp: package.json package-lock.json
	npm ci --ignore-scripts --no-audit --no-fund
	touch $@

site: layout node_modules/.install-stamp
	hugo --cleanDestinationDir
	python3 scripts/check_site.py
