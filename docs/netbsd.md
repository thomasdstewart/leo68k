# NetBSD port

**Step 15A complete.** The source baseline and entry requirements are
verified. No leo68k kernel has been built or booted yet. The [plan](../PLAN.md#netbsd-and-networking)
continues with a reference cross-build in 15B. Hardware remains on hold.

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
The first command downloads about 4.2 GiB of source and Git data
on disk. Only the initial fetch needs GitHub access.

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

## Startup review

Paths in this comparison refer to the pinned tree under `sys/arch/`.

| Topic | Reference implementation | leo68k decision |
| --- | --- | --- |
| Loader | [virt68k startup][virt] reads Linux boot records after the image. [Atari startup][atari] gets a machine ID and separate RAM sizes in registers and copies the kernel toward address zero. | Save the [monitor registers](monitor.md#entry-contract) before using D0 or A1 as scratch. Use the contiguous DRAM range reported in D0. No boot records follow the ELF. Preserve low RAM while the monitor owns its vectors. |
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

All 11 monitor and eight diagnostic tests passed. The monitor transcript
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
