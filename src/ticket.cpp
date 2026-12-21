#include "ticket.hpp"
#include "ticket_curve.hpp"
#include <algorithm>

namespace freeze_budget {
namespace {

constexpr int gap = TicketState::gap;
constexpr int capacity = TicketState::predecessors;
constexpr Amount ppm = scale / 1000000;
constexpr Amount limit = (capacity + 1) * 99 * ppm;
static_assert(ages == 4 && classes == 3 && gap == 5 && capacity == 8);

// At i >= 5, start j=i-5 has targets j,...,i-2. Only the last one
// arrives now. The other three were validated on preceding advances.
Amount realized(const TicketState::Entry& row, const std::array<int, ages - 1>& recent,
                int last) noexcept {
    std::int64_t reduction = row.reduction[(ages - 1) * classes + last];
    for (int h = 0; h < ages - 1; ++h)
        reduction += row.reduction[h * classes + recent[h]];
    // Each reduction is at most 2 * grid * levels before restoring the factor.
    return row.worst - 2 * denominator * reduction;
}

Result reject(Status status) noexcept {
    return {status, std::nullopt};
}

} // namespace

Result Ticket::advance(std::int64_t start, Input base, Input proposal,
                       std::optional<Label> label) noexcept {
    if (floor_ppm_ < 0 || floor_ppm_ > 99)
        return reject(Status::invalid_config);
    if (start != state_.next)
        return reject(Status::out_of_order);
    if (start >= max_starts)
        return reject(Status::exhausted);
    if (start >= 2 && !label)
        return reject(Status::missing_label);
    if (label && (start < 2 || label->slot != start - 2))
        return reject(Status::unexpected_label);
    if (label && (label->value < 0 || label->value >= classes))
        return reject(Status::invalid_class);

    detail::Curve curve{};
    if (!curve.prepare(base, proposal))
        return reject(Status::invalid_forecast);

    const Amount floor = ppm * floor_ppm_;
    const int slot = static_cast<int>(start % gap);
    TicketState::Values best{};
    if (start >= gap) {
        // Write F(j,c) for the best sum of (realized - floor) using at
        // most c spaced starts through j, zero for j < 0 or c = 0.
        // The previous snapshot contains F(j-1,c). The slot to be reused
        // still holds j's own charges and F(j-gap,c), saved when j was
        // admitted. Taking j excludes exactly the intervening four starts.
        const auto& oldest = state_.ring[slot];
        const auto& previous = state_.ring[(slot + gap - 1) % gap].best;
        const Amount debit = realized(oldest, state_.recent, label->value) - floor;
        for (int c = 1; c <= capacity; ++c) {
            const Amount prefix = c == 1 ? 0 : oldest.best[c - 2];
            best[c - 1] = std::max(previous[c - 1], prefix + debit);
        }
    }

    // Every newly possible schedule ends at i. All its earlier starts
    // are completed, and none share a label with i. Padding unused slots
    // by floor converts every cardinality's bound to the same limit.
    // Older schedules remain valid by induction. In particular each
    // padded predecessor sum is <= limit-floor, so level zero is feasible.
    const Amount settled = capacity * floor + best.back();
    const Amount available = limit - settled;
    if (available < 0)
        return reject(Status::invariant_failure);

    // Both coefficients are nonnegative. If full movement fails, maintain
    // a feasible lo and an infeasible hi until they are adjacent.
    int lo = levels;
    if (curve.worst(levels) > available) {
        lo = 0;
        int hi = levels;
        while (hi - lo > 1) {
            const int mid = (lo + hi) / 2;
            if (curve.worst(mid) <= available)
                lo = mid;
            else
                hi = mid;
        }
    }
    const Amount own = curve.worst(lo);
    if (own > available || (lo < levels && curve.worst(lo + 1) <= available))
        return reject(Status::invariant_failure);

    // All fallible work is complete. Commit one ring entry, the label
    // history and diagnostics together. No caller-owned storage is retained.
    auto& row = state_.ring[slot];
    row.best = best;
    row.worst = own;
    for (int at = 0; at < ages * classes; ++at)
        row.reduction[at] = curve.difference[at] * lo;
    if (label) {
        for (int h = 0; h < ages - 2; ++h)
            state_.recent[h] = state_.recent[h + 1];
        state_.recent.back() = label->value;
    }
    state_.next = start + 1;
    state_.settled = settled;
    state_.reserved = settled + own;
    return {Status::ok, Decision{lo, settled, state_.reserved, limit}};
}

} // namespace freeze_budget

extern "C" int ticket(const std::int64_t* base, const std::int64_t* target,
                      const std::int32_t* truth, int n, int floor_ppm, std::int32_t* steps,
                      double* health) noexcept {
    using namespace freeze_budget;
    if (!base || !target || !truth || !steps || !health || n < 1 || n > max_starts ||
        floor_ppm < 0 || floor_ppm > 99)
        return static_cast<int>(Status::invalid_config);
    Ticket account(floor_ppm);
    constexpr int width = ages * classes;
    for (int i = 0; i < n; ++i) {
        std::optional<Label> label;
        if (i >= 2)
            label = Label{i - 2, truth[i - 2]};
        const auto result =
            account.advance(i, {base + width * i, width}, {target + width * i, width}, label);
        if (!result.decision)
            return static_cast<int>(result.status);
        steps[i] = result.decision->level;
        health[2 * i] = loss(result.decision->settled);
        health[2 * i + 1] = loss(result.decision->reserved);
    }
    return 0;
}
