---
title: Documentation
layout: single
---

# Documentation

The design record for leo68k, grouped by subject.

## Overview and status

Start here for progress, open checks and review results.

- [Design record](design-record.md)
- [Clean build verification](verification.md)

## Architecture and logic

Parts, bus contract, memory and the 74-series northbridge.

- [Core parts and clock limits](parts.md)
- [Physical bus and reset](bus.md)
- [SIMM address and byte mapping](simm.md)
- [DRAM controller](dram.md)
- [DRAM refresh and arbitration](refresh.md)
- [Local bus and boot](local.md)
- [Timed northbridge verification](timing.md)
- [Southbridge interface](southbridge.md)

## Software and firmware

Boot ROM, I/O firmware, management and the NetBSD port.

- [Independent boot ROM](rom.md)
- [ROM monitor and SD boot](monitor.md)
- [RP2354B I/O firmware](firmware.md)
- [USB management and recovery](management.md)
- [NetBSD port](netbsd.md)
- [NetBSD PPP and Wi-Fi gateway](network.md)

## Power

The USB-C supply and its converters, then the rails across the board.

- [USB-C supply and converters](usb-power.md)
- [Board power](power.md)

## Board design

Schematic, routed layout, mechanical limits and indicators.

- [Schematic and service access](schematic.md)
- [Board layout](layout.md)
- [14T electrical review](electrical-review.md)
- [Independent clock outputs](clock-pairs.md)
- [Clock damping and input loading](clock-trial.md)
- [Clock distribution without input sorting](clock-mesh.md)
- [Mechanical interfaces](mechanical.md)
- [Status LEDs and logic count](board-review.md)

## Integration and bring-up

Whole-system simulation before any board exists.

- [Core bring-up](bringup.md)

## Fabrication and sourcing

Supplier qualification, order files and release blockers.

- [Design and build files, including estimated costs](build-files.md)
- [Parts sourcing and PD programming](sourcing.md)
- [Parts qualification](qualification.md)
- [Fabrication review](fabrication.md)
- [JLCPCB order worksheet](../hardware/jlcpcb/README.md)
