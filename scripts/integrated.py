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
FUSE = "Fuse:Fuse_1206_3216Metric"
FET = SOT + "SOT-23"
TSSOP = SO + "TSSOP-14_4.4x5mm_P0.65mm"
CTRL = "BIAS"
G = "GND"


class Supply:
    """The centre of each group is a placement preference, in board mm."""

    def __init__(self, board):
        self.board = board
        self.count = Counter()
        self.rows = []
        self.y = 700
        self.x = -28

    def group(self, title, x, y):
        self.title = title
        self.location = (x, y)
        self.y += 6
        self.heading = True

    def add(self, prefix, value, fp, names, nets, *, numbers=None, fixed=None, kinds=None):
        self.count[prefix] += 1
        ref = prefix + str(self.count[prefix] + (8 if prefix == "J" else 299))
        signals = nets.split() if isinstance(nets, str) else nets
        # Prevent local labels on other sheets from becoming global by accident.
        shared = {"GND", "VCC", "AUX", "3V3", "MR#", "CLK.0", "CPU_RESET#",
                  "READ_OE#", "BUS_OE#", "1V1"}
        for net in signals:
            if self.board.nets.get(net, set()) - {"Supply"} and net not in shared:
                raise ValueError(f"{ref} would join {net} to the logic board")
        height = 11 + 2 * ((len(signals) - 1) // 2)
        if self.y + height + 12 > 430:
            self.x += 64
            self.y = 32
            self.heading = True
        if self.heading:
            self.board.note(self.x - 23, self.y, self.title, 1.65)
            self.heading = False
            self.y += 10
        assert self.x < 630
        self.board.part(ref, value, self.x, self.y, names, kinds or "p"*len(signals),
                        signals, numbers=numbers, footprint=fp,
                        symbol=prefix if prefix in ("C", "R") else "PD_"+value)
        self.rows.append((ref, value, fp, self.title, *(fixed or self.location), int(bool(fixed))))
        self.y += height

    def r(self, value, a, b=G, fp=R):
        self.add("R", value, fp, "1 2", [a, b])

    def c(self, value, a, b=G, fp=C, fixed=None):
        self.add("C", value, fp, "1 2", [a, b], fixed=fixed)

    def ic(self, value, fp, names, nets, **kw):
        self.add("U", value, fp, names, nets, **kw)
        self.c("100n", CTRL)

    def divider(self, rail, tap, top, bottom="10k"):
        self.r(top, rail, tap)
        self.r(bottom, tap)

    def window(self, rail, low, high, under, over):
        supply = "WAKE" if rail == "FUSED" else CTRL
        a, b = rail + "_UV", rail + "_OV"
        self.add("U", "TPS3700DDCR", SOT+"SOT-23-6", "OA GND INA INB VDD OB",
                 [under, G, a, b, supply, over])
        self.c("100n", supply)
        self.divider(rail, a, low)
        self.divider(rail, b, high)
        self.r("10k", supply, under)

    def current(self, source, load, shunt, limit, gain="1"):
        tap = load + "_LIM"
        self.r(shunt, source, load, POWER)
        self.ic("INA301A"+gain+"IDGKR", SO+"VSSOP-8_3x3mm_P0.65mm",
                "VS OUT LIM GND RESET ALERT IN- IN+",
                [CTRL, "NC", tap, G, CTRL, "TRIP#", load, source])
        self.r(limit, tap)

    def switch(self, drive, source, load):
        gate, sink = drive + "_G", drive + "_D"
        self.add("Q", "IRF4905", "Package_TO_SOT_THT:TO-220-3_Vertical",
                 "G D S", [gate, load, source])
        self.add("Q", "2N7002", FET, "G S D", [drive, G, sink])
        self.r("470k" if drive == "VALID" else "47k", drive)
        self.r("4k7", sink, gate)
        self.r("10k", gate, source)
        self.add("D", "BZT52C12", "Diode_SMD:D_SOD-123", "K A", [source, gate])

    def input(self):
        self.group("USB-C   /   fixed 20 V 4 A", 161, 14)
        ids = "A1 A4 A5 A6 A7 A8 A9 A12 B1 B4 B5 B6 B7 B8 B9 B12 S1".split()
        self.add("J", "USB4105-GF-A", "PD:USB4105",
                 ids, "GND PD20 CC1 NC NC NC PD20 GND GND PD20 CC2 NC NC NC PD20 GND GND",
                 numbers=ids, fixed=(161, 3.675))
        self.add("U", "TPS25730DREFR", "PD:REF0038A",
                 "LDO3 ADC1 ADC2 LDO1 ADC3 MIS ADC4 SDA SCL DBG GND GND FLIP GND DRAIN "
                 "GND GND FAULT SINK PP PP PP IN IN IN RSV RSV CC1 CC2 DRAIN GND "
                 "VBUS VBUS GND GND RSV PLUG VIN3 EP DRAIN",
                 "LDO3 AD1 LDO3 LDO1 AD3 NC AD4 PSDA PSCL NC GND GND NC GND DRAIN "
                 "GND GND PD_OK NC PPHV PPHV PPHV PD20 PD20 PD20 GND GND CC1 CC2 DRAIN "
                 "GND PD20 PD20 GND GND GND NC VIN3 GND DRAIN", fixed=(161, 14))
        for net in ("CC1", "CC2"):
            self.c("330p", net)
        for net in ("VIN3", "LDO3", "LDO1"):
            self.c("10u", net, fp=BULK)
        self.c("4u7 50V", "PD20", fp=BULK)
        self.c("47u 35V", "PPHV", fp="Capacitor_SMD:CP_Elec_8x10")
        for tap in ("AD1", "AD3", "AD4"):
            self.divider("LDO3", tap, "83k" if tap == "AD4" else "23k2")
        for net in ("PSDA", "PSCL", "PD_OK"):
            self.r("4k7", "LDO3", net)
        self.group("Input disconnect and control bias", 181, 14)
        self.add("F", "5A DC", FUSE, "1 2", "PPHV FUSED")
        self.add("D", "STPS5L60S", "Diode_SMD:D_SMC", "K A", "BLOCK FUSED")
        self.switch("VALID", "FUSED", "WAKE_IN")
        for net in ("WAKE_IN", "STORE"):
            self.add("D", "SS16", "Diode_SMD:D_SMA", "K A", ["BIAS_IN", net])
        for supply, rail in (("FUSED", "WAKE"), ("BIAS_IN", CTRL)):
            self.add("U", "TLV70433DBVR", SOT+"SOT-23-5", "GND IN OUT NC NC",
                     [G, supply, rail, "NC", "NC"])
            self.c("1u 50V", supply, fp=BULK)
            self.c("2u2", rail)
        self.window("FUSED", "435k", "515k", "VALID", "VALID")
        self.group("Charge paths   /   surge rated", 172, 43)
        self.current("BLOCK", "SW_IN", "10m", "9k50")
        for cmd, resistance, count in (("PRE", "160", 16), ("BYP", "720m", 4)):
            self.switch(cmd, "SW_IN", cmd+"_OUT")
            for _ in range(count):
                self.r(resistance, cmd+"_OUT", "STORE", POWER)
        self.group("Hold-up   /   100 mF nominal", 75, 58)
        for y in (16, 44):
            for x in (20, 48, 76, 104, 132):
                self.c("10000u 35V", "STORE",
                       fp="Capacitor_THT:CP_Radial_D25.0mm_P10.00mm_SnapIn", fixed=(x, y))
        self.r("1k", "STORE", G, POWER)

    def rails(self):
        for tag, rail, x, amps, hi, lo, uv, ov, shunt, lim in (
            ("V", "VCC", 151, 4, "4k10", "806", "115k", "121k", "5m", "6k56"),
            ("A", "AUX", 110, 1, "3k214", "1k", "68k75", "76k25", "10m", "2k125"),
            ("I", "3V3", 195, 2, "3k214", "1k", "71k75", "76k25", "10m", "5k25"),
        ):
            self.group(rail + "   /   conversion and limits", x-8, 84)
            vin, en, fb, ss, out = [tag+t for t in ("_IN", "_EN", "_FB", "_SS", "_OUT")]
            self.add("F", f"{amps}A DC", FUSE, "1 2", ["STORE", vin])
            self.add("U", "LMZ23610TZ", SOT+"Texas_NDY0011A",
                     "VIN VIN SYNC EN AGND AGND FB SS SH OUT OUT EP",
                     [vin, vin, G, en, G, G, fb, ss, "NC", out, out, G], fixed=(x, 84))
            self.r("10k", en)
            self.r(hi, out, fb)
            self.r(lo, fb)
            self.c("6u8" if tag == "V" else "680n", ss, fp=BULK)
            for _ in range(4):
                self.c("22u 50V", vin, fp=BULK)
            for _ in range(2):
                self.c("330u 10V", out, fp="Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D")
            self.c("47u 10V", out, fp=BULK)
            self.current(out, rail, shunt, lim, "3" if tag == "A" else "1")
            self.window(rail, uv, ov, tag+"_GOOD", "TRIP#")
            if tag == "V":
                for _ in range(2):
                    self.r("44", out, G, POWER)
            else:
                for _ in range(4):
                    self.r("18R8", out, tag+"_BLEED", POWER)
                self.add("Q", "AO3400A", FET, "G S D", [tag+"_OFF", G, tag+"_BLEED"])
        self.group("VCC   /   clock plateau", 128, 69)
        self.r("12k", "V_FB", "FOLLOW")
        self.ic("TLV9061DBVR", SOT+"SOT-23-5", "OUT V- IN+ IN- V+",
                "FOLLOW GND RAMP FOLLOW BIAS")
        self.c("1u", "RAMP")
        self.add("Q", "BSS84", FET, "G S D", "HIGH BIAS R_UP")
        self.add("Q", "2N7002", FET, "G S D", "HIGH GND R_DOWN")
        self.r("1k", "R_UP", "RAMP")
        self.r("27k", "R_DOWN", "RAMP")
        self.r("47k", "HIGH")

    def controller(self):
        self.group("Power controller   /   HSI", 22, 79)
        pins = ("VBAT PC13 PC14 PC15 PH0 PH1 NRST PC0 PC1 PC2 PC3 VSSA VDDA PA0 PA1 PA2 "
                "PA3 VSS VDD PA4 PA5 PA6 PA7 PC4 PC5 PB0 PB1 PB2 PB10 VCAP VSS VDD "
                "PB12 PB13 PB14 PB15 PC6 PC7 PC8 PC9 PA8 PA9 PA10 PA11 PA12 PA13 VSS VDD "
                "PA14 PA15 PC10 PC11 PC12 PD2 PB3 PB4 PB5 PB6 PB7 BOOT0 PB8 PB9 VSS VDD").split()
        signals = dict(VBAT=CTRL, VDD=CTRL, VDDA=CTRL, VSSA=G, VSS=G, NRST="P_NRST",
                       PB2=G, BOOT0=G, VCAP="VCAP", PA13="P_SWDIO", PA14="P_SWCLK",
                       PB8="PSCL", PB9="PSDA", PB12="SAFE", PB13="TICKING",
                       PB14="ISOLATED", PB15="GRANTED")
        commands = "REQ_PRE REQ_BYP REQ_V REQ_A REQ_HI REQ_I RELEASE HEART".split()
        for i, net in enumerate(commands):
            signals[f"PA{i}"] = net
            self.r("47k", net)
        for i, rail in enumerate(("PPHV", "STORE", "VCC", "AUX", "3V3", "CORE_BUF")):
            tap = signals[f"PC{i}"] = f"SENSE{i}"
            self.divider(rail, tap, "70k" if i < 2 else "10k")
            self.c("1n", tap)
        self.ic("STM32F401RET6", "Package_QFP:LQFP-64_10x10mm_P0.5mm", pins,
                [signals.get(pin, "NC") for pin in pins], fixed=(22, 79))
        for value in ("100n", "100n", "100n", "100n", "1u", "4u7"):
            self.c(value, CTRL)
        self.c("2u2", "VCAP")
        self.c("100n", "P_NRST")
        self.add("J", "POWER SWD", "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical",
                 "REF IO CLK GND RST", "BIAS P_SWDIO P_SWCLK GND P_NRST", fixed=(5, 76))
        self.ic("TLV9061DBVR", SOT+"SOT-23-5", "OUT V- IN+ IN- V+",
                "CORE_BUF GND 1V1 CORE_BUF BIAS")
        for net in ("SAFE", "TICKING", "ISOLATED", "GRANTED"):
            self.r("47k", net)

    def logic(self):
        self.group("Interlocks   /   fail closed", 57, 78)
        for tap, net in (("CLK.0", "P_CLK"), ("CPU_RESET#", "P_RST"),
                         ("BUS_OE#", "P_BUS"), ("READ_OE#", "P_READ")):
            self.r("1k", tap, net)
        self.ic("SN74LVC14APWR", TSSOP, "1A 1Y 2A 2Y 3A 3Y GND 4Y 4A 5Y 5A 6Y 6A VCC",
                "P_RST HELD P_CLK CLK_INV A_EN A_OFF GND I_OFF I_EN NC GND NC GND BIAS")
        for name, pulse, alive, r, c in (("WD", "HEART", "WATCH_OK", "100k", "100n"),
                                         ("CK", "CLK_INV", "TICKING", "10k", "470p")):
            self.ic("SN74LVC1G123DCUR", SO+"VSSOP-8_2.3x2mm_P0.5mm",
                    "A B CLR GND Q C RC VCC",
                    [G, pulse, CTRL, G, alive, name+"_C", name+"_RC", CTRL])
            self.r(r, CTRL, name+"_RC")
            self.c(c, name+"_C", name+"_RC")
        self.add("U", "TPS3808G33DBVR", SOT+"SOT-23-6", "RESET GND MR CT SENSE VDD",
                 "POR# GND BIAS NC BIAS BIAS")
        self.c("100n", CTRL)
        self.r("10k", CTRL, "POR#")
        self.r("10k", CTRL, "TRIP#")
        self.r("10k", "POR#", "ARM_RC")
        self.c("100n", "ARM_RC")
        self.ic("SN74LVC1G17DBVR", SOT+"SOT-23-5", "NC A GND Y VCC",
                "NC ARM_RC GND ARM BIAS")
        self.ic("SN74LVC74APWR", TSSOP, "CLR1 D1 CLK1 PRE1 Q1 NQ1 GND NQ2 Q2 PRE2 CLK2 D2 CLR2 VCC",
                "CLEAR# BIAS ARM BIAS SAFE NC GND NC GRANTED BIAS GRANT_CLK BIAS RUN_OK BIAS")
        for nets in (
            "POR# TRIP# CLEAR# SAFE WATCH_OK ALIVE GND CHARGE_OK ALIVE VALID FREE P_BUS P_READ BIAS",
            "CHARGE_OK REQ_PRE PRE CHARGE_OK REQ_BYP BYP GND V_EN ALIVE REQ_V A_EN ALIVE REQ_A BIAS",
            "ALIVE REQ_HI HIGH ALIVE REQ_I I_EN GND ISOLATED FREE HELD VA_OK V_GOOD A_GOOD BIAS",
            "VA_OK I_GOOD RAILS CHARGE_OK TICKING INPUT_OK GND PWR_ALLOW RAILS INPUT_OK PWR_GO GRANTED PWR_ALLOW BIAS",
            "PWR_GO RELEASE UNHOLD PWR_ALLOW RELEASE RUN_OK GND NC GND GND NC GND GND BIAS",
        ):
            self.ic("SN74LVC08APWR", TSSOP, "1A 1B 1Y 2A 2B 2Y GND 3Y 3A 3B 4Y 4A 4B VCC", nets)
        self.r("10k", "RELEASE", "GRANT_RC")
        self.c("1n", "GRANT_RC")
        self.ic("SN74LVC1G17DBVR", SOT+"SOT-23-5", "NC A GND Y VCC",
                "NC GRANT_RC GND GRANT_CLK BIAS")
        self.group("Default reset clamp", 141, 103)
        self.r("47k", "UNHOLD")
        self.add("Q", "2N7002", FET, "G S D", "UNHOLD GND HOLD_GATE")
        self.r("10k", "VCC", "HOLD_GATE")
        self.add("Q", "BSS138", FET, "G S D", "HOLD_GATE GND MR#")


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
            items[index] = item.replace("USB-C supply loom", "Internal rail test pads")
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
    board.page("Supply", "A1", "06   /   Revision D   /   Integrated supply   /   ENGINEERING HOLD")
    supply = Supply(board)
    supply.input()
    supply.rails()
    supply.controller()
    supply.logic()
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
