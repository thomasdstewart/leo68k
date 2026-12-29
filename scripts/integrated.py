"""Generate the Revision D KiCad project from the held C logic and supply table."""

import csv
from collections import Counter
from pathlib import Path
import shutil
import subprocess

from scripts import kicad
from scripts.schematic import Board

OUT = Path("build/rev-d")
SOURCE = Path("hardware/rev-d")
SOT = "Package_TO_SOT_SMD:"
SO = "Package_SO:"
R = "Resistor_SMD:R_0603_1608Metric"
C = "Capacitor_SMD:C_0603_1608Metric"
BULK = "Capacitor_SMD:C_1210_3225Metric"
POWER = "Resistor_SMD:R_2512_6332Metric"
FET = SOT + "SOT-23"
G = "GND"


class Supply:
    """The centre of each group is a placement preference, in board mm."""

    def __init__(self, board):
        self.board = board
        self.count = Counter()
        self.rows = []
        self.x = -28

    def group(self, title, x, y, *, same_column=False):
        self.title = title
        self.location = (x, y)
        if same_column:
            self.y += 6
        else:
            self.x += 64
            self.y = 32
        self.board.note(self.x - 23, self.y, self.title, 1.65)
        self.y += 10

    def add(self, prefix, value, fp, names, nets, *, numbers=None, fixed=None, kinds=None):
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
        self.rows.append((ref, value, fp, self.title, *(fixed or self.location), int(bool(fixed))))
        self.y += height

    def r(self, value, a, b=G, fp=R):
        self.add("R", value, fp, "1 2", [a, b])

    def c(self, value, a, b=G, fp=C, fixed=None):
        self.add("C", value, fp, "1 2", [a, b], fixed=fixed)

    def divider(self, rail, tap, top, bottom="10k"):
        self.r(top, rail, tap)
        self.r(bottom, tap)

    def input(self):
        self.group("J9   /   fixed 20 V 3 A", 65, 12)
        ids = "A1 A4 A5 A6 A7 A8 A9 A12 B1 B4 B5 B6 B7 B8 B9 B12 S1".split()
        self.add("J", "USB4105-GF-A", "PD:USB4105",
                 ids, "GND PD20 CC1 NC NC NC PD20 GND GND PD20 CC2 NC NC NC PD20 GND GND",
                 numbers=ids, fixed=(65, 3.675))
        self.add("U", "STUSB4500QTR", "Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm",
                 "CC1DB CC1 NC CC2 CC2DB RESET SCL SDA DISCH GND ATTACH ADDR0 ADDR1 "
                 "OK3 GPIO EN_SNK ORIENT VS_DIS ALERT OK2 REG1 VSYS REG2 VDD EP",
                 "CC1 CC1 NC CC2 CC2 GND PSCL PSDA DISCH GND NC GND GND "
                 "NC NC SINK# NC VMON NC OK2# PD_1V2 GND PD_2V7 PD20 GND", fixed=(65, 15))
        self.c("4u7 50V", "PD20", fp=BULK)
        for net in ("PD_1V2", "PD_2V7"):
            self.c("1u", net)
        self.r("1k", "PD20", "VMON", POWER)
        self.r("1k", "IN20", "DISCH", POWER)
        self.add("J", "PD NVM", "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
                 "SCL SDA GND", "PSCL PSDA GND", fixed=(53, 12))

        self.group("Contract and attachment", 76, 19, same_column=True)
        # Each open drain must sink to release its independent veto.
        for net in ("SINK#", "OK2#"):
            self.divider("PD20", net, "100k", "33k")
            self.add("Q", "2N7002", FET, "G S D", [net, G, "EF_EN"])

        self.group("Input breaker and soft start", 90, 15)
        self.add("U", "TPS259474LRPWR", "PD:RPW0010A",
                 "EN OVLO PG PGTH IN OUT DVDT GND ILM ITIMER",
                 "EF_EN EF_OV V_EN PGTH PD20 IN20 SLEW GND ILIM NC", fixed=(90, 15))
        self.divider("PD20", "EF_EN", "133k")
        self.divider("PD20", "EF_OV", "171k")
        self.divider("IN20", "PGTH", "132k")
        self.r("1k24", "ILIM")
        self.c("2n2 50V", "SLEW")
        self.divider("IN20", "V_EN", "100k", "24k")
        self.add("D", "SS34", "Diode_SMD:D_SMB", "K A", "IN20 GND", fixed=(97, 15))
        self.c("100n 50V", "PD20", fixed=(85, 15))

    def rails(self):
        self.group("VCC   /   5.09 V 10 A", 118, 22)
        self.add("U", "LMZ23610TZ", SOT+"Texas_NDY0011A",
                 "VIN VIN SYNC EN AGND AGND FB SS SH OUT OUT EP",
                 "IN20 IN20 GND V_EN GND GND FB5 SS5 NC VCC VCC GND", fixed=(135, 22))
        self.divider("VCC", "FB5", "5k40", "1k")
        self.c("22u 10V", "SS5", fp=BULK)
        for x in (111, 117):
            for y in (10, 15):
                self.c("22u 50V", "IN20", fp=BULK, fixed=(x, y))
        self.c("47n 50V", "IN20")
        for x, y in ((116, 28), (116, 34), (127, 37)):
            self.c("330u 10V", "VCC", fp="Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D",
                   fixed=(x, y))
        self.c("47n", "VCC")

        self.group("AUX   /   early clock rail", 96, 36)
        self.add("U", "TPS7A2033PDBVR", SOT+"SOT-23-5",
                 "IN GND EN NC OUT", "VCC GND VCC NC AUX", fixed=(96, 36))
        self.c("1u", "VCC")
        self.c("1u", "AUX")
        self.add("U", "SN74LVC1G123DCUR", SO+"VSSOP-8_2.3x2mm_P0.5mm",
                 "A B CLR GND Q C RC VCC", "GND CLK_TAP AUX GND CLOCK_OK CK_C CK_RC AUX",
                 fixed=(105, 38))
        self.c("100n", "AUX")
        self.r("220", "CLK.0", "CLK_TAP")
        self.r("10k", "AUX", "CK_RC")
        self.c("470p", "CK_C", "CK_RC")
        self.r("47k", "CLOCK_OK")

        self.group("Clock veto and I/O enable", 95, 25)
        self.add("U", "TPS3700DDCR", SOT+"SOT-23-6", "OA GND INA INB VDD OB",
                 "IO_EN GND SENSE5 GUARD VCC V_EN", fixed=(95, 25))
        self.c("100n", "VCC")
        self.divider("VCC", "SENSE5", "113k")
        self.r("10k", "VCC", "IO_EN")
        # Inhibit the main converter above 4.4 V until CLK.0 retriggers U304.
        self.divider("VCC", "GUARD", "100k")
        self.r("49k9", "GUARD", "GUARD_LOW")
        self.add("Q", "2N7002", FET, "G S D", "CLOCK_OK GND GUARD_LOW")

        self.group("3V3   /   I/O 3 A", 174, 22)
        self.add("U", "TPS62130ARGTR", "Package_DFN_QFN:VQFN-16-1EP_3x3mm_P0.5mm_EP1.68x1.68mm",
                 "SW SW SW PG FB AGND FSW DEF SS AVIN PVIN PVIN EN VOS PGND PGND EP",
                 "BUCK_SW BUCK_SW BUCK_SW MR# FB3 GND GND GND SS3 VCC VCC VCC IO_EN "
                 "3V3 GND GND GND", fixed=(174, 22))
        self.add("L", "1uH", "Inductor_SMD:L_Vishay_IHLP-1212",
                 "1 2", "BUCK_SW 3V3", fixed=(168, 22))
        self.divider("3V3", "FB3", "31k7")
        self.c("22n", "SS3")
        self.c("22u 10V", "VCC", fp=BULK)
        self.c("100n", "VCC")
        self.c("22u 10V", "3V3", fp=BULK)

        self.group("Reset   /   wire OR with PG", 156, 23)
        self.add("U", "TPS3700DDCR", SOT+"SOT-23-6", "OA GND INA INB VDD OB",
                 "MR# GND IO_UV IO_OV VCC MR#", fixed=(156, 23))
        self.c("100n", "VCC")
        self.divider("3V3", "IO_UV", "71k5")
        # Loss of PG or clock opens the bottom leg. OUTB then sinks MR#
        # while 3V3 is still high, and OUTA takes over as it falls.
        self.r("75k6", "3V3", "IO_OV")
        self.r("10k", "IO_OV", "OV_LOW")
        self.divider("V_EN", "RUN_GATE", "47k", "300k")
        self.add("Q", "2N7002", FET, "G S D", "RUN_GATE GND OV_LOW")


