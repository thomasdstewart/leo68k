# NetBSD PPP and Wi-Fi gateway

**Complete in simulation.** The ESP32-C3 firmware also
cross-builds for RISC-V. Physical USB, UART, carrier and RF checks
remain [open](#bench-checks-open). The [fabrication hold](fabrication.md)
still applies.

## Key findings

- NetBSD can run `pppd` on `/dev/ttyN0` while the shell stays on
  J4 CDC 0. J4 CDC 1 remains available for management. Use a separate
  USB to 3.3 V UART adapter **in place of** the radio at J6 for the
  Linux test. No new USB endpoint, ROM, RP firmware or PCB change is
  required. Booting to the shell needs neither a peer nor credentials.
- Both virtual links carried a DNS lookup and all 256 byte values
  through a dropped UDP response. After a longer simulated outage
  NetBSD closed and reopened PPP automatically. The console answered
  during the outage. The gateway waits silently for the guest to
  initiate PPP so it cannot fill the receive FIFO while the CPU is
  still in ROM.
- The [pinned NetBSD event loop][events] can close the TTY in
  `handle_events()` on LCP timeout and immediately read the closed
  descriptor. In the first outage test this ended `pppd` with
  `Bad file descriptor`. [The build][pppd] guards that read when
  the phase is dead in a private copy. It requires exactly one match
  and verifies the original checkout remains clean.

## Build and repeat

Use Linux with the [shell build prerequisites](netbsd.md#build-and-boot).
Reuse the pinned source, reference tools and userland if current.
Rebuild the emulator so it includes the serial adapter. Run these commands
from the repository root.

```sh
make network-test
make netbsd-source
make netbsd-reference
make netbsd-userland
make netbsd-emulator
make netbsd-network-kernel netbsd-pppd
make netbsd-network-image
make netbsd-usb-test
```

The first command runs seven offline tests. The last boots against
a Linux userspace PPP peer on a raw PTY. It needs no ESP SDK, host
routes, root privileges or kernel `/dev/ppp`. The latter device was
unavailable here. Linux kernel PPP interoperability remains open.

For both boots, use [ESP-IDF v5.4.3][idf] with its [lwIP submodule][lwip].
The Makefile checks both commits. Start with a clean recursive checkout.

```sh
git clone --branch v5.4.3 --recursive https://github.com/espressif/esp-idf.git build/esp-idf
export IDF_PATH="$PWD/build/esp-idf"
make netbsd-network-test
```

With those prerequisites, `make netbsd-network` rebuilds the kernel,
daemon and image and runs both tests. The test target alone reuses
the built images. For the separate carrier cross-build, use CMake,
Ninja and Espressif's tools in a subshell.

```sh
(
  "$IDF_PATH/install.sh" esp32c3
  . "$IDF_PATH/export.sh"
  make esp32c3
)
```

This generates `build/esp32c3/flash_args`, bootloader, partition table,
application, ELF and `SHA256SUMS`. It never flashes a device. Use a
fresh build directory when changing SDK or configuration defaults.

**Build environment exception.** The vendor Python constraints download
from `dl.espressif.com` returned HTTP 403 here. The verified build used
Python 3.12.14 in a separate environment, the SDK core requirements
with `esptool==4.14.0`, `esp-idf-kconfig==2.6.0`,
`idf-component-manager==3.1.3` and `setuptools==80.10.2`, and the SDK's
`idf_tools.py` installations of `riscv32-esp-elf` (esp-14.2.0_20250730)
and `esp32ulp-elf`. With those tools on PATH the following command
checks the core requirements using locally managed package versions.

```sh
IDF_COMPONENT_MANAGER=0 IDF_PYTHON_CHECK_CONSTRAINTS=no make esp32c3
```

A fresh output directory reproduced the bootloader, partition table
and application hashes from the initial cross-build. The [clean build](verification.md)
also reproduced the application hash with these pins. The vendor
constraints download still returned HTTP 403. Repeat the dependency
check with that file before release.

## Connection and operating limits

The [NETWORK configuration][kernel] extends SDROOT with IPv4, loopback
and PPP. Use a fresh [full SD image](management.md#interrupted-uploads-and-rom-changes)
on expendable media. Updating only a kernel slot leaves the old root
without the new binaries and device node. Boot with `load` then `go`.
At the shell, start `pppd &` once. Wait for local `10.68.0.2` and remote
`10.68.0.1` before running `netcheck`.

- The [bridge](southbridge.md#register-contract) uses two TTYs with
  separate queues and deferred receive handlers. Minor 0 stays the
  console. Major 12, minor 1 uses the network byte registers and
  reports a sticky overflow to the line discipline as a framing error.
  Both share level 2 with the timer, which runs first.
- Static NetBSD `pppd` sets the default route over a trusted direct
  cable. [Options][options] disable hardware flow control, peer
  authentication, VJ and CCP. LCP echoes every three seconds detect
  three missed replies. Persistent retries have a one-second holdoff.
  The RP link bit records recent bytes only. The guest uses a fixed
  resolver at `1.1.1.1`. On physical hardware it can send real queries.
  Keep both ends on an isolated lab network with no address overlap.
- On the read-only root, `pppd` warns that it cannot change the TTY
  permissions or write a PID file under the absent `/var/run`. The node
  is already root-only (0600). The daemon stays attached to the shell
  as a background job. Provide writable runtime storage, login controls,
  entropy and reliable time before general use. Keep the root read-only
  for these tests.
- The [station][station] uses Wi-Fi station mode with DHCP and a
  WPA2-PSK minimum. It routes through the default station interface.
  The [gateway][gateway] listens for PPP after the station gets an IP,
  enables IPv4 network address and port translation on the serial
  interface and tears down the link on disconnect or address change.
  It retries association. NAPT supplies no peer authentication.

### Carrier assumptions and credentials

Assume a 4 MiB ESP32-C3 carrier with its own boot straps, decoupling
and programming access. Check the [mechanical envelope](mechanical.md)
and [carrier qualification](qualification.md) before choosing a module.
The netlist and [RP pin table][pins] give the board side.

| J6 | Board | Carrier |
| --- | --- | --- |
| 1 | 3V3 | Supply |
| 2, 6 | GND | Ground |
| 3 | ESP_RX from U4.45, GP36 | UART1 RX on GPIO4 |
| 4 | ESP_TX to U4.46, GP37 | UART1 TX on GPIO5 |
| 5 | ESP_EN from U4.56, GP45 | Enable |

See [RP2350 release 9](../datasheets/rp2350-release-9.pdf), p. 541
and pp. 598–599 for the UART functions and selection. On the C3 use
the GPIO matrix ([pins][cpins], [UART1 signals][signals], [IOMUX][iomux]).
Reserve GPIO4/5 for serial. Use USB Serial/JTAG for diagnostics and
leave external JTAG off those pins. The C3 data sheet download at
`www.espressif.com` returned HTTP 403. Confirm pin multiplexing,
strap levels, chip enable timing and supply limits against the exact
module data sheet before hardware approval.

Keep credentials, generated NVS partitions and backups **outside Git
and build logs**. In a private directory with mode 0700, prepare a
mode 0600 CSV using these example fields. Substitute the actual values
locally using CSV quoting. SSID is 1–31 bytes and password 8–63 bytes.

```csv
key,type,encoding,value
leo,namespace,,
ssid,data,string,REPLACE_SSID
password,data,string,REPLACE_PASSWORD
```

From that directory in the SDK environment run

```sh
umask 077
python3 "$IDF_PATH/components/nvs_flash/nvs_partition_generator/nvs_partition_gen.py" generate leo.csv leo.bin 0x6000
```

The example placeholders produced a 24,576-byte image in the offline
generator test. NVS contains plaintext credentials. This build uses bootloader at
0x0000, table at 0x8000, NVS at 0x9000 and app at 0x10000.
Before any programming, verify the actual table and flash arguments,
back up the module and use a dedicated carrier programmer with the
board disconnected. Replacing NVS overwrites previous settings.
The firmware reads the `leo` namespace at startup and keeps the Wi-Fi
configuration in RAM. Missing NVS keys can cause a restart loop.
There is no automatic erase or open-network fallback.

## Calculations

- At 115200 bit/s, 8N1 takes ten bits per byte. The ceiling before
  framing and escaping is 11,520 bytes/s per direction. A full bit
  takes 8.681 µs. An empty 64-byte queue fills in 5.56 ms, less
  than one 10 ms clock tick. RX therefore relies on interrupts.
  Measure the longest service gap during SD polling. A full TX FIFO
  can also cost a tick before the TTY retries.
- The NETWORK ELF starts at 00010000. RW begins at 00149000 and ends
  at 0016631C exclusive. Rounding to 00167000 uses 1,372 KiB including
  alignment. With 128 KiB reserved for the monitor, 31,268 KiB remain
  before bootstrap and VM allocations. The simulated guest reported
  30,668 KiB available at startup. Peak use under load remains open.
- The ESP32-C3 app occupies 0xC7D40 bytes of 0x100000, leaving
  0x382C0 bytes (21.94%). The linked RISC-V ELF includes
  `ppp_listen`, `pppos_input_tcpip` and `ip_napt_forward`.

## Simulation results

The [test runner][boot] starts two Hatari processes in sequence from
the ROM reset vectors with the same read-only SD image. The guest runs
NetBSD's PPP line discipline, resolver and UDP sockets. The simulated
board exchanges bytes through the RP firmware queues with a second
raw PTY. It admits at most one network byte per model millisecond and
drains output on I/O accesses. This tests function only. It bypasses
USB enumeration and the real UART clocks, peripheral drivers and RF.

1. The Linux [test peer][linux] negotiates LCP and IPCP without header
   compression. It handles asynchronous escaping and FCS per
   [RFC 1662](https://www.rfc-editor.org/rfc/rfc1662), with
   [RFC 1661](https://www.rfc-editor.org/rfc/rfc1661) and
   [RFC 1332](https://www.rfc-editor.org/rfc/rfc1332) as protocol
   references. This is a fixed-address test peer for one guest.
2. The second peer compiles the firmware's `gateway.c` and the pinned
   Espressif PPPoS and NAPT sources for Linux. A single-threaded lwIP
   harness replaces FreeRTOS and station events. The default uplink is
   192.0.2.2/24 via 192.0.2.1 on a private datagram socket. The
   [fixture][packets] requires translated source 192.0.2.2 and valid
   IP and UDP checksums. Replies must reach the original guest socket.
3. No packets leave the host. Both fixtures answer the guest's query
   for `echo.test.` with 198.51.100.7, drop the first UDP echo on
   port 7007 and then return bytes 00 through FF. `netcheck` allows
   four attempts, two seconds each. The shell prints 42, then DNS,
   `UDP 256 bytes OK attempt 2` and PASS on both boots.
4. The test removes the simulated station until NetBSD reports three
   missed echoes and terminates the connection. The shell prints 23
   while offline. After restoration the same daemon renegotiates,
   resolves the name again and passes UDP on attempt 1.

| Cold boot | DNS queries | Echo requests | Dropped | Reconnects | SD reads / writes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Linux USB serial model | 1 | 2 | 1 | 0 | 6,680 / 0 |
| Gateway UART model | 2 | 3 | 1 | 1 | 6,680 / 0 |

See `build/netbsd/network/` for `boot.txt`, `usb.log`, `uart.log`,
the corresponding `.cpu` counters, build logs and checksums. Repacking
the same kernel and root reproduced all three image hashes. See [clean build
verification](verification.md) for the independent rebuild and boot results.

| Artifact | SHA-256 |
| --- | --- |
| NETWORK ELF | `499e2cfa57c53eb72545c681a47aa2ab012d0d65b09c329a285f9ddbd86b3166` |
| `boot.img` | `98924c0ec1f8bad188b7e002fe9ef60b62fbe0e117a3d7c1396b3d46bf8e1a80` |
| `root.ffs` | `bb1d8f697d5c9a6092feae50ca16aa853e5050b6861b692042a2e8b5e498c808` |
| `sd.img` | `642e67b54b5370aa33bec220f4512c0cc468a294e6e0171b38cd6a48598704b5` |
| `leo_gateway.bin` | `0a71e7882847282515a7f80033c4bfe45e971c3c7242dd5a7782167b3c1b3a76` |

## Bench checks open

No measurements exist. After release, record board, carrier and chip
revisions, image hashes, clock, probe skew, captures and console logs.
Start at 16 MHz, JP1, JP3 and JP4 open. Change jumpers, cables and
carriers with power off. Use the [power procedure](usb-power.md#bench-checks--open) and do
not drive an unpowered board.

| Procedure and probe points | Pass limits |
| --- | --- |
| Fit JP2 and run the [independent diagnostic](bringup.md#bench-checks--open) with the radio absent. Observe LED1, RESET# and HALT#. Repeat with the approved carrier. Remove JP2 for the monitor tests. | CPU tests all 32 MiB and executes from RAM with U4 held in reset. No unintended CPU reset or halt. With the bridge running, reach the shell before starting PPP. |
| With no carrier, connect isolated 3.3 V USB UART RX to J6.3, TX to J6.4 and ground to J6.2/6. Leave VCC and EN disconnected. Scope both directions. Use Linux `pppd` on the adapter with `115200 local noauth nocrtscts nodetach 10.68.0.1:10.68.0.2 novj noccp` in the isolated lab. | 8N1, 8.51–8.85 µs bit period (provisional ±2% screen), no framing errors or back-power. Negotiate the expected addresses. J4 CDC 0 accepts shell input and CDC 1 answers `?` independently. |
| Substitute the commissioned carrier. Probe J6.1 relative to J6.2/6, J6.5 and J6.3/4 during startup, association and transmit bursts. Check antenna clearance beyond the east edge against the [carrier envelope](mechanical.md#harness-and-enclosure). | Stay within the proposed 600 mA allocation and 3.25–3.465 V screen at J6 and the approved carrier limits. No brownout, unintended reset, serial diagnostics on UART1 or traffic before guest negotiation. |
| On each path route DNS at 1.1.1.1 to a controlled lab resolver and supply the echo service above. Run `netcheck`, drop one response and capture the uplink. Disable the AP through LCP termination, type shell arithmetic, restore the AP and repeat. | Exact address and 256-byte response on attempt 2 after loss. On Wi-Fi the uplink sees only the station source. Console stays responsive. Automatic reconnection and successful first-attempt echo within 60 s of AP restoration (proposed limit). |
| Stream both ways while exercising console and SD reads. Repeat during controlled writes on disposable media. Capture GP30, TP99/100, TP33–35, supervisor accesses to E0000020–23 and CDC 1 service maximum. | No overrun, lost bytes, unexpected BERR or cross-port data. Drain RX before queue capacity is exhausted. Only level 2 vector 26. Service ≤280 RP clocks at 144 MHz and IO_ACK stable ≥5 ns before edge 61. Apply all [bridge limits](firmware.md#bench-checks--open). |

[events]: https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/external/bsd/ppp/dist/pppd/main.c#L622-L624
[pppd]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/pppd.py
[kernel]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/leo68k/conf/NETWORK
[options]: https://github.com/thomasdstewart/leo68k/blob/main/netbsd/ramdisk/ppp.options
[station]: https://github.com/thomasdstewart/leo68k/blob/main/firmware/esp32c3/main/station.c
[gateway]: https://github.com/thomasdstewart/leo68k/blob/main/firmware/esp32c3/main/gateway.c
[pins]: https://github.com/thomasdstewart/leo68k/blob/main/spec/rp2354b.csv
[boot]: https://github.com/thomasdstewart/leo68k/blob/main/sim/network/boot.py
[linux]: https://github.com/thomasdstewart/leo68k/blob/main/sim/network/linux.py
[packets]: https://github.com/thomasdstewart/leo68k/blob/main/sim/network/packets.py
[idf]: https://github.com/espressif/esp-idf/tree/ea1c174c1cbb7348bd8ba0ff1eb306246938dd80
[lwip]: https://github.com/espressif/esp-lwip/tree/fd432e4ee2cfb7f7f1c7eb7227e0173412e7b84e
[cpins]: https://github.com/espressif/esp-idf/blob/ea1c174c1cbb7348bd8ba0ff1eb306246938dd80/components/soc/esp32c3/include/soc/gpio_num.h#L23-L24
[signals]: https://github.com/espressif/esp-idf/blob/ea1c174c1cbb7348bd8ba0ff1eb306246938dd80/components/soc/esp32c3/include/soc/gpio_sig_map.h#L26-L27
[iomux]: https://github.com/espressif/esp-idf/blob/ea1c174c1cbb7348bd8ba0ff1eb306246938dd80/components/soc/esp32c3/include/soc/uart_pins.h#L28-L29
