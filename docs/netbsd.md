# NetBSD port

**Complete in simulation.** The [SHELL kernel](#single-user-shell)
boots via the ROM and SD loader to a single-user NetBSD shell. The separate
[LEO68K diagnostic](#mmu-handoff) recovers from two controlled faults.
[SDROOT](#persistent-sd-root) boots a persistent SD volume. [NETWORK](network.md) adds PPP.
Hardware stays on hold.

## Key findings

- [Two simulated network boots](network.md#simulation-results) exercise
  a Linux peer and the ESP32-C3 gateway. The shell remains usable
  when the uplink drops and NetBSD reconnects without a reboot.
- NetBSD [commit a0acf24867f7](https://github.com/NetBSD/src/commit/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd)
  lists both `virt68k` and `atari` as m68k machines. It has no `leo68k` target.
- The default virt68k text address is `0x2000`. That is inside the
  monitor's reserved low memory. LEO68K starts at 00010000 with
  separate code and data segments. The ROM checks are unchanged.
- Shared m68k startup assumptions needed two adjustments. LWP0 must
  live above the image and the [SRP prototype](#calculations-and-port-assumptions)
  must clear the 68851 SG bit on a 68030.
- The diagnostic prints before and after enabling the MMU, executes
  code through two mappings of one VA and logs both fault recoveries.
  [UVM receives 7,867 pages](#memory-budget) after both monitor
  reservations, the image, bootstrap allocations and message buffer.
- The SHELL build reports 27,804 KiB available at startup with the
  3 MiB RAM disk already included. The guest ran `/bin/check`, waited
  for a child, emulated floating-point arithmetic and restarted the shell.
  On hardware the missing coprocessor must cause BERR# on its own
  CPU-space cycles for software emulation to work.
- SDROOT starts read-only. In simulation a file survived sync, a
  verified USB boot-slot update and a cold boot from the new slot.

## Source and reproducibility

Run from the project root with Git, a POSIX shell and Python 3.
The checkout uses about 4.2 GiB of disk space. Allow a further
2 GiB for the reference tools and kernel. Only the initial fetch needs GitHub access.

```sh
make netbsd-source
make netbsd-check
python3 -m unittest discover -s tests -p test_netbsd.py -v
```

[netbsd/revision](https://github.com/thomasdstewart/leo68k/blob/main/netbsd/revision)
is the full Git commit ID. The fetch checks out only that revision under
`build/netbsd/src`. Both targets check HEAD and the working tree, then
run the upstream `build.sh -m MACHINE -a m68k list-arch` for both ports.
Existing changes, extra files or another revision stop the check without
overwriting work. For a pin update, preserve the old checkout elsewhere
and rerun the fetch. Keep port edits and objects outside the clean checkout. Ordinary project tests use a local Git fixture
and require no NetBSD download.

## Reference build

The unmodified [GENERIC configuration][generic] cross-builds for
`MACHINE=virt68k`, `MACHINE_ARCH=m68k`. It includes 68030 and 68040
support. This establishes that the pinned source and tools can produce
a kernel. **Do not install this kernel on leo68k.**

### Reproduce

On Debian 13 x86-64 use Git, Python 3, a POSIX shell, `build-essential`
and `zlib1g-dev`. For the monitor test also install the project's
[ROM test dependencies](../hardware/README.md#local-checks). Use a path
without spaces. Run as an ordinary user from the repository root.

```sh
make netbsd-source
NETBSD_JOBS=5 make netbsd-reference
```

[The build script][script] verifies the checkout before and after the
build. It runs `sh build.sh -U -m virt68k -a m68k -j 5` first with
`tools` and then with `kernel=GENERIC`. Both stages clean by default.
Object files, tools and the destination tree have separate `-O`, `-T`
and `-D` paths under `build/netbsd/virt68k/`. No patch, target userland
or root privileges are required. The script sets the following options.

| Option | Reason |
| --- | --- |
| `MKREPRO=yes`, `MKREPRO_TIMESTAMP=1798362622` | Use the pinned commit time for the version string. |
| `MAKECONF=/dev/null`, `LC_ALL=C`, `TZ=UTC` | Keep host make settings, locale and local time out of the build. |
| `NOGCCISL=yes`, `MKCROSSGDB=no` | Omit optional loop optimisation support and the cross-debugger. |
| `HOST_CXXFLAGS=-O0` | Reduce host tool build time. The kernel uses GENERIC's `-O2 -fno-reorder-blocks` and `-msoft-float`. |

The target finishes with `make netbsd-audit`. Run that separately to
verify the checksum and repeat the ROM rejection test without rebuilding
NetBSD. The normal project suite uses a small synthetic image at the same
address so CI needs no upstream checkout.

### Build results

The host C and C++ compilers were Debian GCC 14.2.0. The cross tools
were `m68k--netbsdelf-gcc` 14.4.0 (NetBSD nb4 20260926) and GNU
assembler, linker and readelf 2.46.0.20260210 (NetBSD Binutils nb1).
Selected lines from the build logs follow.

```text
NetBSD 11.99.12 (GENERIC) #0: Sun Dec 27 09:10:22 UTC 2026
   text    data     bss     dec     hex filename
3131074  668704  100500 3900278  3b8376 netbsd
```

The final ELF is `build/netbsd/virt68k/obj/sys/arch/virt68k/compile/GENERIC/netbsd`.
The build directory also contains `tools.log`, `kernel.log`, `versions.txt`,
`elf.txt` (readelf -Whl), `SHA256SUMS` and the audit's `console.log`.
These generated files stay local. Two clean builds in different output
directories on this host produced byte-identical kernels (`cmp`).
The 4,423,908-byte ELF has SHA-256
`98fd3a897adbbe28e1a09ff76e340743aad2a97fe7bf46bc2c9a1e796f465c58`.

The [clean build](verification.md) used a different source directory.
GENERIC embeds the absolute configuration path. Its hash differed in
the new clone, with the same size, entry and monitor rejection.

### ELF and handoff review

ELF32, big-endian, ET_EXEC, version 1. Machine **4** is EM_68K,
printed as MC68000 by readelf. The ELF field identifies the family.
The separate Linux bootinfo machine ID for [virt68k is 14][mach].
Entry is `0x00002000`. The 52-byte ELF header and one 32-byte
program header fit the monitor's first ELF sector.

| Type | File offset | Virtual | Physical | File size | Memory size | Flags | Alignment |
| --- | --- | --- | --- | --- | --- | --- | --- |
| LOAD | 001000 | 00002000 | 00002000 | 003A2420 | 003BACD4 | RWE | 1000 |

All table values are hexadecimal. The range ends at 003BCCD4 exclusive.
The 100,532-byte zero-fill tail includes 32 bytes of alignment before
100,500 bytes of BSS. This fits the reference startup's 256 KiB clear
loop. The entry is even, executable and backed by file bytes.

**One loader rule fails.** The first 57,344 bytes of the segment
overlap reserved RAM at 00002000–0000FFFF. The linker also warns about
a writable executable segment. The ROM permits these flags. LEO68K separates
read-only code from writable data and starts at 00010000.
Use `python3 -m netbsd.elf path/to/kernel` to check the
[monitor rules](monitor.md#card-layout-and-loader) before packaging.
It exits nonzero for GENERIC.

Changing the link address alone leaves three startup problems.

- [virt68k startup][virt] overwrites D0 when clearing CACR and reuses A1.
  It derives LWP0's 8 KiB area immediately below kernel text. At the
  reference address that consumes the vector page. Even at 00010000 it
  would still occupy reserved RAM. Save the monitor registers first and
  allocate the area explicitly.
- The [bootinfo parser][bootinfo] expects machine, CPU, MMU and memory
  records after the image. The monitor supplies registers and no records.
  Initialise the 68030 and RAM description from the board contract.
- Goldfish console, clock, interrupt controller and virtio devices are
  absent. Use the RP2354B byte interface, level 2 autovector and the
  cache-inhibited mapping in the [startup review](#startup-review).

### Monitor simulation

The linked [monitor](monitor.md) ran with the real GENERIC ELF packed by
`rom/mkimage.py` and SD sectors supplied by the test fixture.

```text
leo68k
> load
invalid image
> go
load first
```

Only LBAs 0 and 1 were requested. The low 64 KiB compared byte-for-byte
equal before and after `load`. The kernel never executed. A valid test
payload still loads and runs. The next CPU test is the [PMMU probe](#emulator-probe).

## Startup review

Paths in this comparison refer to the pinned tree under `sys/arch/`.

| Topic | Reference implementation | leo68k decision |
| --- | --- | --- |
| Loader | [virt68k startup][virt] reads Linux boot records after the image. [Atari startup][atari] gets a machine ID and separate RAM sizes in registers and copies the kernel toward address zero. | Save the [monitor registers](monitor.md#entry-contract) before using D0 or A1 as scratch. Use D0 as the contiguous DRAM size. No boot records follow the ELF. Preserve low RAM while the monitor owns its vectors. |
| Link and stack | [Makefile.virt68k][link] sets TEXTADDR to 2000. Startup computes relocation in A5, switches stacks and clears BSS with a bounded DBRA loop. | Link virtual and physical addresses equal. Test BSS larger than 256 KiB. The monitor already zeroes segment tails. Switch to a kernel stack and install vectors before enabling interrupts. |
| CPU and memory | [Atari][init] loads the 68030 supervisor root and TC. Its [page size][atparam] is 8 KiB. [virt68k][param] uses 4 KiB pages and reserves at least 16 MiB of kernel malloc **virtual space** for its device mix. | Select M68030 only. Begin with 4 KiB pages, no physical FPU and soft-float kernel code. Review the virtual arena separately from physical memory. The SHELL build enables software FPU emulation. |
| MMU transition | [Shared pmap][pmap] builds tables in two phases. [mmu_enable.s][enable] loads SRP, TT registers, TC and cache control. [virt68k I/O][vio] uses transparent translation at FF000000. | Reuse the two phases with zero relocation. Start with TT disabled. Use `PMBM_F_CI` and a kernel VA allocated by pmap for the bridge. Switch the console pointer at the transition. A fixed VA needs preallocated page tables. |
| Faults and devices | [buserr_2030.s][fault] examines the format, status and fault address. [virt68k][devices] attaches Goldfish and virtio devices. | Reuse the m68k fault path. Model both format A and B, including the status word at offset 0xA. Use the [southbridge registers](southbridge.md#register-contract) and local level 2 autovector. |

## Calculations and assumptions

- With 4 KiB pages, 32 MiB gives 8,192 pages. The low and high 64 KiB
  reservations occupy 16 pages each. That leaves **8,160 pages** for
  loading, from 00010000 up to but excluding 01FF0000. Kernel image,
  bootstrap tables, stack and allocator needs must fit. The build checks
  the ELF against [all loader rules](monitor.md#card-layout-and-loader).
- The [shared two-level layout][layout] uses 10 root bits, 10 leaf
  bits and 12 offset bits. With the [TC fields][fields], supervisor
  root enabled and translation off give `0x02c0aa00`. Setting bit 31
  gives `0x82c0aa00`. The original probe uses the disabled value.
  The kernel loads the enabled value at the [MMU handoff](#mmu-handoff).
- One page covers physical E0000000–E0000FFF. Hardware accepts only
  supervisor data bytes at offsets 00–BF. Preserve faults on all other
  offsets and avoid wider or speculative accesses. Keep devices
  cache-inhibited even with CIIN# wired. See the [bus references](bus.md#references)
  and Motorola [MC68030 User's Manual, pp. 8-8 and 8-28][exceptions]
  for bus faults and the saved status word.

## Supervisor emulation

**Complete in simulation for the tested supervisor operations.** The
[CPU adapter][backend] runs integer instructions in Unicorn's M68030
core. Its [paged MMU][walker] translates fetches and data accesses into
the same physical RAM. A first store requires a write permission check,
even if the guest previously read the page. A flush drops both address
translation cache (ATC) entries and the corresponding host mappings.
The [linked program][supervisor] creates its own tables, sets VBR,
handles vector 2, repairs descriptors, flushes and returns with `RTE`.
The host loads the segments directly and checks the result. For the ROM boot path see
[board and peripherals](#board-and-peripherals).

### Emulator probe

Use the [ROM test toolchain](../hardware/README.md#local-checks).
No NetBSD source download is needed for these checks.

```sh
/usr/bin/python3 -m netbsd.probe
make mmu-test
cat build/review/mmu/trace.txt
```

The original supervisor `MOVE.L` control and `PMOVE` TC round trip
pass with the adapter. To reproduce the original failure separately,
`/usr/bin/python3 -m netbsd.probe --native` exits nonzero on Unicorn
2.1.0 at PC 00010000 with `UC_ERR_EXCEPTION` on the first `PMOVE`.
The short probe keeps translation disabled. The linked test enables it.

`make check` builds the same `supervisor.elf` and runs the ten
[MMU tests][mmutests]. The review artifact includes the disassembly,
ELF and trace with its checksum and both stack frames. Debian binutils
2.44 and the [reference build's](#reference-build) toolchain produced identical flat images
with `objcopy -O binary`. SHA-256 of those bytes was
`11132688144ec514f59466bdb23a4ecb0623f2d8cadf3b27996e57fa0e493e70`.

### Calculations and port assumptions

Use supervisor program FC 6 and data FC 5. The 10/10/12 split above
gives 1,024 four-byte descriptors per table. SRP is
`80000002 00013000`, with a lower limit of zero and short descriptors.
For logical 00803034 use root index 2 at 00013008, leaf index 3
at 0001500C, then add offset 034. Only the leaf page base changes.
See Motorola [MC68030UM §9][mmu], pp. 9-15–19 for ATC behaviour,
9-21–26 and 9-41–44 for descriptors and history bits, 9-52–56 for SRP
and TC, and 9-59–64 for PTEST status and flushing.

**SRP prototype corrected in the port.** In the pinned GENERIC ELF,
`protorp` at 00303B64 starts with 80000202. NetBSD's [shared
definition][layout] includes the 68851 globally shared bit (bit 9).
The 68030 lacks that feature and specifies zero for these unused bits
(§9, pp. 9-51 and 9-53). The new port clears it in the generated constants. The adapter rejects the reserved bit. No physical response
to setting it has been measured.

### Simulation results

With TC 82C0AA00 the guest called logical 00806000 twice. Physical
00024000 returned 42. After remapping and flushing, 00025000 returned 43.
The data alias returned 12345678 after its descriptor changed and
87654321 after `PFLUSHA`. With all 32 MiB present, disabling translation
instead fetched the deliberately illegal instruction at physical
00806000 and stopped the first call.
The bridge and external bus timing play no role in this RAM-only test.

Both data faults dispatched through VBR 00012000 plus offset 8.
Values in the following table are hexadecimal except frame sizes.

| Cause | Format and size | Stacked SR / PC | Format word / SSW | Fault address | PTEST status | Result after RTE |
| --- | --- | --- | --- | --- | --- | --- |
| Missing leaf during load | B, 92 bytes | 2711 / 00010134 | B008 / 0145 | 00804004 | 0402 | Retried load returned ABCDEF01 |
| Protected store at instruction boundary | A, 32 bytes | 2718 / 00010150 | A008 / 0105 | 00805008 | 0802 | Buffered 89ABCDEF reached 00023008 |

The load resumes at its original PC. The store resumes at the next PC.
The handler clears D0, so the retry has to use the stacked output
buffer. The protected page stayed unchanged until repair. Each handler
ran once and SP returned to 00019000. Omitting either handler's flush
caused repeated faults without stack growth. Malformed frames and
unsupported control instructions stopped execution.

For the saved status, DF, read/write and function code bits, see
[MC68030UM §8][exceptions], pp. 8-8 and 8-28–31. Table 8-6 on p. 8-34
defines both frame sizes and offsets. The special status word is at
SP+0A, the data address at SP+10 and the output buffer at SP+18.

### Model limits

- This supervisor profile supports the selected two-level layout,
  disabled transparent translation, `PFLUSHA`, register transfers and
  PTEST levels 0 and 7. ATC capacity is 22 entries. Replacement uses
  host refill order with recency updates on modeled accesses. It does
  not reproduce the processor's internal history bits or cache timing.
- Fault restart covers aligned, single-transfer byte, word and
  longword MOVE between Dn and (An) or absolute long addresses with
  DF set. The model chooses the in-progress read
  and boundary write cases explicitly. Opaque pipeline words are zero.
  It cannot predict which frame real silicon will select for a store.
  Unsupported cycles, layouts and restart forms stop the run.
- The [MMU handoff](#mmu-handoff) extends the supervisor operations. User
  translation and general trap handling use the [shell model](#single-user-shell).

## Board and peripherals

**Complete in functional simulation.** The [board adapter][board] runs
the original ROM images on the [supervisor CPU model](#supervisor-emulation). The local gate model supplies
the eight reset-vector bytes and four prefetch bytes. The CPU starts
with SP 02000000 and PC F0000008. With JP2 fitted there is no RP
instance. With JP2 open, the [host fixture][fixture] runs the same C
register handlers and device workers as the [RP firmware](firmware.md).
The [register contract](southbridge.md#register-contract) supplies the
register offsets, block size and interrupt level.

Run `make board-test` from the repository root with the
[ROM toolchain](../hardware/README.md#local-checks). The nine
[board tests][boardtests] also run under `make check`. The review
artifact contains the following files under `build/review/board/`.

| File | Evidence |
| --- | --- |
| `diagnostic.txt`, `offline.txt` | JP2 boot traces, ROM hashes and the offline fault frame |
| `console.log`, `console.txt` | Monitor console bytes, ROM and card hashes, SPI sector order and final CPU state |
| `board.elf`, `board.lst`, `sd.img` | Second SD payload, its disassembly and boot image for the interrupt and fault tests |
| `devices.log`, `devices.txt` | Second handoff, hashes, local IACK and exception frames |

### Calculations and assumptions

- The ROM writes CACR 00000808. Bits 11 and 3 clear the data and
  instruction caches and read back as zero. Both enables remain clear.
  See [MC68030UM §6][cache], pp. 6-21–23.
- The [bus timeout](bus.md#interrupts-and-faults) is 64 clocks from
  acceptance, or 4 µs at 16 MHz and 2.56 µs at 25 MHz. These are
  decision times. Actual pin delays and sampling remain open.
- Level 2 uses FC 7 at FFFFFFF5. Autovector 24 + 2 gives offset
  26 × 4 = 0068 hex. VBR 00012000 therefore selects 00012068.
  See [MC68030UM §7][buscycles], pp. 7-69–74 and
  [§8][exceptions], pp. 8-19–20, 8-25 and 8-28–34 for masking,
  interrupt entry and data fault frames.

### Simulation results

1. **Independent boot.** The ROM removed the low alias with latch
   01, wrote and verified two complementary address patterns across
   32 MiB and executed the copied RAM test. Latch 03 lit STATUS
   before any RP access. A separate alias read showed the new DRAM
   value even after a write of 00. With JP2 fitted the diagnostic
   stayed in RAM. The monitor took vector 2 once at the ID read
   E0000000 after 64 clocks (format B, SSW 0155). It reached the
   offline loop with STATUS lit.
2. **SD boot.** The SPI fixture served the monitor's test image to the C
   card reader. CMD17 read sectors 0, 1, 1, 2, 3. The payload checked
   its entry registers, initialized data and zeroed BSS. A separate
   run with corrupt CRC returned `SD error` and refused `go`.
   The successful transcript was

   ```text
   leo68k
   > load
   entry 00010000
   > go
   payload OK
   ```

3. **Translated I/O.** The [second payload][boardguest] installed its
   own tables and mapped virtual 00081000 to physical E0000000 with
   cache inhibit. It echoed a network byte, observed and cleared an
   empty FIFO diagnostic, checked the scratch bytes and fetched
   1709164800 UTC seconds from a simulated RTC set to 2024-02-29.
   The panel output mask retained 03. Eight active-low samples
   produced input and change bits 01.
4. **Timer and interrupt.** The eighth 1 ms sample expired the
   one-shot. The CPU held off service at mask 7, then took one local
   autovector at mask 0. The eight-byte frame saved SR 2015, the
   resume PC and offset 0068. The handler observed SR 2215 and
   active bitmap 04 after IACK. Clearing the timer source released
   IRQ. `RTE` restored SR 2015 and SP 00018000.
5. **Bus errors.** A word read at 00081020 faulted at E0000020
   without consuming the next byte. Vector 2 reported the logical
   address and SSW 0165. Reads of the write-only latch, reserved
   offset C0 and the first address above DRAM faulted, as did a ROM
   write with JP4 open. The scratch register accepted service at
   edge 63. In a forced pre-commit timeout at edge 64, the buffered
   byte survived a change to D0 and reached scratch on `RTE`.
   Real late writes can already have committed. Never infer that
   retrying a FIFO write is safe from this test.

### Board model limits

- The ROM's fill and compare loops execute natively in Unicorn with
  interrupts masked and translation off. Only the instruction hook
  is suspended during these loops. PMOVE drops the flat DRAM mapping.
  Normal RAM and ROM use host pages. Device bytes go through the
  decoder per instruction. Multi-access I/O instructions, enabled
  caches, flash service and master-mode interrupts are outside this run.
- Timer and panel samples are injected explicitly. The worker runs
  between bus accesses, exposing BUSY for one access. UART and USB
  end at the FIFOs. The SPI fixture rounds capacity up
  to groups of 1,024 sectors and rejects reads outside the supplied image. The [SD root adapter](#persistent-sd-root) adds writable media.
- Use [core bring-up](bringup.md) for the timed replay and the [firmware](firmware.md)
  for service and cancellation tests. These runs give no physical
  timing, media reliability or USB enumeration results.

## LEO68K kernel

**The kernel reached its first polled message in simulation.** The
unchanged monitor read the NetBSD ELF from the simulated card. The
kernel saved the monitor registers, ran the shared m68k page-table
builder and wrote its release and configuration to the console.
That first build (commit `d5eca61`) waited at `leo_wait` with translation
off. Its layout, hashes and results below are historical. The commands
now build the [MMU handoff](#mmu-handoff) and check both milestones in one boot.

### Build and repeat

Start with the [reference build dependencies](#reproduce). Run the first two
commands once per NetBSD pin or toolchain change. Run the third after
port edits. The fourth repeats the boot with the existing kernel.

```sh
make netbsd-source
NETBSD_JOBS=5 make netbsd-reference
NETBSD_JOBS=5 make netbsd-kernel
make netbsd-boot
```

The [build script][leobuild] uses NetBSD's `nbconfig` and the reference
m68k cross tools. It overrides the make wrapper's machine with
`MACHINE=leo68k`. Each build gets fresh source and object directories.
The private source tree links to the verified pin, adds
[sys/arch/leo68k][leoport] and reuses unchanged virt68k header wrappers.
It removes the automatic `M68K_FPCOPROC` dependency of M68030 in its
own copy of `files.m68k`. The kernel uses `-m68030 -msoft-float`,
including for the common FPU code. The hardware FPU type is
`FPU_NONE`. No Goldfish devices, Linux boot records or virt68k startup
are required. The build checks the upstream checkout again on exit.

Find the following local files under `build/netbsd/leo68k/`.

| Files | Purpose |
| --- | --- |
| `netbsd`, `netbsd.map`, `elf.txt`, `SHA256SUMS` | Unstripped kernel, linker map, ELF inspection and kernel hash |
| `kernel.log`, `versions.txt`, `assym.h`, `opt_m68k_arch.h` | Build output, source pin, tools, assembly constants and CPU options |
| `sd.img`, `console.log`, `boot.txt` | Raw monitor image, captured console bytes, ROM/ELF/card hashes and boot checks |

The build is opt-in. `make check` runs [offline tests][leotests] for the
private source tree, rejection of writable executable segments and a
large-offset load. The last test moves the test payload's data past the old
card limit and checks 262,148 zero-filled bytes, including a deliberate
corruption of the last byte. The ROM clears the segment tail once.
The kernel has no second clear loop with a 16-bit iteration count.

### Layout and calculations

The [linker script][leolink] starts the first file-backed instruction
at 00010000. ELF headers stay outside the loaded ranges. Addresses and
offsets are hexadecimal. Sizes below are decimal bytes.

| Load | File offset | VA = PA | File size | Memory size | Zero fill |
| --- | --- | --- | --- | --- | --- |
| Read and execute | 00002000 | 00010000 | 1,015,380 | 1,015,380 | 0 |
| Read and write | 000FA000 | 00108000 | 68,940 | 101,204 | 32,264 |

The second segment ends at 00120B54 exclusive. Rounding up to 4 KiB
gives 00121000. [Shared pmap][pmap] uses 15 more pages, or 60 KiB.
LWP0 occupies two pages, the supervisor root one, the null table one
and the leaf tables eleven. The next free physical address is
00130000. The monitor reserves 00000000–0000FFFF and
01FF0000–01FFFFFF. The kernel checks the upper bound before pmap
clears its allocations. The 8,192-page physical count sizes the
tables. The [current memory budget](#memory-budget) excludes both reservations from UVM.

The new port's [pmap header][leopmap] overrides the shared SRP
definition for both C and generated assembly constants. The observed
first longword is 80000002. See [MC68030UM §9][mmu], pp. 9-51–56
for the reserved SG bit and supervisor translation control. Both
transparent translation registers start disabled.

### Cold boot results

`python3 -m netbsd.elf build/netbsd/leo68k/netbsd` accepted both
segments. The [boot check][leoboot] verified the image against the
ELF, then let the CPU execute both RAM sweeps and the monitor. The
simulated CSD advertises 3,072 sectors for the 2,627-sector raw image.
The firmware completed 2,121 CMD17 reads through LBA 2,135. The
monitor only needs the headers and loadable bytes. Two clean builds
produced identical boot records and SHA-256 hashes.

| Artifact | SHA-256 |
| --- | --- |
| `netbsd` | `5a636751182ff52cc47ce368e0fce5625538c7f5a92054874b8c87e4f7ec6541` |
| `sd.img` | `034fc93580068695ff8137181e0220d287bf7674434f1c0364bde06132bbebf3` |

```text
leo68k
> load
entry 00010000
> go
NetBSD/leo68k 11.99.12 (LEO68K) 68030 pre-MMU
```

- At entry PC and A0 were 00010000, A1 was E0000000, D0 and SP were
  02000000, SR was 2700 and VBR and TC were zero. Every loaded byte
  matched the ELF and the entire data tail was zero.
- [Startup][leostart] saved D0 and A1 before reuse, switched to
  the temporary stack at 00109000 and called the [board code][leomd].
  It left LWP0 allocation to `pmap_bootstrap1`. Both monitor reservations
  remained byte-for-byte identical from kernel entry to the wait loop.
- The supervisor root at 00123000 describes write-protected text and
  writable data. VA 00529000 points to E0000000 with cache inhibit.
  These are checks of the generated tables in RAM. The kernel still
  polled physical E0000011 and wrote E0000010 using byte transfers.
  It reached PC 00010024 with no exceptions and TC still zero.

### Limits and follow-up

The large-image test suspends the Python instruction hook during
the monitor command loop. Unicorn executes the linked instructions.
Each byte still goes through the bus decoder, firmware and simulated
peripherals. The hook resumes at `launch` before the kernel runs.
Use the regular board tests for missing responders and fault injection.
The simulated card capacity follows the firmware's CSD v2 calculation.
Physical card conformance remains [open](firmware.md#sources-and-open-checks).

## MMU handoff

**Complete in functional simulation.** Reuse the [build commands](#build-and-repeat).
The current kernel continues from `leo_handoff` after the first message.
It stops at `leo_wait` with translation on, interrupts masked and caches
off. The full console, clock and delay hooks still fail explicitly.
The [SHELL configuration](#single-user-shell) supplies those drivers
and continues through the general trap path into user mode.

### Handoff and assumptions

1. [Startup][leostart] uses NetBSD's [MMU enable sequence][enable] on
   the identity-mapped kernel and stack. It loads the generated supervisor
   root, disables transparent translation and writes TC 82C0AA00.
   The port selects dynamic CACR values so clearing the caches during
   the switch and later CRP load leaves them disabled. See
   [MC68030UM §6][cache], pp. 6-21–23 and [§9][mmu], pp. 9-51–56.
2. `vec_init` moves VBR to the kernel table. [pmap_bootstrap2][pmap2]
   loads the null user root, sets SFC and DFC to 1 and returns the
   LWP0 stack pointer below a 76-byte trap frame. [Board code][leomd]
   selects the cache-inhibited bridge VA and gives [machine_init_common][physload]
   one physical segment with an explicit available range. It checks the
   resulting UVM segment through the kernel's physical segment API.
3. A reserved VA maps two private kernel pages in turn. Each holds a
   `MOVEQ` and `RTS` followed by data. The kernel uses `pmap_kenter_pa`,
   `pmap_kremove` and `pmap_update` for each change. The [boot check][leoboot]
   observes both instruction fetches and verifies the mapped physical
   pages, returned values and data words.
4. Vector 2 temporarily points to a diagnostic handler. An aligned long
   read from a missing leaf and a long write to a read-only page each
   cause one fault. The handler checks the PC, format, SSW, address and
   level-7 PTEST result before repairing the mapping. Unexpected faults
   halt the diagnostic. `RTE` uses the original frame. After each return
   the console reports the stacked state and actual result. The kernel
   removes the alias and restores `buserr2030`. See [MC68030UM §8][exceptions],
   pp. 8-28–34 and [§9][mmu], pp. 9-59–64.

### Memory budget

All ranges are physical with an exclusive upper bound. The current RX
load occupies 1,017,356 bytes. RW starts at 00109000 and contains
69,028 file bytes plus 41,072 zero-filled bytes. The image ends at
00123E14. Rounding up to 4 KiB includes both diagnostic pages.

| Use | Range | 4 KiB pages |
| --- | --- | ---: |
| Monitor low RAM and vectors | 00000000–00010000 | 16 |
| Kernel including alignment | 00010000–00124000 | 276 |
| LWP0 | 00124000–00126000 | 2 |
| Supervisor root, null root and 11 leaf tables | 00126000–00133000 | 13 |
| Registered with UVM | 00133000–01FEE000 | 7,867 |
| Kernel message buffer | 01FEE000–01FF0000 | 2 |
| Monitor high RAM and stack | 01FF0000–02000000 | 16 |
| Total | 00000000–02000000 | 8,192 |

UVM receives 32,223,232 bytes (30.73 MiB) before general VM startup.
See the [shell budget](#shell-memory-budget) for the larger image.
Both monitor regions remained byte-for-byte unchanged from entry
through the final loop.

### Simulated SD boot

With the configuration it shares with [SDROOT](#persistent-sd-root) the diagnostic issued 2,125 CMD17 reads
through LBA 2,143. The additional read covers the longer RX segment.
The console results are unchanged. The SSW check now masks internal
restart bits with `0xF1F7`. The two CPU models saved 0145/0105 and
0345/0305 respectively. Both pairs describe the same data cycles
([MC68030UM §8][exceptions], pp. 8-28–31). The handler still checks
format, PC, fault address, transfer attributes and MMUSR.

| Artifact | SHA-256 |
| --- | --- |
| `netbsd` | `1b24b5161dc3cadfbfbc361a0fd79fb2fc0504f974f0b5a2e16d4ccad36609b7` |
| `sd.img` | `3a8889c8ad57050ccdba368fb5fdd2f093137f5720076e1927a036e06c4d3425` |

```text
leo68k
> load
entry 00010000
> go
NetBSD/leo68k 11.99.12 (LEO68K) 68030 pre-MMU
NetBSD/leo68k 68030 post-MMU
VA=0052d000 PA=0011a000 code=42 data=12345678
VA=0052d000 PA=0011b000 code=43 data=87654321
read SR=2711 PC=000100ac FMT=b008 SSW=0145 VA=0052d004 SP=00125ec8 MMUSR=0402 result=abcdef01
write SR=2718 PC=000100c0 FMT=a008 SSW=0105 VA=0052d008 SP=00125f0c MMUSR=0802 result=89abcdef
```

- The temporary SP was 0010A000. With VBR 0010AB54, SRP
  80000002 00126000 and CRP 80000002 00127000, the mapped console
  used VA 0052C000. The supervisor data ATC entry was cache-inhibited.
  All console cycles remained byte transfers at physical E0000010/11.
- The frame SP values above are after stacking. The simulated read used
  format B, the store format A. The checker inspected both frames in
  LWP0 RAM before repair. The protected physical word was zero with
  89ABCDEF in the output buffer. It held 89ABCDEF after restart.
  The final PC was 000100A2 and SP returned to 00125FB4.
- `make board-test` passed the independent JP2 diagnostic without the
  bridge. The monitor's first bridge read with JP2 fitted timed out at
  64 clocks and dispatched once to the offline handler. No kernel or
  working SD path is required for these checks.

The [adapter][backend] now handles the CRP transfer, SFC/DFC and
immediate function-code `PFLUSH`, including a page operand. Unicorn
2.1 returned incorrect data on a read from an execute-only host page.
Code refills now check both supervisor tags and grant read access only
with matching backing. This can change ATC replacement order. Victim
unmapping waits for an instruction boundary outside the victim page
to avoid invalidating live host code during a memory callback.
[Offline tests][mmutests] exercise these paths beyond 22 tags. The
[model limits](#model-limits) still apply. This diagnostic model omits user
execution and cache timing. Physical fault measurements remain open.

## Single-user shell

**Complete in functional simulation.** The ROM boots NetBSD 11.99.12
from the simulated card. After the post-MMU message, the
[SHELL kernel][shellconf] enters `main()` with `RB_SINGLE`, mounts an
embedded FFS root and starts a real NetBSD `/bin/sh` on CDC 0. Only
the boot image comes from SD. The RAM disk is volatile. Keep this
unauthenticated root console on an isolated development system.

### Build and boot

Use the [reference build prerequisites](#reproduce) plus CMake 3.12 or later,
pkg-config and SDL2 development headers (`libsdl2-dev` on Debian).
Use the same checkout path for all stages. Skip the first two commands
if the pinned NetBSD checkout and reference tools are already present.

```sh
make netbsd-source
make netbsd-reference
make netbsd-userland
make netbsd-emulator
make netbsd-shell
```

- [Userland][shelluser] builds the m68k headers, startup objects,
  libraries and static shell in a disposable local clone. It uses
  the reference tools with private source, object and destination
  directories. Rebuild after a NetBSD or toolchain change.
- [The emulator build][shellbuild] fetches [Hatari at 7deb4ff4c41b][hatari]
  and checks the pin. It adapts a private copy under `build/netbsd/hatari`
  and links the host fixture with the project's RP2354B register,
  serial and device code. Rebuild after adapter, firmware or map
  changes. SDL2 is a build dependency. The test runs headless.
  The GPL CPU build stays local. Neither upstream tree is modified.
- `make netbsd-shell` runs `netbsd-shell-kernel`, `netbsd-shell-image`
  and `netbsd-shell-test` in order. The [image builder][shellroot] uses
  `nbmakefs` for big-endian FFS1, 4 KiB blocks and 512-byte fragments.
  It sets the source commit time, installs the disk using `mdsetimage`,
  checks the ELF load window and packs the monitor's raw SD format.
  Rerun the image and test stages for changes confined to the RAM disk.
- Use `make netbsd-shell-run` for a live session. Wait for `leo# `,
  type `check` and press Enter. `exit` restarts the guest shell.
  Host EOF (Ctrl-D on an empty line) stops the emulator. Use
  `make netbsd-kernel` to rebuild and boot the separate [MMU diagnostic](#mmu-handoff).
- Under `build/netbsd/shell/`, see `userland.log`, `kernel/kernel.log`,
  `kernel/elf.txt`, `md.img`, `netbsd`, `sd.img`, `SHA256SUMS`,
  `console.log`, `cpu.log` and `boot.txt`. Only `sd.img` is a complete
  monitor image. The test checks its contents against the ELF and
  disk before starting. The large builds are opt-in. `make check`
  includes offline tests of the transcript, counters and bus decode.

### Drivers and assumptions

The shared m68k vector table, bus-error and trap handlers, process
page maps, context switches and syscall path handle user execution.
The kernel uses soft-float code throughout. `FPU_EMULATE` handles
user F-line traps. The [guest test][shellcheck] uses volatile operands
and `-m68881`. The compiler emitted `fmul.x`, `fadd.d` and `fcmp.d`.
On the board, FC 7 with CPU-space type 2 and coprocessor ID 1 must
receive BERR# alone to enter vector 11. See [MC68030UM §7][buscycles],
pp. 7-70 and 7-74, and [§8][exceptions], pp. 8-10–11.

The [bridge driver][shelldriver] uses supervisor byte accesses through
the cache-inhibited mapping and the [register ABI](southbridge.md#register-contract).

- Local level 2 autovector 26 dispatches timer, console and
  network sources.
  Acknowledge does not clear them. The driver services the timer first,
  clears expired and missed flags, then accounts for each elapsed tick
  using the wrapping counter. A read of the high byte snapshots all
  four bytes. Interrupt exclusion protects the read sequence.
- A 1 ms firmware interval and divisor 10 give `hz=100` and a 10 ms
  timecounter resolution. The same source drives `hardclock`. This
  assumes a continuously running bridge. There is no separate statistics
  clock. Early `delay()` uses 25 NOPs per requested microsecond with
  caches off, assuming at least one CPU clock per NOP at up to 25 MHz.
  This conservative loop still needs calibration.
- The kernel console polls the port. Each TTY masks its own receive interrupt
  while a serial soft interrupt drains up to 64 bytes into the line
  discipline. Queued output retries after one tick if the FIFO fills.
  Minimal [PID 1][shellinit] opens a fresh controlling console for
  each shell, reaps children and waits one second before restarting.
  NetBSD revokes the old controlling terminal on session leader exit.
- The guest warns about limited entropy and uses filesystem time.
  The monotonic clock test establishes neither trustworthy wall time
  nor readiness for secure key generation. RTC, entropy collection,
  normal login and shutdown remain open. SHELL storage is volatile.

### Shell memory budget

Calculated from the linked ELF, with exclusive end addresses and 4 KiB
pages. RX starts at 00010000 and spans 1,131,868 bytes. RW starts at
00125000 with 3,215,748 file bytes plus 32,336 bytes of BSS. End
0043DFD4 rounds to 0043E000. The 3 MiB disk occupies 768 pages
**inside** RW. The three stripped static programs alone need about 2.3 MiB
before filesystem overhead.

| Use | KiB | Pages |
| --- | ---: | ---: |
| Physical DRAM | 32,768 | 8,192 |
| Both monitor reservations | 128 | 32 |
| Kernel, embedded disk and alignment | 4,280 | 1,070 |
| Remaining before bootstrap and VM allocations | 28,360 | 7,090 |
| Difference through the startup memory report | 556 | 139 |
| Available at startup in simulation | 27,804 | 6,951 |

The final two rows use the guest's `uvm_availmem(false)` report.
Availability is sampled before mounting root and starting processes.
It is not a peak working-set measurement.

### Shell simulation results

The [board adapter][shellcpu] uses Hatari's 68030 interpreter and PMMU
with the FPU disabled. It starts at the ROM reset vectors with the
overlay active. The only initial console input is `load` then `go`.
The [boot test][shellboot] waits for each prompt before sending more
input. It checks the handoff, SD read count, both 64 KiB monitor
reservations, guest output, user instruction and exception counters.
No shell output or process state is injected.

One cold boot read 8,494 sectors, executed 841,149 user instructions
and took 561 user syscall traps. There were 934 timer-bearing interrupts
and 24 user F-line traps after input began. Interrupt counts can vary with host input
scheduling. The test accepted the
following exchange, with unrelated kernel log lines omitted.

```text
leo# check && echo OK
clock 220 ms
fork pid=47 child=48 exit=37
FPU 1.5 * 2.25 + 0.125 = 3.5
OK
leo# echo $((6*7))
42
leo# exit
leo# echo $((20+3))
23
leo#
```

| Artifact | SHA-256 |
| --- | --- |
| `md.img` | `1abf69ab0bb9fe3e79d4ecd83b6c24247567546c142f40e35837176becf7583f` |
| `netbsd` | `114b1d7fc77c17ecd4dc2a8058ecb580759e71432a47724e6b2bb87f8bad3a9a` |
| `sd.img` | `ff77e1c015ef27a41eae1a21e436d3cbd571bf01a77e413296780fec16ef21ba` |

The adapter advances one model millisecond per 2,048 instructions
or idle step. It supplies autovectors and the CPU core raises F-line
exceptions directly. Unsupported physical accesses stop the simulation.
The separate [pin test][localtest] checked BERR# alone for reads and
writes at all 16 word offsets in the absent 68881 interface, then a
normal user RAM read and a level 2 IACK. These checks complement the
[board bus tests](#board-and-peripherals). They do not measure real
time, USB transport, SPI electrical behaviour or exception timing.

## Persistent SD root

**Complete in functional simulation.** SDROOT uses the [same shell](#single-user-shell),
TTY and clock with a separate FFS volume. Use expendable media only.
The single-user root console is unauthenticated. The [management guide](management.md#firmware-and-ownership)
covers offline provisioning, boot updates and recovery.

### Reproduce the two cold boots

Use the [shell build prerequisites](#build-and-boot). Reuse the pinned source,
reference tools and userland if already built. Rebuild the emulator
after changing firmware, register definitions or its board adapter.

```sh
make netbsd-source
make netbsd-reference
make netbsd-userland
make netbsd-emulator
make netbsd-sd
make sd-test monitor-test firmware-test
```

`make netbsd-sd` runs `netbsd-sd-kernel`, `netbsd-sd-image` and
`netbsd-sd-test` in sequence. Output is under `build/netbsd/sd/`.
The kernel build uses a private overlay. The image builder makes a
big-endian FFS1 filesystem with 4 KiB blocks and 512-byte fragments.
Only the test copy `disposable.img` is opened for simulated writes.
The separate SHELL and LEO68K targets still exercise RAM disk boot
and the MMU diagnostic.

| Artifact | Purpose | SHA-256 for the simulated run |
| --- | --- | --- |
| `kernel/netbsd` | SDROOT ELF | `57c05a0ed6a2ec5a34911fa1bd089ab93bd11293fc71fa778c2eb1a6fafbacb7` |
| `boot.img` | Padded boot image for CDC 1 | `c53ed32a01adc5e601b2367dffe3c6a94c2dac21f3bb61f75540b123b126deee` |
| `root.ffs` | Initial root volume | `098d821594dbdcc50194703a8031e71edfd5c8df23c6a9faf44979f6d458812f` |
| `sd.img` | Full disk for initial provisioning | `bce64e20c3cdad3279e7331d275aba0b4ce978885c5e96d0d229ffce8c69de22` |

### Calculations and driver limits

- The [shared raw layout](management.md#interrupted-uploads-and-rom-changes)
  reserves 196,608 × 512 bytes (96 MiB) before root. Root uses
  16,384 sectors (8 MiB), giving a 104 MiB disk. Each boot slot
  fits a 32 MiB ELF and one header sector. The ROM still enforces
  both 64 KiB DRAM reservations on loadable segments.
- RX starts at 00010000. RW starts at 00124000 and ends at 0013CFD4
  exclusive. Rounding up to 0013D000 gives 1,204 KiB for the kernel
  and alignment. After the two reservations, 31,436 KiB remain before
  bootstrap and VM allocations.
- [leosd](https://github.com/thomasdstewart/leo68k/blob/main/netbsd/leo68k/leo68k/leosd.c)
  exposes only `/dev/leosd0a` (block major 10, minor 0). It takes the
  mounted lock at attach, checks media generation and bounds, and
  transfers one 512-byte sector at a time through the [bridge](southbridge.md#register-contract).
  The firmware independently checks the label and root write range.
  Each write buffer finishes with an explicit flush. The driver also
  accepts `DIOCCACHESYNC`. A timeout after 2,000,000 status polls
  takes the driver offline. Poll counts have no fixed wall time.
- Synchronous polling at `splbio()` can delay level 2 clock and console
  service during programming. Measure latency and dropped ticks before
  relying on timekeeping or sustained traffic. There is no hot swap,
  swap partition, filesystem repair tool or orderly shutdown utility.
  Restore read-only before stopping. Removal invalidates the mount
  until restart. Keep a backup outside the card.

### Simulation results

1. A new Hatari process starts at reset. ROM loads A and hands off at
   00010000. NetBSD reports 32,768 KiB total and 30,836 KiB available,
   mounts FFS on `leosd0a` and starts the shell. `persist write` checks
   the read-only flag and a failed create with EROFS, remounts writable,
   creates its test file exclusively and writes `leo68k persistent root`
   including its terminating zero. It calls fsync, closes, syncs,
   remounts read-only and checks the exact file and EOF. The test
   verifies changes in root and byte-for-byte preservation before it.
2. After stopping that guest, a fresh fixture issues the monitor grant
   through the register interface. It runs the host installer against
   the C firmware and SPI model on the same file. It uploads the same
   2,878-sector kernel to B for a controlled comparison. The only
   permitted writes are invalidation, image and commit in B. The test
   compares the entire disk with the expected result. The linked ROM
   command is tested separately. The fixture models CDC bytes directly.
3. A second cold process loads B generation 2 and runs `persist read`.
   It requires a read-only mount, exact contents through EOF and no
   card writes. The disk must remain byte-identical across this boot.

| Boot | CMD17 reads | CMD24 writes | CMD13 status checks |
| --- | ---: | ---: | ---: |
| A, write and sync | 5,043 | 46 | 59 |
| B, readback | 5,039 | 0 | 0 |

The first run includes 46 per-sector checks and 13 additional flushes.
See `boot.txt`, `write.log`, `read.log`, `write.cpu` and `read.cpu` for
hashes, transcripts and counters. These tests exercise software ordering
and modelled media. Physical USB timing, internal card persistence and
power-cut behaviour remain open.

## Bench checks open

**The SD root remains unmeasured.** After hardware release repeat the independent
JP2 test below first. Power down, open JP1–JP4 and begin at 16 MHz.
Use the matched ROM, RP firmware and a disposable card. Log both J4
ports, probe J5.2 CS#, .3 CMD, .4 supply, .5 SCK, .7 DAT0 and .9 detect.
Capture TP99/100, TP33–35, U1 address, FC, AS#, D31–24 and CIIN#.

1. With no card require a working prompt, failed `load` and no jump.
   Repeat with a legacy rescue image and require its expected entry.
   Insert the v2 card while powered down. Boot A, require the messages
   and memory report above and run `persist write`. Require
   `write fsync sync read-only OK` and `persistent data OK`. While
   mounted attempt upload and management reset. Require BUSY, no
   overlapping SPI writes and no reset pulse.
2. Once read-only, power down and restart into the monitor. Park,
   [install B](management.md#firmware-and-ownership), confirm
   `go` alone cannot jump, then cold boot B and run `persist read`.
   Require exact bytes through EOF, zero CMD24 on this boot and
   unchanged root across the update. Repeat the [power interruption
   tests](management.md#bench-checks-open) on sacrificial copies.
3. Require J5.4 at 3.25–3.465 V and card current ≤250 mA. Screen for
   initialisation within 1 s, data tokens within 100 ms and programming
   busy within 500 ms. Require zero R2 errors on success, ≤280 service
   clocks at 144 MHz and ACK stable ≥5 ns before edge 61. Record
   interrupt delays, console loss and actual programming times. Require
   the [interface checks](southbridge.md#bench-checks--open) before
   repeating at 25 MHz. Keep these tests open until measured.

**The shell remains unmeasured.** After release, repeat the [independent JP2
and monitor tests](monitor.md#bench-checks--open) at 16 MHz. With
power off leave JP1–JP4 open. Use the verified monitor, RP
firmware and a disposable card with the SHELL `sd.img` at LBA 0.
Connect J4 CDC 0 with DTR asserted. Capture J5 GP32–35, TP99/100,
TP33–35, GP30, U1 G12/G13/H13, FC, address, AS#, R/W, D31–24,
CIIN# and AVEC#. Record hashes, clock and traces.

1. Issue `load` and `go`. Require entry 00010000, both MMU messages,
   32,768 KiB total, FFS on md0a and an interactive prompt. Verify
   supervisor byte transfers at E0000010–13, E0000030–37 and
   E0000041–42 with CIIN# low and no BERR# on these transfers.
2. Trigger on GP30. Require IPL 101, FC 7 read FFFFFFF5 with AVEC#
   alone and no bridge request. With no console input, time 100 timer
   periods between like edges. Use 0.99–1.01 s as a provisional screen.
   For delay calibration bracket `delay(1000)` with two scratch writes
   in an instrumented kernel at high IPL. Require at least 1 ms between
   writes and record the excess at each qualified clock.
3. Repeat the shell exchange above. Require 200–1,000 ms guest sleep,
   distinct process IDs above 1, child exit 37, exact result 3.5,
   `OK`, 42 and 23 after restart. On FC 7 type 2, ID 1, require
   BERR# alone, no other responder and successful emulation. Reject
   stray bus faults, hangs or lost console bytes. Check the
   [interface limits](southbridge.md#bench-checks--open) before any
   higher clock trial. Keep all measurements open until captures exist.

**The first kernel message remains unmeasured.** After board release, follow the
[independent JP2 boot check](monitor.md#bench-checks--open) first.
Power down, remove JP2 and keep JP1, JP3 and JP4 open. Use the verified
monitor and a disposable card containing that build's raw image at LBA 0.
Start at 16 MHz. Assert DTR on J4 CDC 0, issue `load` and `go` and
capture J5 GP32–35, U1 address, FC, AS#, R/W, D31–24, CIIN# and
TP33–35. Require entry 00010000, one exact pre-MMU line as above,
supervisor byte accesses only at E0000010/11 during output, CIIN#
low on those cycles and no BERR#. With caches off, confirm repeated
fetches at `leo_wait` and no further I/O. Repeat at the upper clock
only after timing qualification.

**The MMU handoff remains unmeasured.** Repeat the [independent boot and
monitor checks](monitor.md#bench-checks--open) at 16 MHz first. With
power off remove JP2, leave JP1, JP3 and JP4 open, then boot the
diagnostic image over the monitor's SD path. Capture J4 CDC 0, TP99/100,
TP33–35, U1 FC2–0, CIIN#, address and D31–24. Require exactly one
pre-MMU and one post-MMU message in order, matching the
[simulated SD boot](#simulated-sd-boot).
Console transactions must be supervisor data bytes to E0000010/11,
CIIN# low, with no BERR# or simultaneous responders. Confirm the
controlled fault separately against the [bus limits](bus.md#bench-checks--open).

For the supervisor faults on a first article, use the MMU diagnostic with
the handler logging SR, PC, SSW, fault address, SP and result on J4.
Probe U1 AS#, FC2–0, R/W, address and data, TP35 BERR# and TP92
ROM_OFF. Inhibit caches for the capture. Repeat the two remaps and
data faults above. Require the two return values and data words in
order, one vector 2 per fault, no external BERR# for an MMU violation,
no write to 0011B008 during the protected access, then a single
successful store of 89ABCDEF after repair. The standalone test's address
00023008 falls in kernel text here. Use the physical page addresses
in the [handoff transcript](#simulated-sd-boot). Check MMUSR 0402 then 0802 and results ABCDEF01
then 89ABCDEF. Decode the actual frames against Table 8-6. A format B
store can save PC 000100BE instead of the format A boundary PC 000100C0.
Require the final return from the LWP0 stack at 00125FB0 to the loop at
000100A2, with SP restored to 00125FB4 and no further I/O. Keep these
checks open until captures exist.

For the board and peripherals, repeat the [JP2 and SD procedures](monitor.md#bench-checks--open)
with the monitor's test image. Require latch 01 then 03, one offline fault
with JP2 fitted and exactly one `payload OK` with JP2 open. Repeat
the [edge 63/64 test](bus.md#bench-checks--open) using scratch only.
Then use `build/review/board/sd.img` with the radio disconnected.
Queue one Z on GP37 at 115200 8N1 before `go`, ground J8 pin 1,
and use a known UTC clock at J7. Probe GP36/37, GP38/39, GP30,
U1 G12/G13/H13, FC, A3–1, AVEC#, AS#, D31–24 and TP35 BERR#.
Require one Z echo, the RTC fetch within one second, panel input 01,
IPL 101, one FC 7 acknowledge with AVEC# alone and active byte 04
until the timer clear. Require the resumed code to issue the deliberate
word read at E0000020, one BERR# without a FIFO strobe and vector 2
through 00012008 into the payload's fault loop. Compare addresses to
`board.lst`. Capture bus traffic with caches off and check timings
against the [interface limits](southbridge.md#bench-checks--open).
Repeat at the upper clock only after qualification.

[leoport]: https://github.com/thomasdstewart/leo68k/tree/main/netbsd/leo68k
[leobuild]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/kernel.py
[leotests]: https://github.com/thomasdstewart/leo68k/blob/main/tests/test_kernel.py
[leolink]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/leo68k/conf/kernel.ld
[leopmap]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/leo68k/include/pmap.h
[leoboot]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/boot.py
[leostart]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/leo68k/leo68k/locore.s
[leomd]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/leo68k/leo68k/machdep.c
[cache]: ../datasheets/mc68030um-08-section-06-on-chip-cache-memories.pdf
[buscycles]: ../datasheets/mc68030um-09-section-07-bus-operation.pdf
[board]: https://github.com/thomasdstewart/leo68k/blob/main/sim/board.py
[fixture]: https://github.com/thomasdstewart/leo68k/blob/main/tests/rp_fixture.c
[boardguest]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/board.s
[boardtests]: https://github.com/thomasdstewart/leo68k/blob/main/tests/test_board.py
[virt]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/virt68k/virt68k/locore.s#L85-L186
[atari]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/atari/atari/locore.s#L380-L471
[link]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/virt68k/conf/Makefile.virt68k#L68-L69
[init]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/atari/atari/atari_init.c#L547-L615
[atparam]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/atari/include/param.h
[param]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/virt68k/include/param.h
[pmap]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/m68k/pmap_68k.c#L5484-L5505
[pmap2]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/m68k/pmap_68k.c#L6091-L6128
[physload]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/m68k/m68k_machdep.c#L151-L267
[enable]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/m68k/mmu_enable.s#L93-L119
[vio]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/virt68k/include/pmap.h
[fault]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/m68k/buserr_2030.s#L66-L103
[devices]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/virt68k/conf/files.virt68k
[layout]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/include/pmap_68k.h#L315-L355
[fields]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/include/mmu_51.h#L213-L221
[exceptions]: ../datasheets/mc68030um-10-section-08-exception-processing.pdf
[generic]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/virt68k/conf/GENERIC
[mach]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/include/linux_bootinfo.h#L116-L128
[bootinfo]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/m68k/linux_bootinfo.c#L246-L295
[script]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/reference.py
[mmu]: ../datasheets/mc68030um-11-section-09-memory-management-unit.pdf
[backend]: https://github.com/thomasdstewart/leo68k/blob/main/sim/m68030.py
[walker]: https://github.com/thomasdstewart/leo68k/blob/main/sim/pmmu.py
[supervisor]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/mmu.s
[mmutests]: https://github.com/thomasdstewart/leo68k/blob/main/tests/test_mmu.py
[hatari]: https://github.com/hatari/hatari/tree/7deb4ff4c41bfafcf0cd5f0da0281d5e10269ef1
[shellconf]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/leo68k/conf/SHELL
[shelluser]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/userland.py
[shellbuild]: https://github.com/thomasdstewart/leo68k/blob/main/sim/shell/build.py
[shellroot]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/ramdisk/__main__.py
[shellcheck]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/ramdisk/check.c
[shelldriver]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/leo68k/leo68k/bridge.c
[shellinit]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/ramdisk/init.c
[shellcpu]: https://github.com/thomasdstewart/leo68k/blob/main/sim/shell/leo.c
[shellboot]: https://github.com/thomasdstewart/leo68k/blob/main/sim/shell/boot.py
[localtest]: https://github.com/thomasdstewart/leo68k/blob/main/tests/test_local.py
