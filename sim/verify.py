"""Measure the event histories, including glitches between sample points."""
from bisect import bisect_right

from scripts.bus import REGIONS, alias_bounds, bounds
from sim.engine import TimingError, ps
from sim.run import RAM, BYTE, FAULT, VECTOR, at, edges


def require(condition, detail):
    if not condition:
        raise TimingError(detail)


def windows(log, active=0):
    start, stop = edges(log, active), edges(log, 1-active)
    require(len(start) == len(stop), "Incomplete pulse")
    return list(zip(start, stop))


def stable(s, keys, t, setup, hold, label):
    for k in keys:
        changes = s.log[k]
        i = bisect_right(changes, (ps(t), 2))
        s.check(label+" setup", t - changes[i-1][0]/1000 - setup, k)
        if i < len(changes):
            s.check(label+" hold", changes[i][0]/1000 - t - hold, k)


def check_bus(b):
    s, t = b.s, b.t
    log = s.log
    flash_regions = (alias_bounds(), bounds(REGIONS["rom"]))
    # Match every termination edge, not just levels sampled by the bus master.
    outputs = ("DSACK0#", "DSACK1#", "BERR#", "AVEC#")
    pulses = {k: windows(log[k]) for k in outputs}
    flash = windows(log["FLASH_OE"], 1)
    io = windows(log["IO_READ"], 1)
    require(not any(a < d and b_end > c for a, b_end in flash for c, d in io),
            "Flash and I/O overlap")
    last_off = 0
    for name, addr, write, start, a, ds, fall, sample, release, kind, accepted in b.transactions:
        require(last_off <= a, name + " stale response")

        assertions = []
        expected = {RAM: (0, 1), BYTE: (0,), FAULT: (2,), VECTOR: (3,)}[kind]
        for j in expected:
            key = outputs[j]
            require(pulses[key], name + " missing " + key)
            on, off = pulses[key].pop(0)
            assertions.append(on)
            last_off = max(last_off, off)
            require(ds <= on <= fall, name + " unexpected assertion")
            s.check("Termination setup", fall-on-2, name)
            s.check("Termination hold", off-fall-8, name)
            s.check("Response through release", off-release, name)
            s.check("Response release", 40-(off-release+s.wire), name)
        first = min(assertions)
        if kind == RAM:
            s.check("DSACK skew", 7-abs(assertions[0]-assertions[1]), name)
            req, = edges(log["REQ"], 1, a, release)
            grant, = edges(log["GO"], 1, req, release)
            s.check("RAM admission", 8*t-(req+t-accepted), name)
            s.check("RAM termination", 51*t-(sample-accepted), name)
            if name == "write":
                require(any(req < r < grant for r in edges(log["REF_R#"], 0)),
                        "Expected pending RAM write across refresh")
        if name in ("timeout", "ack64", "ack63"):
            win = name == "ack63"
            when, = edges(log["IO_DONE" if win else "TC6"], 1, a, release)
            elapsed = (when-accepted)//t
            require(elapsed == (63 if win else 64), f"{name} decided at {elapsed}")
            if name == "ack64":
                s.check("BERR deferred setup", fall-first-2)
            require(len(edges(log["IO_REQ"], 1, a, release+30)) == 1, "Repeated I/O request")
            if name == "timeout":
                require(edges(log["REF_R#"], 0, a, release), "No refresh during stall")
        for clk in edges(log["CLK"], 1, a, release):
            stable(s, ["CIIN#"], clk, 2, 8, "CIIN")
            require(at(log["CIIN#"], clk) == (kind == RAM), name + " CIIN")
        if kind == BYTE and write is None and any(lo <= addr <= hi for lo, hi in flash_regions):
            ce, = edges(log["FLASH#"], 0, a, release)
            deselect, = edges(log["FLASH#"], 1, release, release+40)
            s.check("Flash deselect", 30-(deselect-release+s.wire), name)
            oe, = edges(log["FLASH_OE"], 1, a, release)
            off, = edges(log["FLASH_OE"], 0, release, release+40)
            rom_oe, = edges(log["FLASH_OE#"], 0, a, release)
            valid = max(oe, max(start+20+s.wire+70, ce+70, rom_oe+35)+9.5+s.wire)
            s.check("Flash before ACK", first-valid, name)
            s.check("Flash read setup", sample-valid-2, name)
            s.check("Flash to CPU write", 27-(off-release+s.wire), name)
        if name == "overlay":
            require(at(log["ROM_OFF"], sample), "Overlay write lost")
    require(not any(pulses.values()), "Extra CPU response")
    for key in ("EN0", "EN1", "EN2", "EN3"):
        for on, off in windows(log[key], 1):
            for other in ("FLASH_OE", "IO_READ"):
                require(not any(lo < off and hi > on for lo, hi in windows(log[other], 1)),
                        "Multiple active bus drivers")
            for direction in ("W", "W2"):
                require(not any(on <= ts/1000 <= off for ts, _ in log[direction]),
                        "Driver reversed under load")


