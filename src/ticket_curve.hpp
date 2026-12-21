#pragma once

#include "reserve.hpp"
#include <algorithm>

namespace freeze_budget::detail {

// At one age, let a be the base, d the proposal minus a, and k the level.
// The excess numerator for outcome y is
//   k^2 ||d||^2 + 2 k levels (a.d - grid d[y]).
// For k >= 0 the worst label minimizes d[y]. Writing m = min(d), its
// linear coefficient is 2 levels sum_c a[c] (d[c]-m) since sum(a)=grid.
// Distinct ages have distinct targets, so all four maxima are attainable
// simultaneously. Store the reduction from that maximum in factored form.
struct Curve {
    std::int64_t quadratic = 0;
    Amount linear = 0;
    Forecast difference{};

    bool prepare(Input base, Input target) noexcept {
        if (base.size() != ages * classes || target.size() != ages * classes)
            return false;
        // The squared norm and weighted sum below are each bounded by
        // 2 * ages * classes * grid^2 < 2^52. Multiplication by levels
        // uses Amount. Even nine full half-Brier charges fit below 2^82.
        std::int64_t weighted = 0;
        for (int h = 0; h < ages; ++h) {
            std::int64_t sum_a = 0, sum_b = 0, lowest = grid;
            for (int c = 0; c < classes; ++c) {
                const int at = h * classes + c;
                const auto a = base[at], b = target[at];
                if (a < 0 || a > grid || b < 0 || b > grid)
                    return false;
                sum_a += a;
                sum_b += b;
                const auto d = b - a;
                quadratic += d * d;
                lowest = std::min(lowest, d);
                difference[at] = d;
            }
            if (sum_a != grid || sum_b != grid)
                return false;
            for (int c = 0; c < classes; ++c) {
                const int at = h * classes + c;
                difference[at] -= lowest;
                weighted += base[at] * difference[at];
            }
        }
        linear = Amount{2} * levels * weighted;
        return true;
    }

    Amount worst(Amount k) const noexcept {
        return k * (linear + k * quadratic);
    }
};

} // namespace freeze_budget::detail
