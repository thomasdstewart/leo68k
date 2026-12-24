# leo68k build plan

Give Codex one numbered prompt at a time. Start each session with this instruction.

> Read [README.md](README.md) and this plan. Do the selected step. Preserve independent 68030 operation. Use standard logic for the northbridge. Record assumptions and cite data sheet pages. Add tests and run them. Report changed files, commands, results and open issues. Separate calculations, simulations and bench results. If a test needs hardware, give the probe points, procedure and pass limits. Leave the test open until measurements exist.

## Northbridge

1. **Fix the design inputs.** Check the RC25, SIMM and flash against their data sheets. Record pinouts, speed limits, loading, supply current and package drawings in `docs/parts.md`. Check the 16 MHz and 25 MHz clocks. Identify parts that still need a sample or a drawing.

2. **Define the bus.** Put the physical map in `spec/map.json`. Define the reset alias, local latch bits, port widths, cache inhibit, interrupt acknowledge and timeout. Generate C and assembly constants. Test both ends of each region, unassigned addresses and reset.

3. **Map the SIMM.** Assign CPU address bits to bank, row and column. Map each data byte to its CAS line. Derive byte enables from A1–A0 and SIZ1–SIZ0. Test all 16 combinations against the [MC68030 bus manual][bus]. Include split and unaligned transfers.

4. **Design the DRAM controller.** Draw read, write, idle and precharge cycles. Derive equations for the multiplexers, RAS, CAS, WE and DSACK. Assign each equation to a gate and pin. Start with the README timing. Check data setup before a write and bus release after a read.

5. **Add refresh.** Design power-up, CAS-before-RAS refresh and arbitration for both clocks. Include divider tolerance, synchronisation and maximum wait. Test each bank during continuous transfers, CPU halt and a stalled I/O cycle. Prove the refresh deadline. Reject any design that can lose a request.

6. **Complete the local bus.** Design power-on RESET and HALT, flash selection, the overlay latch, LED and bus timeout. Trace both vector reads and the first high ROM fetch. Show that reset restores the alias. Check that DSACK and BERR cannot assert together.

7. **Verify the logic.** Build a timed model in `sim/` from the gate list. Include minimum and maximum delays, fan-out and clock skew. Test reads, writes, refresh collisions, reset and bus faults. Save waveforms and a timing margin table for each clock. Revise any failing path before layout.

## Board and firmware

8. **Specify the southbridge.** Define byte registers, reset values, PIO handshake, interrupt levels and acknowledge rules in `spec/`. Allocate RP2354B pins and PIO resources. Check voltage limits, buffer direction and output enables. Test reset during a transfer. The CPU must recover when the RP2354B is absent.

9. **Draw the schematic.** Create a KiCad project in `hardware/`. Split power, CPU, DRAM, control and I/O into sheets. Add decoupling, flash programming access, SWD, reset jumpers and test points. Compare the netlist with the gate list and pin tables. Run ERC and document exceptions.

10. **Build the test ROM.** Add a cross-build in `rom/`. Emit a 512 KiB image with big-endian vectors. Start without stack access. Clear the overlay, test every RAM bank and byte lane with caches off, then copy and run a test from DRAM. Give each failure a distinct LED code. Verify the image and disassembly.

11. **Lay out the board.** Check the CPU socket, SIMM clearance, connector access and antenna keep-out on a 160 × 100 mm outline. Route four layers with continuous return paths. Recheck timing and run DRC. Export fabrication files, BOM, placement data and an assembly drawing. List unresolved checks before fabrication.

12. **Test the core on the bench.** Write the bring-up sheet in `docs/bringup.md`. Hold the RP2354B in reset. Check power, clock, RESET and HALT. Capture flash reads, RAS, CAS, WE and DSACK at 16 MHz. Verify the RAM test and LED. Repeat at 25 MHz only after the timing checks pass.

13. **Implement I/O.** Use the Pico SDK in `firmware/rp2354b/`. Start with ID and scratch registers. Add USB console and management ports, UART queues, interrupts, timer, RTC and SD block reads. Test queue limits, missing media, timeouts and reset. Repeat the independent boot test.

14. **Add the ROM monitor.** Implement `help`, `dump`, `write`, `memtest`, `load` and `go`. Protect the active stack and vectors. Define the SD image, entry registers and MMU state. Validate ELF segments, clear BSS and reject invalid ranges. Boot a test payload. Keep the LED test available without USB.

## NetBSD and networking

15. **Start the port.** Pin a NetBSD source revision. Compare `sys/arch/virt68k` with a physical 68030 port. Reuse shared m68k code. Keep patches and cross-build scripts in `netbsd/`. Build a `LEO68K` kernel. Print a message on the polled console before and after enabling the MMU.

16. **Reach a shell.** Add exception handling, interrupt dispatch, the system clock and console TTY. Enable software FPU emulation. Build a small RAM disk. Check the memory budget against 32 MiB. Boot single-user and test the clock, process creation and floating-point arithmetic.

17. **Boot from SD.** Add block writes and flush support to the RP2354B. Write the NetBSD disk driver. Build a disposable SD image with the kernel and root filesystem. Mount read-only first. Test write, sync, reboot and readback. Check that the monitor remains usable with no card.

18. **Connect the network.** Add the second TTY. Run PPP to a Linux host over USB while the console stays active. Then implement the UART PPP peer and Wi-Fi routing in `firmware/esp32c3/`. Test DNS, packet loss and reconnection. Keep credentials outside the repository.

19. **Verify the build.** Rebuild all images from a clean checkout. Record checksums, board revision, fitted parts and clock. Record the test results in `docs/`. Update the README with measured timings and outstanding faults. Repeat the independent RAM test and the full NetBSD boot.

[bus]: https://www.nxp.com/docs/en/reference-manual/MC68030UM-P1.pdf#page=148
