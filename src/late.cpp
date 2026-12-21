#include "late.hpp"
#include "ticket_curve.hpp"
#include <algorithm>

namespace freeze_budget {
namespace {

constexpr int gap = LateTicketState::gap;
constexpr int history = LateTicketState::history;
constexpr int capacity = LateTicketState::predecessors;
constexpr Amount ppm = scale / 1000000;
constexpr Amount limit = (capacity + 1) * 99 * ppm;
static_assert(ages == 4 && classes == 3 && gap == 5 && capacity == 8);
static_assert(LateTicketState::max_delay < gap);

bool valid(int floor_ppm, int delay) noexcept {
    return floor_ppm >= 0 && floor_ppm <= 99 && delay >= 0 &&
           delay <= LateTicketState::max_delay;
}

Result reject(Status status) noexcept {
    return {status, std::nullopt};
}

// Reports cover slots j through j+3. A predecessor t=j+offset has reports
// for its first 4-offset targets. A missing class and a future class both
// leave the full worst loss in force. A reported class y reduces its age's
// charge by 2*denominator*level*(delta[y]-min(delta)). The sum before the
// factor is at most 2*grid*levels*ages, safely within signed 64 bits.
Amount charge(const LateTicketState::Entry& row, const std::array<int, ages>& reports,
              int offset) noexcept {
    std::int64_t reduction = 0;
    for (int h = 0; h + offset < ages; ++h) {
        const int y = reports[h + offset];
        if (y >= 0)
            reduction += row.reduction[h * classes + y];
    }
    return row.worst - 2 * denominator * reduction;
}

} // namespace

Result LateTicket::advance(std::int64_t start, Input base, Input proposal,
                           std::optional<Label> label) noexcept {
    if (!valid(floor_ppm_, delay_))
        return reject(Status::invalid_config);
    if (start != state_.next)
        return reject(Status::out_of_order);
    if (start >= max_starts)
        return reject(Status::exhausted);
    const int i = static_cast<int>(start);
    const int due = i - 2 - delay_;
    if (due >= 0 && !label)
        return reject(Status::missing_label);
    if (label && (due < 0 || label->slot != due))
        return reject(Status::unexpected_label);
    if (label && (label->value < -1 || label->value >= classes))
        return reject(Status::invalid_class);

    detail::Curve curve{};
    if (!curve.prepare(base, proposal))
        return reject(Status::invalid_forecast);

    // Stage the report and the new DP row locally. No write to the account
    // occurs until level maximality and all invariants have been checked.
    auto reports = state_.reports;
    if (label) {
        for (int h = 1; h < ages; ++h)
            reports[h - 1] = reports[h];
        reports.back() = label->value;
    }

    const int j = i - gap - delay_; // Last finalized start, possibly negative.
    const Amount floor = ppm * floor_ppm_;
    using Values = LateTicketState::Values;
    const Values empty{};
    const auto prefix = [&](int end) -> const Values& {
        if (end < 0)
            return empty;
        return state_.finalized[end % gap];
    };
    // F(j,c) maximizes the sum of finalized charges minus floor per start
    // for at most c legal starts through j. Finalization includes permanent
    // erasures. All labels still absent from such a row stay worst forever.
    Values best{};
    if (j >= 0) {
        const auto& omit = prefix(j - 1);
        const auto& before = prefix(j - gap);
        const Amount debit = charge(state_.issued[j % history], reports, 0) - floor;
        for (int c = 1; c <= capacity; ++c)
            best[c] = std::max(omit[c], before[c - 1] + debit);
    }

    // Among the compatible predecessors j+1,...,i-5 there are at most
    // delay_ pending rows. Any two conflict. Taking t leaves only finalized
    // predecessors through t-5, in the retained DP ring. Within a legal set,
    // target slots are disjoint, so all individual worst completions coexist.
    Amount adjusted = best.back();
    for (int t = std::max(0, j + 1); t <= i - gap; ++t) {
        const Amount debit = charge(state_.issued[t % history], reports, t - j) - floor;
        adjusted = std::max(adjusted, prefix(t - gap)[capacity - 1] + debit);
    }

    // Every new schedule ends at i. Eight vacant slots cost eight floors.
    // Replacing worst labels by known outcomes can only shrink older maxima,
    // so the previous padded bound always leaves level zero feasible.
    const Amount settled = capacity * floor + adjusted;
    const Amount available = limit - settled;
    if (available < 0)
        return reject(Status::invariant_failure);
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

    // The oldest entry still needed was i-5-delay, never earlier than i-9.
    // The prefix ending at j-5 was consumed above. Both slots can now rotate.
    if (j >= 0)
        state_.finalized[j % gap] = best;
    auto& row = state_.issued[i % history];
    row.worst = own;
    for (int at = 0; at < ages * classes; ++at)
        row.reduction[at] = curve.difference[at] * lo;
    state_.reports = reports;
    state_.next = start + 1;
    state_.settled = settled;
    state_.reserved = settled + own;
    return {Status::ok, Decision{lo, settled, state_.reserved, limit}};
}

} // namespace freeze_budget

extern "C" int late_ticket(const std::int64_t* base, const std::int64_t* target,
                           const std::int32_t* truth, int n, int floor_ppm, int delay,
                           std::int32_t* steps, double* health) noexcept {
    using namespace freeze_budget;
    if (!base || !target || !truth || !steps || !health || n < 1 || n > max_starts ||
        !valid(floor_ppm, delay))
        return static_cast<int>(Status::invalid_config);
    LateTicket account(floor_ppm, delay);
    constexpr int width = ages * classes;
    for (int i = 0; i < n; ++i) {
        const int due = i - 2 - delay;
        std::optional<Label> label;
        if (due >= 0)
            label = Label{due, truth[due]};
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
