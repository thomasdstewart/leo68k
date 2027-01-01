// Staggered leapfrog RLC integration for clock_mesh.py. Voltages are at
// whole steps and currents at half steps. Units are ns, nH, pF, ohm and A.
#include <algorithm>
#include <cmath>
#include <vector>

struct Branch {
    int from, to;
    double decay, gain, current;
};

extern "C" void advance(int nodes, int edges, int dies, int steps, double dt, double v0,
                        const double *caps, const double *lines, const double *iv,
                        const double *weights, double *out, double *peak, int columns) {
    std::vector<double> v(nodes, v0), current(nodes), gain(nodes);
    std::vector<Branch> branches;
    for (int i = 0; i < nodes; ++i)
        gain[i] = dt * 1000 / caps[i];
    for (int i = 0; i < edges; ++i, lines += 4) {
        // Trapezoidal treatment of series loss, including pure resistors.
        double b = dt / (lines[3] + dt * lines[2] / 2);
        branches.push_back({int(lines[0]), int(lines[1]), 1 - lines[2]*b, b, 0});
    }
    auto source = [&](double voltage, double up, double down) {
        // Python resamples the vendor curves onto a 1 mV grid, -2 to 6 V.
        // Propagate unstable integration to the caller instead of indexing with NaN.
        if (!std::isfinite(voltage)) return voltage;
        double f = std::clamp((voltage + 2)*1000, 0., 7999.);
        int k = int(f);
        f -= k;
        auto curve = [&](int col) {
            auto i = columns*k + col;
            return (1-f)*iv[i] + f*iv[i+columns];
        };
        // The CDCV304 supplies separate ground and power clamp tables.
        return up*curve(0) + down*curve(1) + (columns == 3 ? curve(2) : 0.);
    };
    for (int step = 0; step < steps; ++step) {
        std::fill(current.begin(), current.end(), 0.);
        for (int i = 0; i < edges; ++i) {
            auto &b = branches[i];
            b.current = b.decay*b.current + b.gain*(v[b.from] - v[b.to]);
            current[b.from] -= b.current;
            current[b.to] += b.current;
            peak[i] = std::max(peak[i], std::abs(b.current));
        }
        for (int i = 0; i < dies; ++i, weights += 2) {
            double estimate = current[i] + source(v[i], weights[0], weights[1]);
            current[i] += source(v[i] + .5*gain[i]*estimate, weights[0], weights[1]);
        }
        for (int i = 0; i < nodes; ++i)
            *out++ = v[i] += gain[i]*current[i];
    }
}
