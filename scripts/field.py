"""Quasi-static uniform cross sections. Dimensions mm, delays ps, capacitances pF."""
from functools import lru_cache
from math import ceil, sqrt


@lru_cache(None)
def line(width, gap, odd, height=.0994, copper=.035, er=4.1, mask=.010, mesh=.005):
    """Solve one half of a symmetric pair at 1 V, with vacuum as the reference.

    Each rectangular cell contributes half its x and y conductance to each
    bordering edge. Dirichlet plane, strip, and odd-mode centre. Remaining
    boundaries are insulating. A large gap approximates an isolated strip.
    """
    import numpy as np
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve

    def axis(*breaks):
        # Geometrically expanding air box outside the fine conductor mesh.
        inner = np.concatenate([np.linspace(a, b, ceil((b-a)/mesh), endpoint=False)
                                for a, b in zip((0., *breaks), breaks)])
        return np.r_[inner, breaks[-1], breaks[-1]+np.cumsum(mesh*1.15**np.arange(36))]

    x = axis(gap/2, gap/2+width)
    y = axis(height, height+copper, height+copper+mask)
    xx, yy = np.meshgrid(x, y)
    strip = (yy >= height) & (yy <= height+copper) & (xx >= gap/2) & (xx <= gap/2+width)
    free = ~(strip | (yy == 0) | (odd & (xx == 0)))
    ids = np.arange(xx.size).reshape(xx.shape)
    dx, dy = np.diff(x)[None, :], np.diff(y)[:, None]
    a = ids[:-1, :-1].ravel()
    b, c, d = a+1, a+x.size, a+x.size+1
    src, dst = np.r_[a, c, a, b], np.r_[b, d, c, d]

    def capacitance(epsilon):
        hor = (.5*epsilon*dy/dx).ravel()
        vert = (.5*epsilon*dx/dy).ravel()
        w = np.r_[hor, hor, vert, vert]
        matrix = coo_matrix((np.r_[w, w, -w, -w],
                             (np.r_[src, dst, src, dst], np.r_[src, dst, dst, src])),
                            shape=(xx.size, xx.size)).tocsr()
        v = strip.ravel().astype(float)
        unknown = free.ravel()
        v[unknown] = spsolve(matrix[unknown][:, unknown], -(matrix @ v)[unknown])
        return .0088541878128 * (v @ (matrix @ v))

    # Approximate planar mask fill up to 10 um over copper. No loss or roughness.
    eps = np.where(y[:-1] < height, er,
                   np.where(y[:-1] < height+copper+mask, 3.4, 1.))[:, None]
    vacuum, loaded = capacitance(1.), capacitance(eps)
    delay = sqrt(loaded/vacuum) / .299792458
    return delay / loaded, delay, loaded


def usb_cases(mesh=.005):
    """Uniform pair with common etch offset at fixed centre pitch."""
    from itertools import product
    for delta, h, er in [(0., .0994, 4.1), *product((-.01, .01), (.0944, .1044), (3.9, 4.3))]:
        impedance, delay, _ = line(.17+delta, .33-delta, True, h, er=er, mesh=mesh)
        yield .17+delta, h, er, 2*impedance, delay


if __name__ == "__main__":
    for case in usb_cases():
        print("USB", *case)
    for gap in (.1, .3, 1.):
        for odd in (True, False):
            print("clock", gap, odd, line(.1, gap, odd))
