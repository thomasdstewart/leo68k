# NetBSD port

**Steps 15A–15C complete.** The [reference kernel](#15b-reference-build)
builds. The monitor rejects its reserved load address as expected.
[Supervisor translation and fault restart](#15c-supervisor-emulation)
pass in simulation. The [plan](../PLAN.md#netbsd-and-networking)
continues with board integration in 15D. Hardware stays on hold.

## Key findings

- NetBSD [commit a0acf24867f7](https://github.com/NetBSD/src/commit/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd)
  lists both `virt68k` and `atari` as m68k machines. It has no `leo68k` target.
- The default virt68k text address is `0x2000`. That is inside the
  monitor's reserved low memory. Start the new kernel at `0x10000` and
  check the **first loadable byte**, including any ELF headers the
  linker puts before the text. Keep the existing ROM checks intact.
- The 68030 backend passed linked translation tests, including
  recovery from invalid and write-protected pages. Check the [SRP
  prototype](#calculations-and-port-assumptions) before using the
  shared NetBSD bootstrap code.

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
and rerun the fetch. Use separate worktrees and object directories for
port patches and builds. Ordinary project tests use a local Git fixture
and require no NetBSD download.

## 15B reference build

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
a writable executable segment. The ROM permits these flags. In 15E link
at 00010000 or above and separate read-only code from writable data.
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

The linked Step 14 monitor ran with the real GENERIC ELF packed by
`rom/mkimage.py` and SD sectors supplied by the test fixture.

```text
leo68k
> load
invalid image
> go
load first
```

Only LBAs 0 and 1 were requested. The low 64 KiB compared byte-for-byte
equal before and after `load`. The kernel never executed. A valid Step 14
payload still loads and runs. The next CPU test is the [PMMU probe](#emulator-probe).

## Startup review

Paths in this comparison refer to the pinned tree under `sys/arch/`.

| Topic | Reference implementation | leo68k decision |
| --- | --- | --- |
| Loader | [virt68k startup][virt] reads Linux boot records after the image. [Atari startup][atari] gets a machine ID and separate RAM sizes in registers and copies the kernel toward address zero. | Save the [monitor registers](monitor.md#entry-contract) before using D0 or A1 as scratch. Use D0 as the contiguous DRAM size. No boot records follow the ELF. Preserve low RAM while the monitor owns its vectors. |
| Link and stack | [Makefile.virt68k][link] sets TEXTADDR to 2000. Startup computes relocation in A5, switches stacks and clears BSS with a bounded DBRA loop. | Link virtual and physical addresses equal. Test BSS larger than 256 KiB. The monitor already zeroes segment tails. Switch to a kernel stack and install vectors before enabling interrupts. |
| CPU and memory | [Atari][init] loads the 68030 supervisor root and TC. Its [page size][atparam] is 8 KiB. [virt68k][param] uses 4 KiB pages and reserves at least 16 MiB of kernel malloc **virtual space** for its device mix. | Select M68030 only. Begin with 4 KiB pages, no physical FPU and soft-float kernel code. Review the virtual arena separately from physical memory. Defer user FPU emulation to Step 16. |
| MMU transition | [Shared pmap][pmap] builds tables in two phases. [mmu_enable.s][enable] loads SRP, TT registers, TC and cache control. [virt68k I/O][vio] uses transparent translation at FF000000. | Reuse the two phases with zero relocation. Start with TT disabled. Use `PMBM_F_CI` and a kernel VA allocated by pmap for the bridge. Switch the console pointer at the transition. A fixed VA needs preallocated page tables. |
| Faults and devices | [buserr_2030.s][fault] examines the format, status and fault address. [virt68k][devices] attaches Goldfish and virtio devices. | Reuse the m68k fault path. Model both format A and B, including the status word at offset 0xA. Use the [Step 8 registers](southbridge.md#register-contract) and local level 2 autovector. |

## Calculations and assumptions

- With 4 KiB pages, 32 MiB gives 8,192 pages. The low and high 64 KiB
  reservations occupy 16 pages each. That leaves **8,160 pages** for
  loading, from 00010000 up to but excluding 01FF0000. Kernel image,
  bootstrap tables, stack and allocator needs must fit. Check the ELF
  against [all loader rules](monitor.md#card-layout-and-loader) in 15E.
- The [shared two-level layout][layout] uses 10 root bits, 10 leaf
  bits and 12 offset bits. With the [TC fields][fields], supervisor
  root enabled and translation off give `0x02c0aa00`. Setting bit 31
  gives `0x82c0aa00`. The probe uses only the disabled value.
- One page covers physical E0000000–E0000FFF. Hardware accepts only
  supervisor data bytes at offsets 00–BF. Preserve faults on all other
  offsets and avoid wider or speculative accesses. Keep devices
  cache-inhibited even with CIIN# wired. See the [bus references](bus.md#references)
  and Motorola [MC68030 User's Manual, pp. 8-8 and 8-28][exceptions]
  for bus faults and the saved status word.

## 15C supervisor emulation

**Complete in simulation for the tested supervisor operations.** The
[CPU adapter][backend] runs integer instructions in Unicorn's M68030
core. Its [paged MMU][walker] translates fetches and data accesses into
the same physical RAM. A first store requires a write permission check,
even if the guest previously read the page. A flush drops both address
translation cache (ATC) entries and the corresponding host mappings.
The [linked program][supervisor] creates its own tables, sets VBR,
handles vector 2, repairs descriptors, flushes and returns with `RTE`.
The host loads the segments directly and checks the result. The ROM
and board models join this backend in Step 15D.

### Emulator probe

Use the [ROM test toolchain](../hardware/README.md#local-checks).
No NetBSD source download is needed for these checks.

```sh
/usr/bin/python3 -m netbsd.probe
make mmu-test
cat build/review/mmu/trace.txt
```

The original 15A supervisor `MOVE.L` control and `PMOVE` TC round trip
pass with the adapter. To reproduce the original failure separately,
`/usr/bin/python3 -m netbsd.probe --native` exits nonzero on Unicorn
2.1.0 at PC 00010000 with `UC_ERR_EXCEPTION` on the first `PMOVE`.
The short probe keeps translation disabled. The linked test enables it.

`make check` builds the same `supervisor.elf` and runs the ten
[MMU tests][mmutests]. The review artifact includes the disassembly,
ELF and trace with its checksum and both stack frames. Debian binutils
2.44 and the Step 15B NetBSD toolchain produced identical flat images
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

**Step 15E must check the SRP prototype.** In the pinned GENERIC ELF,
`protorp` at 00303B64 starts with 80000202. NetBSD's [shared
definition][layout] includes the 68851 globally shared bit (bit 9).
The 68030 lacks that feature and specifies zero for these unused bits
(§9, pp. 9-51 and 9-53). Clear that bit for the new port before loading
the register. The adapter rejects the reserved bit. No physical response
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
- Fault restart covers aligned, single-transfer `MOVE.L (An),Dn` and
  `MOVE.L Dn,(An)` with DF set. The model chooses the in-progress read
  and boundary write cases explicitly. Opaque pipeline words are zero.
  It cannot predict which frame real silicon will select for a store.
  Unsupported cycles, layouts and restart forms stop the run.
- Step 15D needs reset and ROM execution, cache control, board bus
  errors and interrupt entry. Cover additional operands and fault
  paths encountered in 15E–F. User translation, full trap handling
  and FPU emulation remain for Step 16. No kernel has run on leo68k.

## Bench checks open

No measurements exist. After release, repeat the [independent boot and
monitor checks](monitor.md#bench-checks--open) at 16 MHz first. With
power off remove JP2, leave JP1, JP3 and JP4 open, then boot the
15F image over the monitor's SD path. Capture J4 CDC 0, TP99/100,
TP33–35, U1 FC2–0, CIIN#, address and D31–24. Require exactly one
pre-MMU and one post-MMU message in order, matching the emulated log.
Console transactions must be supervisor data bytes to E0000010/11,
CIIN# low, with no BERR# or simultaneous responders. Confirm the
controlled fault separately against the [bus limits](bus.md#bench-checks--open).

For the 15C cases on a first article, use the 15F diagnostic with
the handler logging SR, PC, SSW, fault address, SP and result on J4.
Probe U1 AS#, FC2–0, R/W, address and data, TP35 BERR# and TP92
ROM_OFF. Inhibit caches for the capture. Repeat the two remaps and
data faults above. Require the two return values and data words in
order, one vector 2 per fault, no external BERR# for an MMU violation,
no write at 00023008 until repair, then a single successful store
and the original SP. Decode the frame actually observed against
Table 8-6. A valid in-progress store frame can differ from the
simulated boundary case. Keep this check open until captures exist.

[virt]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/virt68k/virt68k/locore.s#L85-L186
[atari]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/atari/atari/locore.s#L380-L471
[link]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/virt68k/conf/Makefile.virt68k#L68-L69
[init]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/atari/atari/atari_init.c#L547-L615
[atparam]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/atari/include/param.h
[param]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/virt68k/include/param.h
[pmap]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/m68k/pmap_68k.c#L5484-L5505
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
