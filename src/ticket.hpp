#pragma once

#include "reserve.hpp"

namespace freeze_budget {

// After allocating start i, ring[i % gap] holds the forecast charges for i
// and the optimal predecessor values over starts through i-gap. Amounts
// have the same units (1/scale of a mean half-Brier) as Reserve.
struct TicketState {
    static constexpr int gap = ages + 1;
    static constexpr int predecessors = 8;
    using Values = std::array<Amount, predecessors>;

    struct Entry {
        // best[c-1] maximizes the sum of realized excess minus the floor
        // over at most c mutually compatible predecessors. The empty choice
        // is always allowed. The capacity-zero value is implicitly zero.
        Values best{};
        // For realized classes y[h], the exact charge is worst minus
        // 2 * denominator * sum_h reduction[classes * h + y[h]].
        Amount worst = 0;
        Forecast reduction{};

        bool operator==(const Entry&) const = default;
    };

    std::int64_t next = 0;
    Amount settled = 0;
    Amount reserved = 0;
    std::array<int, ages - 1> recent{}; // Oldest first, initially left-padded.
    std::array<Entry, gap> ring{};

    bool operator==(const TicketState&) const = default;
};

// One caller-serialized session. For 1 <= k <= 9 starts separated by at
// least five slots, the total excess over the integer-grid base is at most
// (9*99 - (9-k)*floor_ppm) / 1,000,000. A floor of 99 forces each start
// individually below or at 99 ppm. Invalid configurations fail on advance.
class Ticket {
  public:
    explicit Ticket(int floor_ppm = 49) noexcept : floor_ppm_(floor_ppm) {}

    [[nodiscard]] const TicketState& state() const noexcept {
        return state_;
    }

    // Start at zero. Omit the label at 0 and 1, then supply start-2 exactly.
    // On success settled is the maximum compatible predecessor charge with
    // vacant slots priced at the floor. Reserved adds the new start's worst
    // charge. Every error leaves the entire state available for a retry.
    [[nodiscard]] Result advance(std::int64_t start, Input base, Input proposal,
                                 std::optional<Label> label = std::nullopt) noexcept;

  private:
    int floor_ppm_;
    TicketState state_{};
};

} // namespace freeze_budget

// n rows of four three-class forecasts. Only labels 0 through n-3 are
// consumed. Each successful row writes its level and the pair of losses
// (settled, reserved) to health. Earlier writes survive a later error.
extern "C" int ticket(const std::int64_t* base, const std::int64_t* target,
                      const std::int32_t* truth, int n, int floor_ppm, std::int32_t* steps,
                      double* health) noexcept;
