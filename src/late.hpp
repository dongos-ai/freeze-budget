#pragma once

#include "reserve.hpp"

namespace freeze_budget {

struct LateTicketState {
    static constexpr int gap = ages + 1;
    static constexpr int max_delay = ages;
    static constexpr int history = gap + max_delay;
    static constexpr int predecessors = 8;
    using Values = std::array<Amount, predecessors + 1>;

    struct Entry {
        Amount worst = 0;
        Forecast reduction{};

        bool operator==(const Entry&) const = default;
    };

    std::int64_t next = 0;
    Amount settled = 0;
    Amount reserved = 0;
    // Four most recent label reports, oldest first. -1 also pads the left
    // edge before four reports have been made.
    std::array<int, ages> reports{-1, -1, -1, -1};
    std::array<Entry, history> issued{};
    // finalized[j % gap][c] is the optimum adjusted charge through start j
    // at capacity c, retained for the last five finalized prefix endpoints.
    std::array<Values, gap> finalized{};

    bool operator==(const LateTicketState&) const = default;
};

// A single serialized session. Advance every potential start, beginning at
// zero. The reserve is in [0,99] ppm and the extra delay in [0,4] slots.
// Invalid configuration is reported on advance. Amounts are in 1/scale units.
class LateTicket {
  public:
    explicit LateTicket(int floor_ppm = 49, int delay = 1) noexcept
        : floor_ppm_(floor_ppm), delay_(delay) {}

    [[nodiscard]] const LateTicketState& state() const noexcept {
        return state_;
    }

    // Omit the label until start-2-delay >= 0. Then report exactly that
    // slot, either its immutable class or -1 to leave it unknown forever.
    // An absent report is an error. Retry the same start without publishing.
    // Every failure preserves the whole state. No input storage is retained.
    // Decision.settled includes the worst remaining uncertainty on earlier
    // compatible starts. Decision.reserved adds this start's worst charge.
    [[nodiscard]] Result advance(std::int64_t start, Input base, Input proposal,
                                 std::optional<Label> label = std::nullopt) noexcept;

  private:
    int floor_ppm_;
    int delay_;
    LateTicketState state_{};
};

} // namespace freeze_budget

// n contiguous four-age, three-class rows per forecast. Only truth slots
// 0 through n-3-delay are read. Provide nonnull, aligned storage and disjoint
// outputs of n levels and 2*n interleaved settled/reserved losses. On error
// only the preceding successful rows have been written.
extern "C" int late_ticket(const std::int64_t* base, const std::int64_t* target,
                           const std::int32_t* truth, int n, int floor_ppm, int delay,
                           std::int32_t* steps, double* health) noexcept;
