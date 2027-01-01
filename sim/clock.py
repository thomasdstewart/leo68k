"""Revision E topology in series resistor order, R70 through R85."""
GROUPS = (
    (('CPU', 27),),
    (('U188.1', 68), ('U188.13', 68)),
    (('U171.11', 30), ('U172.2', 75)),
    (('U177.11', 56), ('U179.11', 56)),
    (('U101.11', 51), ('U102.11', 51)),
    (('U136.11', 68), ('U135.11', 62)),
    (('U134.11', 51), ('U144.11', 51)),
    (('U129.2', 75), ('U130.2', 75), ('U173.2', 75)),
)
OUTPUT = {pin: f'CLK.{i}' for i, group in enumerate(GROUPS) for pin, _ in group}
OHMS = {pin: ohms for group in GROUPS for pin, ohms in group}
PINS = (3, 5, 7, 8)
PROBES = (0, 2, 4, 5)
SINKS = {('U1.E1' if pin == 'CPU' else pin): f'CK{i:02}' for i, pin in enumerate(OUTPUT)}
TAPS = {f'TP{21+j}': next(leg for leg, output in zip(SINKS.values(), OUTPUT.values())
                          if output == f'CLK.{i}') for j, i in enumerate(PROBES)}
DAMPERS = {f'R{70+j}': (OUTPUT[pin], leg, OHMS[pin])
           for j, (pin, leg) in enumerate(zip(OUTPUT, SINKS.values()))}
