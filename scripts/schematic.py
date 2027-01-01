"""Generate the six editable KiCad sheets and their project-local library."""

import argparse
import csv
from pathlib import Path
import re

from scripts.dram import read_packages
from scripts.kicad import Drawing
from sim.clock import DAMPERS, SINKS, TAPS

# TI top views in docs/{dram,refresh,local,timing,southbridge}.md.
# Signal name suffixes denote electrical pin type. Unmarked pins are inputs.
QUAD = "1A 1B 1Y:o 2A 2B 2Y:o GND:v 3Y:o 3A 3B 4Y:o 4A 4B VCC:v"
HEX = "1A 1Y:o 2A 2Y:o 3A 3Y:o GND:v 4Y:o 4A 5Y:o 5A 6Y:o 6A VCC:v"
TRIPLE = "1A 1B 2A 2B 2C 2Y:o GND:v 3Y:o 3A 3B 3C 1Y:o 1C VCC:v"
LOGIC = {
    **dict.fromkeys(("00", "08", "32", "86"), QUAD),
    "02": "1Y:o 1A 1B 2Y:o 2A 2B GND:v 3A 3B 3Y:o 4A 4B 4Y:o VCC:v",
    "04": HEX,
    "07": HEX.replace(":o", ":d"),
    "14": HEX,
    "10": TRIPLE,
    "27": TRIPLE,
    "21": "1A 1B NC:n 1C 1D 1Y:o GND:v 2Y:o 2A 2B NC:n 2C 2D VCC:v",
    "30": "A B C D E F GND:v Y:o NC:n NC:n G H NC:n VCC:v",
    "74": "1CLR# 1D 1CLK 1PRE# 1Q:o 1Q#:o GND:v 2Q#:o 2Q:o 2PRE# 2CLK 2D 2CLR# VCC:v",
    "112": "1CLK 1K 1J 1PRE# 1Q:o 1Q#:o 2Q#:o GND:v 2Q:o 2PRE# 2J 2K 2CLK 2CLR# 1CLR# VCC:v",
    "157": "SEL 1A 1B 1Y:o 2A 2B 2Y:o GND:v 3Y:o 3B 3A 4Y:o 4B 4A G# VCC:v",
    "161": "CLR# CLK A B C D ENP GND:v LOAD# ENT QD:o QC:o QB:o QA:o RCO:o VCC:v",
    "164": "A B QA:o QB:o QC:o QD:o GND:v CLK CLR# QE:o QF:o QG:o QH:o VCC:v",
    "244": "1OE# 1A1 2Y4:t 1A2 2Y3:t 1A3 2Y2:t 1A4 2Y1:t GND:v 2A1 1Y4:t 2A2 1Y3:t 2A3 1Y2:t 2A4 1Y1:t 2OE# VCC:v",
    "245": "DIR A1:b A2:b A3:b A4:b A5:b A6:b A7:b A8:b GND:v B8:b B7:b B6:b B5:b B4:b B3:b B2:b B1:b OE# VCC:v",
    "260": "1A 1B 1C 2A 1Y:o 2Y:o GND:v 2B 2C 2D 2E 1D 1E VCC:v",
    "221": "1A# 1B 1R# 1Q#:o 2Q:o 2C:p 2RC:p GND:v 2A# 2B 2R# 2Q#:o 1Q:o 1C:p 1RC:p VCC:v",
    "273": "CLR# 1Q:o 1D 2D 2Q:o 3Q:o 3D 4D 4Q:o GND:v CLK 5Q:o 5D 6D 6Q:o 7Q:o 7D 8D 8Q:o VCC:v",
    "521": "OE# P0 Q0 P1 Q1 P2 Q2 P3 Q3 GND:v P4 Q4 P5 Q5 P6 Q6 P7 Q7 EQ#:o VCC:v",
    "574": "OE# 1D 2D 3D 4D 5D 6D 7D 8D GND:v CLK 8Q:t 7Q:t 6Q:t 5Q:t 4Q:t 3Q:t 2Q:t 1Q:t VCC:v",
}
CLOCKS = {
    ref: f"CLK.{i}"
    for i, group in enumerate(
        ((188,), (101, 102, 129, 130), (134, 135, 136, 144), (171, 172, 173, 177, 179))
    )
    for ref in group
}
CLOCKS.update({188: "CLK.0F", 144: "CLK.2F", 179: "CLK.3F", 173: "CLK.3F"})
PACKAGES = {
    int(r[1:]): (part, pins[1:])
    for name in ("dram", "local", "refresh", "interface", "reset")
    for r, part, pins in read_packages(name + ".csv")
}


