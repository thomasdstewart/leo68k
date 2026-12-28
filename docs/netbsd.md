# NetBSD port

**Steps 15A and 15B complete.** The [reference kernel](#15b-reference-build)
builds. The monitor rejects its reserved load address as expected.
The [plan](../PLAN.md#netbsd-and-networking) continues with 68030
emulation in 15C. The leo68k kernel remains in 15E. Hardware stays on hold.

## Key findings

- NetBSD [commit a0acf24867f7](https://github.com/NetBSD/src/commit/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd)
  lists both `virt68k` and `atari` as m68k machines. It has no `leo68k` target.
- The default virt68k text address is `0x2000`. That is inside the
  monitor's reserved low memory. Start the new kernel at `0x10000` and
  check the **first loadable byte**, including any ELF headers the
  linker puts before the text. Keep the existing ROM checks intact.
- The current emulator fails a supervisor write to the translation
  control register. Step 15C needs a 68030 PMMU implementation before
  a post-MMU console message can count as boot evidence.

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

## Emulator probe

Run with the same Python and Unicorn installation as `make rom-test`.

```sh
/usr/bin/python3 netbsd/probe.py
make monitor-test rom-test
```

On Unicorn 2.1.0, a supervisor `MOVE.L` copied the test word successfully.
With identical addresses and SR 2700, `PMOVE (A0),TC` raised
`UC_ERR_EXCEPTION` at PC 00010000 before the readback. The standalone
probe exits nonzero on this limitation. A passing round trip alone would
still leave table walks, protection faults, ATC invalidation and RTE
untested. Step 15C must demonstrate those on the selected backend.

All 12 monitor and eight diagnostic tests passed. The monitor transcript
in `build/review/monitor/console.log` ends with `entry 00010000`, `go`
and `payload OK` from the existing test program. This verifies the
pre-MMU handoff only. The source checks exercise Git and upstream machine
selection without compiling a kernel.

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
[layout]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/include/pmap_68k.h#L319-L355
[fields]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/include/mmu_51.h#L213-L221
[exceptions]: ../datasheets/mc68030um-10-section-08-exception-processing.pdf
[generic]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/virt68k/conf/GENERIC
[mach]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/include/linux_bootinfo.h#L116-L128
[bootinfo]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/arch/m68k/m68k/linux_bootinfo.c#L246-L295
[script]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/reference.py
