"""Independent 16 MHz outputs, with short paths grouped on the same pin."""
from functools import lru_cache
from itertools import product
from pathlib import Path

import numpy as np
from scipy.signal import lfilter

from scripts.clock_mesh import Network, RAILS
from scripts.nonlinear_clock import DRIVER, PIN_RLC, driver, land_area, metrics, tables
from scripts.jlcpcb import write
from scripts.local import LocalBus
from scripts.pair_copper import OUT, geometry, via_positions
from sim.clock import OHMS as ROUTED_OHMS, PROBES, OUTPUT
from sim.parts import loads

DEST = Path('build/clock-pairs')
# Each tuple is a receiver, section length in mm after the series resistor,
# resistance in ohms. Use the longest source escape allocation as a common stub.
STUB_MM = 2.25
GROUPS = (
    (('CPU', 10, 27),),
    (('U188.1', 10, 68), ('U188.13', 9, 68)),
    (('U171.11', 19, 51), ('U172.2', 18, 51)),
    (('U177.11', 14, 56), ('U179.11', 20, 56)),
    (('U101.11', 13, 43), ('U102.11', 17, 43)),
    (('U136.11', 12, 56), ('U135.11', 15, 56)),
    (('U134.11', 13, 43), ('U144.11', 18, 43)),
    (('U129.2', 6, 68), ('U130.2', 15, 68), ('U173.2', 22, 68)),
)
# Keep the original placement sweep as a control. The routed sweep uses
# the same part values and receiver assignments as the editable schematic.
if list(OUTPUT.items()) != [(pin, f'CLK.{i}') for i, group in enumerate(GROUPS) for pin, *_ in group]:
    raise ValueError('Review waveform grouping against the board')
CAPS = dict(loads(LocalBus.packages)['CLK'])


@lru_cache(None)
def distances():
    return via_positions()


class Output:
    def __init__(self, index, data):
        self.pins = {0: PIN_RLC[f'CLK.{index%4}']}
        self.data = data

    @lru_cache(None)
    def drive(self, corner, rise, rail, dt):
        iv, cd, w = driver(self.data, corner, rise, dt)
        currents = np.array(iv(np.arange(8001)*.001-2, rail)).T.copy()
        return currents, cd, w


def branch(model, index, caps, stress, signs, sections=2, copper=None, *, ohms_by_pin=None, far=None):
    net = Network(model)
    # Lump the whole output escape at the fork, including the R317 leg.
    stub, barrels = copper[f'CLK.{index}'] if copper else (STUB_MM, 0)
    common = (.12, .31)
    if far is not None:
        from scripts.clock_return import section, launch, TP_MM
        common = section(common, far[f'CLK.{index}'], stub, 0, 1)
    net.wire('0', 'start', stub, 0, common, barrels)
    if index == 0:
        net.wire('start', 'tap', 1, 390*(1+signs[-1]*.03), (.12, .31))
        net.add('tap', 21.351)
        net.add('start', .13)
    c, l = (.15*(1+.1*stress), .25*(1-.1*stress))
    for i, (name, mm, ohms) in enumerate(GROUPS[index]):
        vias = 1
        if copper:
            ohms = (ohms_by_pin or ROUTED_OHMS)[name]
            number = sum(map(len, GROUPS[:index])) + i
            mm, vias = copper[f'CK{number:02}']
        prev = 'start'
        net.add(prev, .07)
        probe = i == 0 and index in PROBES
        series = ohms*(1+.03*signs[i])
        if far is not None:
            prev = launch(net, i, name, series, (c, l), far)
            series = 0.
            if name == 'CPU':
                mm, vias, probe = mm-TP_MM, vias-1, False
        net.add(name, caps[i]+.365*(land_area(name)+probe)+(.07 if far is None else 0))
        # Keep each pi section long enough for the leapfrog time step.
        count = max(1, int(sections * min(1., (mm-.5)/3.)))
        locations = [0]
        if copper:
            via_mm = distances()[f'CK{number:02}']
            if name == 'CPU' and far is not None:
                if len(via_mm) != 1 or abs(via_mm[0]-.849) > .001:
                    raise ValueError('Check TP21 via')
                via_mm = []
            locations = [min(count-1, int(d*count/mm)) for d in via_mm]
            if len(locations) != vias:
                raise ValueError('Via count mismatch')
        for j in range(count):
            end = name if j == count-1 else (i, j)
            unit = (c, l)
            if far is not None:
                unit = section(unit, far[f'CK{number:02}'], mm, j, count)
            net.wire(prev, end, (mm+.5*stress)/count, series if not j else 0,
                     unit, locations.count(j))
            prev = end
    return net