def schematic():
    board = Board()
    for draw in (board.power, board.cpu, board.dram, board.control, board.io):
        draw()
    items = board.items["Power"]
    board.parts["RAIL TEST"] = board.parts.pop("PD LOOM").replace("PD LOOM", "RAIL TEST")
    items[:] = [i for i in items if not (isinstance(i, str) and "(at 381 " in i)]
    # Retain J1's rail flag assignments at the distribution boundary.
    for index, item in enumerate(items):
        if isinstance(item, str):
            items[index] = (item.replace("USB-C supply loom", "Internal rail test pads")
                            .replace("Bring VCC above the AUX output swing before enabling AUX.",
                                     "AUX follows the VCC ramp through U303."))
        elif item[0] == "J1":
            items[index] = ("J1", "RAIL TEST", *item[2:4], "RAIL TEST", item[5], "PD:Rail_Test_2x05", False)
    start = kicad.ROOT.index("  (sheet\n")
    sheet = kicad.ROOT[start:kicad.ROOT.index("  (sheet\n", start+1)]
    sheet = (sheet.replace(kicad.uid("Power"), kicad.uid("Supply"))
             .replace('(uuid "95641df3-ce17-4c2d-bfcc-89e0378936ac")', kicad.uid("supply-root"))
             .replace("Power", "Supply").replace('page "2"', 'page "7"')
             .replace("35 45", "205 155").replace("35 44", "205 154").replace("35 76", "205 186"))
    if '"Sheetname" "Supply"' not in kicad.ROOT:
        kicad.ROOT = kicad.ROOT[:start] + sheet + kicad.ROOT[start:]
    board.page("Supply", "A2", "06   /   Revision D   /   Integrated supply   /   ENGINEERING HOLD")
    supply = Supply(board)
    supply.input()
    supply.rails()
    board.note(17, 275, "J9 only   /   Program U300 via J10 with J9 at 5 V. Use 3V3 I2C. PDO2 = 20 V 3 A. See integrated-power.md.")
    board.note(17, 283, "JP2 independent boot   /   U304 watches CLK.0. U305 inhibits VCC above 4.4 V without clock.")
    board.note(17, 291, "U306 PG and U307 clamp MR#   /   No shutdown hold-up. Check rail decay before release.")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/"leo68k.kicad_sch").write_text(kicad.ROOT.replace("No USB or RP", "No J4 or RP").replace("J1    External supply", "J1    Rail test pads")
                                       .replace('(rev "09")', '(rev "D")'))
    for path, data in board.files():
        (OUT/path.name).write_text(data.replace('(rev "09")', '(rev "D")'))
    for name in ("leo68k.kicad_pro", "leo68k.kicad_dru", "sym-lib-table"):
        if (kicad.HW/name).exists():
            shutil.copyfile(kicad.HW/name, OUT/name)
    for folder in (kicad.HW/"Leo.pretty", SOURCE/"PD.pretty"):
        if not (OUT/folder.name).exists():
            (OUT/folder.name).symlink_to(folder.resolve(), target_is_directory=True)
    table = (kicad.HW/"fp-lib-table").read_text().rstrip()[:-1]
    (OUT/"fp-lib-table").write_text(table+'\n (lib (name "PD")(type "KiCad")(uri "${KIPRJMOD}/PD.pretty")(options "")(descr "Rev D")))\n')
    with (OUT/"supply.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow("ref value footprint group target_x target_y fixed".split())
        writer.writerows(supply.rows)
    print(len(supply.rows), "supply parts")
    for args in (["netlist", "--format", "kicadxml", "-o", "net.xml"], ["pdf", "-o", "schematic.pdf"]):
        subprocess.run(["kicad-cli", "sch", "export", *args, "leo68k.kicad_sch"], cwd=OUT, check=True)


if __name__ == "__main__":
    schematic()
