"""Count the longest paths through the linked, interrupt-free RP2354B bus loop."""
import csv
from functools import cache
import re
import subprocess

from scripts.check_firmware import ELF, OUT
from scripts.southbridge import PIO, margins

COND = 'eq ne cs hs cc lo mi pl vs vc hi ls ge lt gt le'.split()


def decode(elf):
    text = subprocess.check_output(['arm-none-eabi-objdump', '-d', elf], text=True)
    names, code = {}, {}
    for line in text.splitlines():
        m = re.match(r'([0-9a-f]+) <(\w+)>:', line)
        if m:
            names[m[2]] = int(m[1], 16)
        parts = line.split('\t')
        if len(parts) >= 3 and parts[0].endswith(':'):
            pc = int(parts[0][:-1], 16)
            op = parts[2].split('.')[0]
            size = len(parts[1].replace(' ', '')) // 2
            code[pc] = (pc+size, op, parts[3].strip() if len(parts)>3 else '')
    return names, code


def analyze(names, code, extra_wait=0, *, beat_wait=0):
    poll, tx = names['bus_poll'], names['bus_tx']
    active = set()

    # Retain the return stack when following calls. Charge both outcomes of
    # every conditional branch independently and count all predicated slots.
    @cache
    def walk(pc, stack, first=False):
        if pc in (poll, tx) and not first:
            if stack:
                raise ValueError("Unbalanced calls")
            return {pc: (0, ())}
        if pc in active or not 0x20000000 <= pc < 0x20082000:
            raise ValueError(f"Loop or fetch outside SRAM at {pc:x}")
        active.add(pc)
        nxt, op, args = code[pc]
        pop_pc = op == "ldr" and args == "pc, [sp], #4" and bool(stack)
        if (args.startswith("pc,") and not pop_pc) or (op == "bx" and args != "lr"):
            raise ValueError(f"Indirect transfer at {pc:x}")
        edges = []
        if pop_pc:
            edges.append((stack[-1], stack[:-1], 6))  # POP {pc} using post-indexed LDR
        elif op in ('b', 'bl', 'cbz', 'cbnz') or op[0:1] == 'b' and op[1:] in COND:
            target = int(args.split(',')[-1].split()[0], 16)
            edges.append((target, stack+(nxt,) if op == 'bl' else stack, 4))
            if op not in ('b', 'bl'):
                edges.append((nxt, stack, 1))
        elif op == 'bx' and args == 'lr':
            edges.append((stack[-1], stack[:-1], 4))
        elif op in ('push', 'pop', 'ldmia', 'stmdb'):
            cycles = len(args.split('{')[1].split(',')) + 2
            if 'pc' in args:
                edges.append((stack[-1], stack[:-1], cycles+3))
            else:
                edges.append((nxt, stack, cycles))
        else:
            if op[-2:] in COND and op not in ('lsls','bics','adcs','sbcs','movs','teq'):
                op = op[:-2]
            if op in ('ldr','ldrb','ldrsb','ldrh','str','strb','strh','lda','stl','mcrr','mrrc','mul','mla'):
                cycles = 3
            elif op in ('ldrd','strd'):
                cycles = 4
            elif op in ('add adds sub subs rsb rsbs mov movs movw movt mvn mvns and ands orr orrs '
                        'eor eors bic bics ubfx bfi uxtb uxth cmp cmn tst lsl lsls lsr lsrs asr asrs '
                        'it ite itt ittt itte itet itete ittet rev rev16 clz adc adcs sbc sbcs neg negs').split():
                cycles = 1
            else:
                raise ValueError(f'Unmodelled instruction at {pc:x}: {code[pc]}')
            edges.append((nxt, stack, cycles))
        if op.startswith(("ld", "st", "push", "pop")):
            beats = (len(args.split('{')[1].split(',')) if '{' in args else
                     2 if op in ('ldrd', 'strd') else 1)
            edges = [(dest, frames, cost + extra_wait + beat_wait * beats) for dest, frames, cost in edges]
        result = {}
        for dest, frames, cost in edges:
            for end, (cycles, path) in walk(dest, frames).items():
                if end not in result or cycles+cost > result[end][0]:
                    result[end] = (cycles+cost, ((pc,cost),)+path)
        active.remove(pc)
        return result

    paths = walk(poll, (), True)
    tail = walk(tx, (), True)
    if set(paths) != {poll, tx} or set(tail) != {poll}:
        raise ValueError('Expected a single poll and TX boundary')
    return {'idle': paths[poll], 'tail': tail[poll], 'request': paths[tx]}


def check(paths, budget):
    # One PIO push per handshake, no subsequent word before the previous TX.
    # A missed poll can delay service by one complete idle iteration.
    gap = max(paths['idle'][0], paths['tail'][0])
    bound = gap + paths['request'][0]
    if bound > budget:
        raise ValueError(f"Service requires {bound} cycles, budget is {budget}")
    return bound


def main():
    names, code = decode(ELF)
    paths = analyze(names, code)
    with (OUT / 'service.csv').open('w') as stream:
        writer = csv.writer(stream)
        writer.writerow(['path', 'pc', 'instruction', 'operands', 'cycles'])
        for label, (total, path) in paths.items():
            print(f"{label}: {total} modeled cycles")
            for pc, cycles in path:
                _, op, args = code[pc]
                writer.writerow([label, f'{pc:08x}', op, args, cycles])
    bound = check(paths, PIO["service_cycles"])
    with (OUT / 'contention.csv').open('w') as stream:
        writer = csv.writer(stream)
        writer.writerow(['MHz', 'extra_wait_per_memory_instruction', 'cycles', 'spare_cycles', 'ACK_spare_ns'])
        for wait in (0, 1, 2, 3):
            stressed = analyze(names, code, wait)
            cycles = max(stressed['idle'][0], stressed['tail'][0]) + stressed['request'][0]
            spare = PIO['service_cycles'] - cycles
            for mhz in (16, 25):
                ack = margins(mhz)['ACK setup'] + spare * 1000 / PIO['clock_mhz']
                writer.writerow([mhz, wait, cycles, spare, round(ack, 3)])
    check(analyze(names, code, 3), PIO["service_cycles"])
    with (OUT / 'arbitration.csv').open('w') as stream:
        writer = csv.writer(stream)
        writer.writerow(['extra_wait_per_data_beat', 'cycles', 'spare_cycles'])
        for wait in range(5):
            stressed = analyze(names, code, beat_wait=wait)
            cycles = max(stressed['idle'][0], stressed['tail'][0]) + stressed['request'][0]
            writer.writerow([wait, cycles, PIO['service_cycles'] - cycles])
    check(analyze(names, code, beat_wait=2), PIO['service_cycles'])
    print(f"Service bound: {bound} cycles at {PIO['clock_mhz']} MHz")
    for mhz in (16, 25):
        spare = margins(mhz)
        if min(spare.values()) <= 0:
            raise ValueError(f"{mhz} MHz interface timing failed: {spare}")
        print(f"{mhz} MHz ACK margin at allocation: {spare['ACK setup']:.1f} ns")


if __name__ == '__main__':
    main()
