"""14T incoming inspection. Capacitance in pF includes the fitted package and contacts."""
from scripts.clock_trial import VALUES
from sim.parts import loads
from scripts.local import LocalBus

# Maximum total at the named pin, including measurement uncertainty. See
# docs/clock-trial.md for vendor model references and non-guaranteed lots.
LIMITS = {
    "CIIN#": {"U178.3": 7.5},
    "CLK.3": {"U179.11": 7.5},
    "MA0": {"SIMM": 93.0},
    "WE#": {"SIMM": 125.0},
    **{f"D{24+i}": {f"U124.{2+i}": 4., f"U182.{18-i}": 4., f"U189.{2+i}": 5.75}
       for i in range(3)},
}


def inspection(rows):
    """Keep the catalogue control and the proposed purchasing limits side by side."""
    original = loads(LocalBus.packages)
    by_net = {row[0]: row for row in rows}
    for net, limits in LIMITS.items():
        _, pins, layout, _, limit, _, raw = by_net[net]
        # Clock pins in the functional model are grouped before physical fanout.
        sources = dict(original['CLK' if net.startswith('CLK.') else net])
        if not limits.keys() <= sources.keys():
            raise ValueError(f'Revisit receiver set for {net}')
        delta = sum(sources[pin] - pf for pin, pf in limits.items())
        adjusted = pins - delta
        yield (net, raw, adjusted, layout, adjusted+layout, limit, limit-adjusted-layout)


# Endpoints used by the tuned transient sweep. Neither typical value is a
# guaranteed minimum. Lower capacitance can increase ringing.
CLOCK_LIMITS = {
    'CLK.1': {'U101.11': (2.5, 3.), 'U102.11': (2.5, 3.)},
    'CLK.2': {f'U{ref}.11': (2.5, 3.) for ref in (134, 135, 136, 144)},
    'CLK.3': {'U171.11': (2.5, 3.), 'U177.11': (2.5, 3.), 'U179.11': (7., 7.5)},
}


def required():
    """Required intervals in pF, including uncertainty, for the tuned trial."""
    bounds = {(net, pin): (0., pf) for net, pins in LIMITS.items() for pin, pf in pins.items()}
    for net, pins in CLOCK_LIMITS.items():
        bounds.update({(net, pin): interval for pin, interval in pins.items()})
    for net, ref in [('CLK.1', 'C70'), ('CLK.2', 'C71')]:
        pf = float(VALUES[ref].removesuffix('p'))
        bounds[net, ref] = (round(.97*pf, 3), round(1.03*pf, 3))
    return bounds


def accept(samples):
    """Require both extremes for every item. A nominal measurement cannot qualify a lot."""
    bounds = required()
    if samples.keys() != bounds.keys():
        return False
    for key, (minimum, maximum) in bounds.items():
        lo, hi = samples[key]
        if not (lo > 0 and minimum <= lo <= hi <= maximum):
            return False
    return True