def table(key):
    for block in Path("docs/parts.md").read_text().split("```text\n")[1:]:
        head, *rows = block.split("```")[0].splitlines()
        if head.split()[0] == key:
            return [
                (row[0] + str(i) if key == "RC" else str(int(row[0]) + i - 1), pin)
                for line in rows
                for row in [line.split()]
                for i, pin in enumerate(row[1:], 1)
                if pin != "-"
            ]
    raise ValueError(key)


class LegacyBoard(Drawing):
    # Separate the drawing-reviewed assignments from generic logic packages.
    with Path("hardware/footprints.csv").open() as stream:
        footprints = {}
        for row in csv.DictReader(stream):
            if row["ref"] in footprints:
                raise ValueError(f"Duplicate footprint for {row['ref']}")
            footprints[row["ref"]] = row["footprint"]

    def part(self, ref, *args, **kwargs):
        if ref in self.footprints:
            if kwargs.get("footprint"):
                raise ValueError(f"Remove duplicate footprint for {ref}")
            kwargs["footprint"] = self.footprints[ref]
        super().part(ref, *args, **kwargs)

    def two(self, ref, value, x, y, a, b):
        symbol = ref.rstrip("0123456789")
        fp = {"C": "Capacitor_SMD:C_0603_1608Metric", "R": "Resistor_SMD:R_0603_1608Metric"}
        # Bulk cases and the regulator network need part-specific lands.
        if ref in ("C1", "C2", "C3", "C20", "C24", "C26", "C27", "C28", "C41", "C49", "C50"):
            fp.pop("C")
        self.part(ref, value, x, y, "1 2", "pp", [a, b], symbol=symbol, footprint=fp.get(symbol, ""))

    def cap(self, n, x, y, net, value="100n"):
        self.two(f"C{n}", value, x, y, net, "GND")

    def pull(self, n, x, y, net, rail="VCC", value="10k"):
        self.two(f"R{n}", value, x, y, rail, net)

    def pack(self, n, x, y, rail, nets, value="47k"):
        self.part(
            f"RN{n}", "8x" + value, x, y, "COM 1 2 3 4 5 6 7 8", "p" * 9, [rail, *nets], symbol="Bus8"
        )

    def probes(self, start, x, y, nets, cols):
        for i, net in enumerate(nets.split()):
            self.part(
                f"TP{start+i}",
                net,
                x + 34 * (i % cols),
                y + 10 * (i // cols),
                "PAD",
                "p",
                net,
                symbol="TP",
                footprint="TestPoint:TestPoint_Pad_D1.0mm",
            )

    def row(self, x, y, pitch, numbers):
        for col, n in enumerate(numbers):
            part, nets = PACKAGES[n]
            pins = LOGIC[re.search(r"74[A-Z]+(\d+)", part)[1]].split()
            size = len(pins)
            if part.endswith("PWR"):
                length = 6.5 if size == 20 else 5
                fp = f"TSSOP-{size}_4.4x{length}mm_P0.65mm"
            elif size == 20:
                fp = "SOIC-20W_7.5x12.8mm_P1.27mm"
            else:
                fp = f"SOIC-{size}_3.9x{8.7 if size==14 else 9.9}mm_P1.27mm"
            cx = x + pitch * col
            self.part(
                f"U{n}",
                part,
                cx,
                y,
                [s.split(":")[0] for s in pins],
                "".join(s.split(":")[1] if ":" in s else "i" for s in pins),
                [CLOCKS[n] if s == "CLK" else s for s in nets],
                footprint="Package_SO:" + fp,
            )
            self.cap(n, cx, y + 27, nets[-1])

    def power(self):
        self.page("Power", "A2", "01   /   Sequenced supplies and reset")
        self.note(
            17,
            24,
            "J1   Internal rail test pads   /   VCC = 5 V    AUX = 3.3 V clock    3V3 = interface    /   Interlock sinks MR#",
        )
        self.part(
            "J1",
            "RAIL TEST",
            40,
            37,
            "5V RET 5V RET 3V3 RET AUX RET RESET# RET",
            "ssppspspdp",
            "VCC GND VCC GND 3V3 GND AUX GND MR# GND",
        )
        for i, rail in enumerate(("VCC", "3V3", "AUX")):
            self.cap(1 + i, 95 + 60 * i, 37, rail, ("100u", "47u", "10u")[i])
            self.cap(4 + i, 95 + 60 * i, 48, rail, "1u")
        self.note(
            17, 63, "U187   /   4.816 V minimum falling trip    /   Hold MR# low through clock startup"
        )
        self.part(
            "U187",
            "TPS389001DSER",
            40,
            78,
            "SENSE GND MR# VDD CT RESET#",
            "ivivpd",
            "SENSE GND MR# VCC CT SUP_OK",
        )
        self.cap(187, 40, 93, "VCC")
        self.pull(1, 96, 78, "SENSE", value="32.4k 0.1%")
        self.pull(2, 96, 93, "SENSE", "GND", "10k 0.1%")
        self.cap(7, 152, 78, "CT", "10n 10%")
        self.pull(3, 152, 93, "SUP_OK")
        self.pull(4, 208, 78, "MR#")
        self.two("SW1", "RESET", 208, 93, "MR#", "GND")
        self.two("JP1", "HOLD", 264, 78, "MR#", "GND")
        self.pull(5, 264, 93, "CPU_RESET#", value="680 1%")
        for i in (1, 2, 3):
            for pad in (1, 2):
                self.connect(f"C{i}.{pad}", f"C{i+3}.{pad}")
        self.connect("R1.2", "R2.2")
        self.connect("R4.2", "JP1.1")
        self.note(17, 103, "R1, R2   /   selected for 0.1% total including temperature and ageing")
        self.note(17, 112, "Rail and reset probes   /   F12 does not feed the supervisor")
        self.probes(
            1,
            40,
            126,
            "GND VCC 3V3 AUX SENSE CT MR# SUP_OK PGOOD CPU_RESET# HALT# CPU_OK RESET_ALLOW ENABLE",
            7,
        )
        self.note(
            17,
            158,
            "Fit JP1 for external reset. Fit JP2 on IO for independent CPU operation with RUN held low.",
        )
        self.note(
            17,
            166,
            "AUX follows the VCC ramp through U303. Establish CLK before VCC reaches 4.75 V.",
        )
        self.note(
            17, 174, "Keep all rails valid during operation. J4 and SWD must never supply the board."
        )
        self.note(
            17, 182, "C101 through C208 follow the matching package references on the functional sheets."
        )

        self.note(17, 195, "Remote reset   /   fit JP3 only for service with power off", 2)
        self.note(17, 203, "Three rises on GPIO31 inside KEY_WIN. PULSE completes even when RUN and READY fall.")
        self.row(40, 216, 76, [201, 202, 203, 204])
        self.two("R58", "1k", 40, 257, "RST_REQ", "KEY_IN")
        self.pull(59, 40, 270, "KEY_IN", "GND")
        self.pull(61, 40, 283, "RP_RUN", "GND", "47k")
        self.pull(62, 116, 257, "POR_RC")
        self.cap(53, 116, 270, "POR_RC")
        for i, timer in enumerate("AB"):
            self.pull(56 + i, 192 + i * 76, 257, "TR_" + timer)
            self.two(f"C{51+i}", "100n", 192 + i * 76, 270, "TC_" + timer, "TR_" + timer)
        self.part("Q1", "2N7002", 344, 216, "G S D", "ipd", "SINK GND MR_SINK")
        self.pull(60, 344, 243, "SINK", "GND")
        self.two("JP3", "REMOTE", 344, 257, "MR_SINK", "MR#")

    def cpu(self):
        self.page("CPU", "A3", "02   /   MC68030RC25 and clock distribution")
        bias = "BR BGACK STERM CBACK CDIS MMUDIS IPL0 IPL2".split()
        inputs = set(bias + "CIIN DSACK0 DSACK1 AVEC BERR HALT IPL1 CLK".split())
        unused = "DBEN ECS OCS RMC BG STATUS REFILL CBREQ IPEND NC".split()
        translation = {"RESET": "CPU_RESET#", "CLK": "CLK.0C", "R/W": "RW", "SIZ0": "S0", "SIZ1": "S1"}

        def cpu_net(s):
            if s in unused:
                return "NC"
            return translation.get(s, s + "#" if s in inputs or s in ("AS", "DS", "CIOUT") else s)

        def kind(s):
            if s in ("VCC", "GND"):
                return "v"
            if s in inputs:
                return "i"
            if s == "NC":
                return "n"
            if s == "RESET":
                return "b"
            return "b" if re.fullmatch("D[0-9]+", s) else "t"

        pads = dict((s, p) for p, s in table("RC"))
        buses = [f"{bus}{i}" for bus in "AD" for i in range(32)]
        rest = [(p, s) for p, s in table("RC") if s not in buses]
        order = [(pads[s], s) for s in buses[:32]] + sorted(rest)[:32]
        order += list(reversed([(pads[s], s) for s in buses[32:]] + sorted(rest)[32:]))
        numbers, names = zip(*order)
        self.part(
            "U1",
            "MC68030RC25",
            48,
            33,
            names,
            [kind(s) for s in names],
            [cpu_net(s) for s in names],
            numbers=numbers,
            width=13,
        )
        self.note(92, 24, "X1   /   16 MHz start    /   24.9 MHz option    /   branch damping")
        self.part("X1", "CMOS-16MHz", 117, 38, "EN GND OUT VDD", "ivov", "AUX GND XO AUX")
        self.part(
            "U2",
            "CDCV304PW",
            180,
            38,
            "CLKIN OE Y0 GND Y1 VDD Y2 Y3",
            "iiovovoo",
            "XO AUX CLK.0 GND CLK.1S AUX CLK.2 CLK.3",
            footprint="Package_SO:TSSOP-8_4.4x3mm_P0.65mm",
        )
        self.cap(8, 117, 53, "AUX")
        self.cap(9, 180, 53, "AUX")
        self.probes(20, 221, 39, "XO CLK.0 CLK.1 CLK.2 CLK.3 GND", 3)
        self.note(281, 99, "Clocks   /   see R317 on Supply")
        for i, (value, source, load) in enumerate((
            ("12", "CLK.0", "CLK.0C"), ("27", "CLK.0", "CLK.0F"),
            ("10", "CLK.1S", "CLK.1"), ("10", "CLK.2", "CLK.2F"),
            ("10", "CLK.3", "CLK.3F"),
        )):
            self.part(f"R{70+i}", value, 301, 113+12*i, "1 2", "pp", [source, load],
                      symbol="R", footprint="Resistor_SMD:R_0201_0603Metric")
        self.note(92, 67, "Bypass at each PGA supply pin   /   local bulk")
        for i in range(10):
            self.cap(10 + i, 110 + 37 * (i % 5), 78 + i // 5 * 10, "VCC")
        self.cap(20, 294, 78, "VCC", "10u")
        self.note(92, 101, "Inactive inputs and bus idle bias   /   RN common on pin 1")
        for i, net in enumerate(bias + ["IPL1", "AS", "DS", "CIOUT"]):
            self.pull(10 + i, 112 + 51 * (i % 4), 113 + i // 4 * 10, net + "#")
        for i in range(8):
            self.pack(
                1 + i,
                112 + 51 * (i % 4),
                149 + 20 * (i // 4),
                "VCC",
                [f"{'A' if i<4 else 'D'}{8*(i%4)+j}" for j in range(8)],
            )
        self.pack(9, 47, 181, "VCC", "RW FC0 FC1 FC2 S0 S1 NC NC".split())
        self.probes(30, 111, 190, "AS# DS# RW DSACK0# DSACK1# BERR#", 3)
        self.note(17, 209, "PGA pad IDs follow the Motorola bottom view. Mirror for socket top.", 1.15)

    def dram(self):
        self.page("DRAM", "A2", "03   /   32 MiB fast page DRAM")
        groups = [
            "Sequencer, bank capture and termination",
            "Byte masks and row / column selection",
            "Address drivers, strobes and data",
            "Byte transceivers and refresh combining gates",
        ]
        for i, group in enumerate(groups):
            self.note(17, 26 + 45 * i, group)
            self.row(44, 37 + 45 * i, 62, range(101 + 7 * i, 108 + 7 * i))
        names = [s for _, s in table("SIMM")]

        def contact(s):
            if s.startswith("PRD"):
                return "NC"
            if s.startswith("A"):
                return "M" + s
            return {"VDD": "VCC", "VSS": "GND"}.get(s, s)

        def direction(s):
            if s.startswith("DQ"):
                return "b"
            if s in ("VSS", "VDD"):
                return "v"
            if s.startswith("PRD"):
                return "p"
            return "n" if s == "NC" else "i"

        self.part(
            "J2",
            "MT16D832M-6",
            48,
            217,
            names,
            [direction(s) for s in names],
            [contact(s) for s in names],
            width=11,
        )
        self.note(17, 205, "J2   /   72 contacts   /   DQ1 = D0")
        self.note(91, 205, "Socket bypass and idle bias   /   RAS and CAS are independent at every contact")
        for i in range(3):
            self.cap(21 + i, 112 + 49 * i, 217, "VCC")
        self.cap(24, 259, 217, "VCC", "22u")
        for i in range(4):
            self.pack(10 + i, 112 + 49 * i, 239, "VCC", [f"DQ{8*i+j+1}" for j in range(8)])
            for j, strobe in enumerate(("RAS", "CAS")):
                self.pull(22 + i + 4 * j, 112 + 49 * i, 259 + 10 * j, f"{strobe}{i}#")
        self.pull(30, 308, 259, "WE#")
        self.probes(40, 310, 217, "WE# RAS0# RAS1# RAS2# RAS3# CAS0# CAS1# CAS2# CAS3# BUSY MUX GO", 4)
        self.probes(52, 112, 287, "MA0 MA10 DQ1 DQ9 DQ17 DQ25 GND", 7)

    def control(self):
        self.page("Control", "A1", "04   /   Refresh, local bus and boot flash")
        for i, (start, end, title) in enumerate(
            (
                (129, 137, "Divider, startup shifts and grants"),
                (138, 145, "Slot decode, reset release and LED sink"),
                (146, 154, "Range and function decode"),
                (155, 163, "Peripheral window, interrupt level and ROM"),
                (164, 172, "Access qualification and timeout"),
                (173, 181, "Sequencing, overlay latch and port acknowledge"),
                (182, 186, "Flash isolation and timeout priority"),
            )
        ):
            self.note(17, 26 + 46 * i, title)
            self.row(46, 37 + 46 * i, 70, [*range(start, end + 1)] + ([188] if i == 6 else []))
        self.note(
            17,
            350,
            "U3   /   Socketed PH DIP    /    JP4 open protects writes    /    fit only with power off",
        )
        names = [s for _, s in table("PH")]

        def flash_net(s):
            return {"VSS": "GND", "VDD": "VCC", "CE#": "FLASH#", "OE#": "FLASH_OE#", "WE#": "FLASH_WE#"}.get(
                s, s.replace("DQ", "FD")
            )

        self.part(
            "U3",
            "SST39SF040-70-4C-PHE",
            46,
            365,
            names,
            ["v" if s in ("VDD", "VSS") else "b" if s.startswith("DQ") else "i" for s in names],
            [flash_net(s) for s in names],
            width=11,
        )
        self.cap(25, 46, 405, "VCC")
        self.pack(14, 110, 365, "VCC", [f"FD{i}" for i in range(8)])
        self.pull(31, 110, 389, "FLASH#")
        self.pull(32, 110, 405, "IO_ACK", "GND", "47k")
        self.pull(33, 171, 365, "LED_A", value="1k 1%")
        self.two("LED1", "RED", 171, 380, "LED_K", "LED_A")
        self.two("R34", "4.7k", 171, 395, "LED_K", "VCC")
        self.connect("R33.2", "LED1.2")
        self.connect("LED1.1", "R34.1")
        self.note(430, 300, "Front edge   /   LED2  5V     LED3  RESET     LED4  HALT")
        for i, signal in enumerate(("POWER", "RESET", "HALT")):
            x = 455 + i * 70
            anode = signal + "_LED_A"
            cathode = signal + "_LED_K" if i else "GND"
            self.pull(51 + i, x, 310, anode, value="1k 1%")
            self.two(f"LED{2+i}", "RED", x, 325, cathode, anode)
            self.connect(f"R{51+i}.2", f"LED{2+i}.2")
            if i:
                self.two(f"R{53+i}", "4.7k", x, 340, cathode, "VCC")
                self.connect(f"LED{2+i}.1", f"R{53+i}.1")
        self.note(240, 350, "Startup, refresh and timeout probes   /   DLY and I taps are observation only")
        self.probes(
            60,
            251,
            365,
            "RUN RUN_S WARM INIT8 DONE REF_R# REF_C# REQ LOCK PEND IO_READ TC7 "
            "DLY1 DLY2 DLY3 DLY4 DLY5 DLY6 DLY7 DLY8 DLY9 DLY10 DLY11 GND "
            "I1 I2 I3 I4 I5 I6 I7 LED_K OVERLAY FLASH# FD0 LOCAL_ACK",
            12,
        )
        self.probes(96, 251, 401, "AS_OK DS_OK OPEN IO_REQ IO_ACK IO_DONE AVEC# GND", 8)
        self.note(17, 418, "Flash service   /   U180 bit 2 arms after overlay removal    /    U207 clocks WE# on F1")
        self.row(46, 429, 70, range(205, 209))
        self.two("JP4", "WRITE", 331, 429, "ISP_LOCK", "GND")
        self.pull(63, 401, 429, "ISP_LOCK")
        self.pull(64, 471, 429, "FLASH_WE#")

    def rp(self):
        # RP2350 datasheet tables 1674-79, plus exposed ground pad.
        pins = {}
        with Path("spec/rp2354b.csv").open() as source:
            for row in csv.DictReader(source):
                pins[int(row["pin"])] = ("GP" + row["gpio"], row["signal"], "b")
        for p in (5, 15, 24, 29, 41, 50, 60, 76):
            pins[p] = ("IOVDD", "3V3", "v")
        for p in (10, 32, 51):
            pins[p] = ("DVDD", "1V1", "v")
        pins.update(
            {
                30: ("XIN", "XIN", "p"),
                31: ("XOUT", "XOUT", "p"),
                33: ("SWCLK", "SWCLK", "i"),
                34: ("SWDIO", "SWDIO", "b"),
                35: ("RUN", "RP_RUN", "i"),
                59: ("ADC_AVDD", "3V3", "v"),
                61: ("VREG_AVDD", "AVREG", "p"),
                62: ("VREG_PGND", "GND", "v"),
                63: ("VREG_LX", "LX", "o"),
                64: ("VREG_VIN", "3V3", "v"),
                65: ("VREG_FB", "1V1", "i"),
                66: ("USB_DM", "DM", "b"),
                67: ("USB_DP", "DP", "b"),
                68: ("USB_OTP_VDD", "3V3", "v"),
                69: ("QSPI_IOVDD", "3V3", "v"),
                75: ("QSPI_SS", "BOOT#", "b"),
                81: ("EP", "GND", "v"),
            }
        )
        for i, name in enumerate(("SD3", "SCLK", "SD0", "SD2", "SD1"), 70):
            pins[i] = ("QSPI_" + name, "NC", "b")
        names, nets, kinds = zip(*(pins[p] for p in range(1, 82)))
        self.part("U4", "RP2354B", 53, 132, names, kinds, nets, width=15)
        self.part("L1", "3.3uH", 124, 132, "1 2", "ps", "LX 1V1", symbol="L")
        self.cap(26, 173, 132, "1V1", "4.7u COUT")
        self.cap(27, 222, 132, "3V3", "10u CIN")
        self.pull(35, 271, 132, "AVREG", "3V3", "33")
        self.cap(28, 320, 132, "AVREG", "4.7u")
        for i in range(14):
            self.cap(
                29 + i,
                124 + 41 * (i % 7),
                145 + 10 * (i // 7),
                "3V3" if i < 11 else "1V1",
                "4.7u" if i == 12 else "100n",
            )
        self.connect("L1.2", "C26.1")
        self.connect("R35.2", "C28.1")
        self.probes(104, 405, 132, "1V1 GND", 1)
        self.note(
            103, 166, "12 MHz reference    /    RUN isolation    /    BOOTSEL    /    SWD (sense only)"
        )
        self.part("Y1", "ABM8-272-T3", 125, 179, "XI CASE XO CASE", "pppp", "XIN GND XTAL GND")
        self.two("R36", "1k", 125, 194, "XTAL", "XOUT")
        self.cap(43, 177, 179, "XIN", "15p")
        self.cap(44, 177, 194, "XTAL", "15p")
        self.two("R37", "1k", 230, 179, "P_RESET#", "RP_RUN")
        self.two("JP2", "RP HOLD", 230, 194, "GND", "RP_RUN")
        self.two("R38", "1k", 283, 179, "BOOT#", "BS")
        self.two("SW2", "BOOTSEL", 283, 194, "GND", "BS")
        self.part(
            "J3", "SWD", 341, 179, "VTREF CLK GND DATA RUN GND", "p" * 6, "3V3 SWCLK GND SWDIO RP_RUN GND"
        )
        self.connect("R37.2", "JP2.2")
        self.connect("R38.2", "SW2.2")
        self.connect("C43.2", "C44.2")
        self.probes(106, 402, 179, "RP_RUN F_ACK OFFER", 1)

    def io(self):
        self.page("IO", "A2", "05   /   Southbridge and peripherals")
        self.note(
            17,
            26,
            "U189 to U192 and U200 run on 3V3   /   VCC is 5 V    /   keep both rails on with U4 absent",
        )
        self.row(46, 37, 73, range(189, 195))
        self.row(46, 78, 73, range(195, 201))
        self.note(17, 119, "U4   /   QFN-80 + EP")
        self.note(
            103,
            119,
            "1.1 V buck   /   select C26 and C27 under bias   /   feedback at C26   /   C41 at pad 32",
        )
        self.rp()
        self.note(103, 211, "U195   /   disable bias on 5 V side")
        self.pull(49, 200, 211, "BUS_OE#")
        self.pull(50, 252, 211, "READ_OE#")
        self.note(17, 224, "Default low during reset    /    no supply or reset path from USB to the CPU")
        for i, net in enumerate("RAW_ACK RP_READY RP_IRQ F_ACK F_READY F_IRQ".split()):
            self.pull(39 + i, 42 + 52 * (i % 3), 236 + i // 3 * 11, net, "GND", "4.7k")
        for i, bus in enumerate(("REPLY", "WD")):
            self.pack(15 + i, 200 + i * 52, 236, "GND", [f"{bus}{j}" for j in range(8)])
        contacts = "A1 A4 A5 A6 A7 A8 A9 A12 B1 B4 B5 B6 B7 B8 B9 B12 S1".split()
        self.part(
            "J4", "USB4105-GF-A", 306, 233, contacts, "p" * len(contacts),
            "GND VBUS DATA_CC1 USB_DP USB_DM NC VBUS GND "
            "GND VBUS DATA_CC2 USB_DP USB_DM NC VBUS GND GND",
            numbers=contacts, symbol="PD_USB4105-GF-A",
        )
        self.pull(65, 360, 234, "DATA_CC1", "GND", "5.1k")
        self.pull(66, 360, 244, "DATA_CC2", "GND", "5.1k")
        self.part("U5", "SN74LVC1G17DBV", 396, 236, "NC A GND Y VCC", "nivov", "NC VBUS GND USB_SENSE 3V3")
        self.cap(45, 420, 249, "3V3")
        self.pull(45, 376, 253, "VBUS", "GND", "100k")
        self.two("R46", "27", 300, 294, "DM", "USB_DM")
        self.two("R47", "27", 366, 294, "DP", "USB_DP")
        self.note(
            17,
            259,
            "3V3 only    /    SPI0 card    /    UART1 radio module    /    I2C1 RTC module    /    front panel",
        )
        self.part(
            "J5",
            "microSD",
            43,
            271,
            "DAT2 CS CMD VDD CLK GND DAT0 DAT1 CD COM SH",
            "p" * 11,
            "DAT2 SD_CS# SD_TX 3V3 SD_CLK GND SD_RX DAT1 SD_CD# GND GND",
        )
        self.part(
            "J6", "ESP32-C3", 114, 271, "VCC GND RX TX EN GND", "p" * 6, "3V3 GND ESP_RX ESP_TX ESP_EN GND"
        )
        self.part(
            "J7",
            "DS3231",
            180,
            271,
            "VCC GND SDA SCL INT GND",
            "p" * 6,
            "3V3 GND RTC_SDA RTC_SCL RTC_INT# GND",
        )
        self.part(
            "J8",
            "Panel",
            246,
            271,
            "SW0 SW1 GND OUT0 OUT1 GND",
            "p" * 6,
            "SWITCH0 SWITCH1 GND LAMP0 LAMP1 GND",
        )
        self.pack(17, 308, 271, "3V3", "DAT1 DAT2 SD_CS# SD_CD# SD_RX SD_TX ESP_TX ESP_RX".split(), "10k")
        self.pack(18, 388, 271, "3V3", "RTC_SDA RTC_SCL RTC_INT# SWITCH0 SWITCH1 NC NC NC".split(), "4.7k")
        for i in range(3):
            self.cap(46 + i, 42 + i * 65, 292, "3V3")
        self.cap(49, 42, 303, "3V3", "10u")
        self.cap(50, 107, 303, "3V3", "22u")
        self.pull(48, 172, 303, "ESP_EN", "GND", "10k")
        self.note(282, 204, "J4   /   ESD to ground at the connector   /   pin 1 to line")
        for i, signal in enumerate(("USB_DM", "USB_DP", "VBUS")):
            self.part(f"D{i+1}", "TPD1E05U06DPYR", 298 + 54 * i, 216,
                      "IO GND", "pp", [signal, "GND"])
        self.probes(109, 230, 292, "PENDING F_READY IPL1# GND", 2)


class Board(LegacyBoard):
    """Main board. Older clock alternatives still derive from LegacyBoard."""

    def note(self, x, y, text, size=1.4):
        if text.startswith('X1   /'):
            text = 'X1   /   16 MHz   /   U2 and U6 always enabled'
        super().note(x, y, text, size)

    def part(self, ref, value, x, y, names, kinds, nets, **kwargs):
        if ref in ('R70', 'R71', 'R72', 'R73', 'R74'):
            return
        if ref in TAPS:
            value = nets = TAPS[ref]
        if ref == 'U2':
            nets = 'XO AUX CLK.0 GND CLK.1 AUX CLK.2 CLK.3'
            super().part('U6', value, 332, y, names, kinds,
                         'XO AUX CLK.4 GND CLK.5 AUX CLK.6 CLK.7', **kwargs)
            self.cap(70, 332, 53, 'AUX')
        nets = nets.split() if isinstance(nets, str) else list(nets)
        for j, pin in enumerate(kwargs.get('numbers') or range(1, len(nets)+1)):
            key = f'{ref}.{pin}'
            if key in SINKS:
                if not nets[j].startswith('CLK.'):
                    raise ValueError(key)
                nets[j] = SINKS[key]
        super().part(ref, value, x, y, names, kinds, nets, **kwargs)

    def cpu(self):
        super().cpu()
        self.pages['CPU'] = 'A2'

        self.note(20, 225, '16 MHz CLOCK DISTRIBUTION    /    Revision E    /    ENGINEERING HOLD', 2)
        self.note(20, 235, 'One damper per receiver.   R317 taps CLK.0 before R70.')
        for n, (ref, (source, leg, ohms)) in enumerate(DAMPERS.items()):
            x, y = 44+90*(n//4), 251+14*(n%4)
            super().part(ref, str(ohms), x, y, '1 2', 'pp', [source, leg],
                         symbol='R', footprint='Resistor_SMD:R_0201_0603Metric')
            receiver = next(pin for pin, name in SINKS.items() if name == leg)
            test = next((tp for tp, name in TAPS.items() if name == leg), '')
            self.note(x+13, y, f'{receiver}   {test}', 1.3)


def build():
    board = Board()
    for draw in (board.power, board.cpu, board.dram, board.control, board.io):
        draw()
    from scripts.integrated import draw_supply
    draw_supply(board)
    assert len(PACKAGES) == 107 and all(f"U{n}" in board.refs for n in PACKAGES)
    return board


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without rewriting")
    args = parser.parse_args()
    board = build()
    for path, data in board.files():
        if args.check:
            if path.read_text() != data:
                raise SystemExit(f"Out of date: {path} (run make schematic)")
        else:
            path.write_text(data)
    print(f"6 child sheets, {len(board.refs)} components, {len(board.nets)} named nets")


if __name__ == "__main__":
    main()