def check_simm(b):
    s, t = b.s, b.t
    log = s.log
    ma = [f"MA{i}" for i in range(11)]
    addresses = lambda time: sum(at(log[key], time) << i for i, key in enumerate(ma))
    cbr = edges(log["REF_R#"], 0)
    require(len(cbr) >= 10, "Insufficient refresh coverage")
    rows = {i: windows(log[f"RAS{i}#"]) for i in range(4)}
    cols = {i: windows(log[f"CAS{i}#"]) for i in range(4)}
    for groups, minimum, precharge, k in ((rows, 60, 40, "RAS"), (cols, 15, 10, "CAS")):
        for i, pulses in groups.items():
            previous = None
            for on, off in pulses:
                s.check(k+" pulse", off-on-minimum, str(i))
                s.check(k+" maximum", 10000-off+on, str(i))
                if previous:
                    s.check(k+" precharge", on-previous[1]-precharge, str(i))
                    if k == "RAS":
                        s.check("Row cycle", on-previous[0]-110, str(i))
                previous = on, off

    writes = windows(log["WE#"])
    for down, up in writes:
        s.check("Write pulse", up-down-10)

    # Classify CBR by pin order, independently of the phase decoder.
    for i in range(4):
        refresh = []
        for r, up in rows[i]:
            if not at(log["REF_R#"], r):
                for lane in cols:
                    cas, = [(c, end) for c, end in cols[lane] if c < r < end]
                    s.check("CBR setup", r-cas[0]-5)
                    s.check("CBR hold", cas[1]-r-10)
                    require(cas[1] < up, "CBR release order")
                    require(not at(log[f"EN{lane}"], r), "CBR data drive")
                stable(s, ["WE#"], r, 10, 10, "CBR WE")
                require(at(log["WE#"], r), "CBR with WE low")
                refresh.append(r)
        require(len(refresh) == len(cbr), "Missing refresh pin")
        for prev, cur in zip(refresh, refresh[1:]):
            require(abs(cur-prev-128*t) <= 33.5, "Refresh cadence")
            s.check("Refresh interval", 15625-(cur-prev))
    for lane in cols:
        cols[lane] = [(c, end) for c, end in cols[lane] if at(log["REF_C#"], c)]
        rows[lane] = [(r, end) for r, end in rows[lane] if at(log["REF_R#"], r)]

    for name, addr, write, start, a, ds, fall, sample, release, kind, accepted in b.transactions:
        if kind != RAM:
            continue
        bank = addr >> 24 & 1
        # Read cycles fetch the full word. Derive expected write lanes from
        # the sampled size pins and address independently of the gate model.
        lanes = range(4)
        if write is not None:
            remaining = (at(log["S1"], fall) * 2 + at(log["S0"], fall)) or 4
            first = addr & 3
            lanes = range(max(0, 4 - first - remaining), 4 - first)
        enables = []
        for i in range(4):
            on, = edges(log[f"EN{i}"], 1, a, release)
            off, = edges(log[f"EN{i}"], 0, release, release+40)
            enables.append((on, off))
            require(at(log["W" if i < 2 else "W2"], on) == (write is not None), "DIR")
            s.check("Driver release", 40-(off-release+s.wire), name)
            if write is None:
                s.check("RAM to CPU write", 27-(off-release+s.wire), name)
        ack = min(edges(log["DSACK0#"], 0, a, release))
        if write is not None:
            we, end_we = writes.pop(0)
            require(a <= we < end_we, name + " WE ownership")
        for i in (bank, bank+2):
            r, ru = rows[i].pop(0)
            require(a < r < fall, name + " RAS ownership")
            stable(s, ma, r, 0, 15, "Row")
            require(addresses(r) == addr >> 13 & 2047, name + " row")
            for lane in lanes:
                c, cu = cols[lane][0]
                s.check("RAS to CAS", c-r-20, name)
                s.check("CAS hold from RAS", cu-r-60, name)
                s.check("RAS hold from CAS", ru-c-15, name)
                stable(s, ma, c, 0, 10, "Column")
                require(addresses(c) == addr >> 2 & 2047, name + " column")
                require(at(log["WE#"], c) == (write is None), name + " WE")
                on, off = enables[lane]
                if write is not None:
                    require(we <= c < end_we, name + " WE pulse")
                    s.check("WE to CAS release", cu-we-15, name)
                    s.check("WE to RAS release", ru-we-15, name)
                    stable(s, ["WE#"], c, 0, 10, "Write enable")
                    s.check("Write data setup", c-max(ds-5+9.5, on)-s.wire, name)
                    s.check("Write data hold", min(release+7, off)-c-10, name)
                else:
                    column = max(max(ts for ts, _ in log[k] if ts <= ps(c))/1000 for k in ma)
                    valid = max(max(r+60, column+30, c+15)+9.5+s.wire, on)
                    s.check("Read before ACK", ack-valid, name)
                    s.check("Read data setup", sample-valid-2, name)
                    s.check("Read data hold", min(cu+3, ru+3, off)-sample, name)
                    following = edges(log[f"EN{lane}"], 1, cu)
                    if following:
                        s.check("DQ turnaround", following[0]-min(cu, ru)-15)
        for lane in lanes:
            cols[lane].pop(0)
    require(not writes, "Unexpected WE pulse")
    require(not any(rows.values()) and not any(cols.values()), "Unexpected RAM strobe")
