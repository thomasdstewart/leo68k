"""Revision E onboard supply, sheet 7."""

from collections import Counter
from pathlib import Path

OUT = Path("build/supply")
SOURCE = Path("hardware/supply")
SOT = "Package_TO_SOT_SMD:"
SO = "Package_SO:"
R = "Resistor_SMD:R_0603_1608Metric"
C = "Capacitor_SMD:C_0603_1608Metric"
BULK = "Capacitor_SMD:C_1210_3225Metric"
POWER = "Resistor_SMD:R_2512_6332Metric"
FET = SOT + "SOT-23"
G = "GND"


class Supply:
    """Group the supply parts by function for the schematic and placement list."""

    def __init__(self, board):
        self.board = board
        self.count = Counter()
        self.rows = []
        self.x = -28

    def group(self, title, *, same_column=False):
        self.title = title
        if same_column:
            self.y += 6
        else:
            self.x += 64
            self.y = 32
        self.board.note(self.x - 23, self.y, self.title, 1.65)
        self.y += 10

    def add(self, prefix, value, fp, names, nets, *, numbers=None, kinds=None):
        self.count[prefix] += 1
        ref = prefix + str(self.count[prefix] + (8 if prefix == "J" else 299))
        signals = nets.split() if isinstance(nets, str) else nets
        # Prevent local labels on other sheets from becoming global by accident.
        shared = {"GND", "VCC", "AUX", "3V3", "MR#", "CLK.0"}
        for net in signals:
            if self.board.nets.get(net, set()) - {"Supply"} and net not in shared:
                raise ValueError(f"{ref} would join {net} to the logic board")
        height = 11 + 2 * ((len(signals) - 1) // 2)
        assert self.x < 438 and self.y + height < 274
        self.board.part(ref, value, self.x, self.y, names, kinds or "p"*len(signals),
                        signals, numbers=numbers, footprint=fp,
                        symbol=prefix if prefix in ("C", "R") else "PD_"+value)
        self.rows.append((ref, value, fp, self.title))
        self.y += height

    def r(self, value, a, b=G, fp=R):
        self.add("R", value, fp, "1 2", [a, b])

    def c(self, value, a, b=G, fp=C):
        self.add("C", value, fp, "1 2", [a, b])

    def divider(self, rail, tap, top, bottom="10k"):
        self.r(top, rail, tap)
        self.r(bottom, tap)

    def input(self):
        self.group("J9   /   fixed 20 V 3 A")
        ids = "A1 A4 A5 A6 A7 A8 A9 A12 B1 B4 B5 B6 B7 B8 B9 B12 S1".split()
        self.add("J", "USB4105-GF-A", "PD:USB4105",
                 ids, "GND PD20 CC1 NC NC NC PD20 GND GND PD20 CC2 NC NC NC PD20 GND GND",
                 numbers=ids)
        self.add("U", "STUSB4500QTR", "Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm",
                 "CC1DB CC1 NC CC2 CC2DB RESET SCL SDA DISCH GND ATTACH ADDR0 ADDR1 "
                 "OK3 GPIO EN_SNK ORIENT VS_DIS ALERT OK2 REG1 VSYS REG2 VDD EP",
                 "CC1 CC1 NC CC2 CC2 GND PSCL PSDA DISCH GND NC GND GND "
                 "NC NC SINK# NC VMON NC OK2# PD_1V2 GND PD_2V7 PD20 GND")
        self.c("4u7 50V", "PD20", fp=BULK)
        for net in ("PD_1V2", "PD_2V7"):
            self.c("1u", net)
        self.r("1k", "PD20", "VMON", POWER)
        self.r("1k", "IN20", "DISCH", POWER)
        self.add("J", "PD NVM", "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
                 "SCL SDA GND", "PSCL PSDA GND")

        self.group("Contract and attachment", same_column=True)
        # Each open drain must sink to release its independent veto.
        for net in ("SINK#", "OK2#"):
            self.divider("PD20", net, "100k", "33k")
            self.add("Q", "2N7002", FET, "G S D", [net, G, "EF_EN"])

        self.group("Input breaker and soft start")
        self.add("U", "TPS259474LRPWR", "PD:RPW0010A",
                 "EN OVLO PG PGTH IN OUT DVDT GND ILM ITIMER",
                 "EF_EN EF_OV V_EN PGTH PD20 IN20 SLEW GND ILIM NC")
        self.divider("PD20", "EF_EN", "133k")
        self.divider("PD20", "EF_OV", "171k")
        self.divider("IN20", "PGTH", "132k")
        self.r("1k24", "ILIM")
        self.c("2n2 50V", "SLEW")
        self.divider("IN20", "V_EN", "100k", "24k")
        self.add("D", "SS34", "Diode_SMD:D_SMB", "K A", "IN20 GND")
        self.c("100n 50V", "PD20")

        self.group("J9   /   transient protection", same_column=True)
        self.add("D", "TVS2200DRVR", "Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm",
                 "GND GND GND IN IN IN EP", "GND GND GND PD20 PD20 PD20 GND")
        for channel in ("CC1", "CC2"):
            self.add("D", "TPD1E10B06DYAR", "Diode_SMD:D_SOD-523", "IO GND", [channel, G])

    def rails(self):
        self.group("VCC   /   5.09 V 10 A")
        self.add("U", "LMZ23610TZ", SOT+"Texas_NDY0011A",
                 "VIN VIN SYNC EN AGND AGND FB SS SH OUT OUT EP",
                 "IN20 IN20 GND V_EN GND GND FB5 SS5 NC VCC VCC GND")
        self.divider("VCC", "FB5", "5k40", "1k")
        self.c("22u 10V", "SS5", fp=BULK)
        for _ in range(4):
            self.c("22u 50V", "IN20", fp=BULK)
        self.c("47n 50V", "IN20")
        for _ in range(3):
            self.c("330u 10V", "VCC", fp="Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D")
        self.c("47n", "VCC")

        self.group("AUX   /   early clock rail")
        self.add("U", "TPS7A2033PDBVR", SOT+"SOT-23-5",
                 "IN GND EN NC OUT", "VCC GND VCC NC AUX")
        self.c("1u", "VCC")
        self.c("1u", "AUX")
        self.add("U", "SN74LVC1G123DCUR", SO+"VSSOP-8_2.3x2mm_P0.5mm",
                 "A B CLR GND Q C RC VCC", "GND CLK_TAP AUX GND CLOCK_OK CK_C CK_RC AUX")
        self.c("100n", "AUX")
        self.r("390", "CLK.0", "CLK_TAP", fp="Resistor_SMD:R_0402_1005Metric")
        self.r("10k", "AUX", "CK_RC")
        self.c("470p", "CK_C", "CK_RC")
        self.r("47k", "CLOCK_OK")

        self.group("Clock veto and I/O enable")
        self.add("U", "TPS3700DDCR", SOT+"SOT-23-6", "OA GND INA INB VDD OB",
                 "IO_EN GND SENSE5 GUARD VCC V_EN")
        self.c("100n", "VCC")
        self.divider("VCC", "SENSE5", "113k")
        self.r("10k", "VCC", "IO_EN")
        # Inhibit the main converter above 4.4 V until CLK.0 retriggers U304.
        self.divider("VCC", "GUARD", "100k")
        self.r("49k9", "GUARD", "GUARD_LOW")
        self.add("Q", "2N7002", FET, "G S D", "CLOCK_OK GND GUARD_LOW")

        self.group("3V3   /   I/O 3 A")
        self.add("U", "TPS62130ARGTR", "Package_DFN_QFN:VQFN-16-1EP_3x3mm_P0.5mm_EP1.68x1.68mm",
                 "SW SW SW PG FB AGND FSW DEF SS AVIN PVIN PVIN EN VOS PGND PGND EP",
                 "BUCK_SW BUCK_SW BUCK_SW MR# FB3 GND GND GND SS3 VCC VCC VCC IO_EN "
                 "3V3 GND GND GND")
        self.add("L", "1uH", "Inductor_SMD:L_Vishay_IHLP-1212",
                 "1 2", "BUCK_SW 3V3")
        self.divider("3V3", "FB3", "31k7")
        self.c("22n", "SS3")
        self.c("22u 10V", "VCC", fp=BULK)
        self.c("100n", "VCC")
        self.c("22u 10V", "3V3", fp=BULK)

        self.group("Fast reset   /   wired OR")
        # TLV9024 PW, outputs 2,1,4,3 (pins 1,2,13,14) all open drain.
        # Channels 1/2 supervise VCC and breaker/clock enable. Channels
        # 3/4 supervise 3V3 undervoltage and overvoltage respectively.
        self.add("U", "TLV9024PWR", SO+"TSSOP-14_4.4x5mm_P0.65mm",
                 "OUT2 OUT1 V+ IN1- IN1+ IN2- IN2+ IN3- IN3+ IN4- IN4+ V- OUT4 OUT3",
                 "MR# MR# VCC VREF UV5 VREF V_EN VREF IO_UV IO_OV VREF GND MR# MR#")
        self.c("100n", "VCC")
        self.divider("3V3", "IO_UV", "3k24")
        self.divider("3V3", "IO_OV", "3k65")
        self.divider("VCC", "UV5", "9k76")
        # REF3425 (without T) has separate force and sense pins.
        self.add("U", "REF3425IDBVR", SOT+"SOT-23-6",
                 "GND_F GND_S EN IN OUT_S OUT_F", "GND GND VCC VCC VREF VREF")
        self.c("100n", "VCC")
        self.c("1u", "VREF")
        for _ in range(2):
            self.c("22u 10V", "3V3", fp=BULK)


def draw_supply(board):
    board.page("Supply", "A2", "06   /   Revision E   /   Integrated supply   /   ENGINEERING HOLD")
    supply = Supply(board)
    supply.input()
    supply.rails()
    board.note(17, 275, "J9 only   /   Program U300 via J10 with J9 at 5 V. Use 3V3 I2C. PDO2 = 20 V 3 A. See usb-power.md.")
    board.note(17, 283, "JP2 independent boot   /   U304 watches CLK.0. U305 inhibits VCC above 4.4 V without clock.")
    board.note(17, 291, "U306 PG and U307 clamp MR#   /   VCC, 3V3 and V_EN interlock. No SD shutdown reserve.")