def lead_current(net, volts, dt, peak):
    """Recover half-step package current from whole-step terminal voltages."""
    a, b, r, l = net.edges[0]
    gain = dt / (l + dt*r/2)
    # Both terminals start at the same potential before step zero.
    current = 1000*lfilter([gain], [1, r*gain-1], (volts[a]-volts[b])[:-1])
    if not np.isclose(np.abs(current).max(), 1000*peak, atol=1.e-6):
        raise ValueError('Current reconstruction differs from solver')
    return current


def pulse(net, volts, dt, peak):
    current = lead_current(net, volts, dt, peak)
    return (dt*np.count_nonzero(np.abs(current) > 50), dt*np.abs(current).sum(),
            dt*current.dot(current), np.abs(current[-round(1/dt):]).max())


def measure(net, i, corner, rise, rail, dt):
    v, peak = net.solve(corner, rise, rail, dt)
    names = [p for p,*_ in GROUPS[i]]
    a = np.stack([v[p] for p in names], axis=1)
    *_, width, _, excursion, count, wrong = metrics(names, a, rise, rail, dt)
    y = a if rise else rail-a
    times = []
    for wave in y.T:
        target = 1.5 if rise else rail-1.5
        j = np.argmax(wave>=target)
        times.append(dt*(j+(target-wave[j-1])/(wave[j]-wave[j-1])))
    # A reversal in the TTL threshold band risks extra clocks even when
    # the particular 1.5 V crossing looks clean.
    low, high = (.8, 2.) if rise else (rail-2., rail-.8)
    band = np.clip(y, low, high)
    reversal = (np.maximum.accumulate(band, axis=0)-band).max()
    clamp = net.model.drive(corner, rise, rail, dt)[0][:, 2]
    clamp_ma = 1000*np.abs(np.interp(v[0], np.arange(8001)*.001-2, clamp)).max()
    return (width, excursion, count, max(-v['0'].min(),v['0'].max()-rail),
            peak[0]*1000, reversal, clamp_ma, *pulse(net, v, dt, peak[0]), *times)


def sweep(job, *, dest=None, ohms_by_pin=None, far=None, floor=0.):
    path, i, dt, sections, routed = job
    copper = geometry() if routed else None
    m = Output(i, tables(path))
    names = [p for p, *_ in GROUPS[i]]
    results = []
    endpoints = list(product(*[(floor if p != 'CPU' else 0., CAPS[p]) for p in names]))
    endpoints.extend(tuple(f*CAPS[p] for p in names) for f in (.25, .5, .75))
    variants = product(endpoints, (-1, 0, 1),
                       product((-1, 1), repeat=len(names)+(i == 0)))
    for caps, mode, signs in variants:
        net = branch(m, i, caps, mode, signs, sections, copper, ohms_by_pin=ohms_by_pin, far=far)
        for corner, rise, rail in product(DRIVER, (True, False), RAILS):
            results.append((corner, int(rise), rail, mode, *caps, *signs,
                            *measure(net, i, corner, rise, rail, dt)))
    fields = ['corner', 'rise', 'rail', 'stress', *(p+'_pF' for p in names),
              *(f'sign{n}' for n in range(len(signs))), 'edge_ns', 'excursion_V', 'crossings',
              'output_excursion_V', 'lead_mA', 'reversal_V', 'clamp_mA',
              'over50_ns', 'abs_pC', 'square_mA2_ns', 'tail_mA', *names]
    if dest is None:
        if ohms_by_pin is not None or far is not None or floor:
            raise ValueError("Alternate models require a separate results directory")
        dest = OUT if routed else DEST
    write(dest/f'{dt*1000:g}ps-{i}.csv', fields, results)
    stats = np.array([row[-len(names)-11:-len(names)] for row in results])
    print(i, len(results), stats.max(axis=0).round(5), flush=True)


if __name__ == '__main__':
    from concurrent.futures import ProcessPoolExecutor
    import sys
    routed = '--routed' in sys.argv
    (OUT if routed else DEST).mkdir(exist_ok=True, parents=True)
    dt, sections = (.00125, 8) if '--fine' in sys.argv else (.0025, 4)
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(sweep, ((Path(sys.argv[1]), i, dt, sections, routed) for i in range(8))))
