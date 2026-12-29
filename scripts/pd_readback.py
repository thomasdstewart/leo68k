"""Compare STUSB4500 binary dumps and check the live sink PDOs. Never writes hardware."""
import argparse
from pathlib import Path


def verify(approved, immediate, cold, registers):
    if len(approved) != 40 or approved == bytes(40) or approved == b"\xff" * 40:
        raise ValueError("Need an independently approved five-sector binary")
    for stage, data in (("immediate", immediate), ("cold", cold)):
        if data != approved:
            raise ValueError(f"{stage} NVM mismatch")
    if len(registers) != 9 or registers[0] & 7 != 2:
        raise ValueError("Expected 0x70 followed by 0x85..0x8c with two active PDOs")
    for start, mv, ma in ((1, 5000, 500), (5, 20000, 3000)):
        word = int.from_bytes(registers[start:start+4], "little")
        if word >> 30 or (word >> 10 & 1023) * 50 != mv or (word & 1023) * 10 != ma:
            raise ValueError(f"Expected fixed {mv} mV {ma} mA")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("approved", "immediate", "cold", "registers"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    verify(*(p.read_bytes() for p in (args.approved, args.immediate, args.cold, args.registers)))
    print("Readbacks and sink PDOs match. Image approval and live negotiation require separate evidence.")
