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

.PHONY: rom rom-test bringup
rom: map
	$(MAKE) -C rom

rom-test: rom
	/usr/bin/python3 -m unittest discover -s tests -p test_rom.py -v

bringup: rom
	/usr/bin/python3 -m sim.bringup

test: layout rom
	HOME="$(CURDIR)/build/home" /usr/bin/python3 -m unittest discover -s tests -v

.PHONY: site
node_modules/.install-stamp: package.json package-lock.json
	npm ci --ignore-scripts --no-audit --no-fund
	touch $@

site: layout node_modules/.install-stamp
	hugo --cleanDestinationDir
	python3 scripts/check_site.py
