#include "reserve.hpp"
#include <algorithm>

namespace freeze_budget {
namespace {

Amount worst(const Charges& row) noexcept {
    return std::max({row[0], row[1], row[2]});
}

// The class-specific change in squared distance is a common quadratic
// plus a class-specific linear term. All decisions use integers.
struct Curve {
    Amount quadratic = 0;
    Charges slope{};
};

using Curves = std::array<Curve, ages>;

bool prepare(Input base, Input proposal, Curves& curves) noexcept {
    if (base.size() != ages * classes || proposal.size() != ages * classes)
        return false;
    for (int j = 0; j < ages; ++j) {
        auto& curve = curves[j];
        Amount sum_a = 0, sum_b = 0, linear = 0;
        for (int c = 0; c < classes; ++c) {
            const int at = classes * j + c;
            const Amount a = base[at], b = proposal[at];
            if (a < 0 || a > grid || b < 0 || b > grid)
                return false;
            sum_a += a;
            sum_b += b;
            const Amount diff = b - a;
            linear += 2 * a * levels * diff;
            curve.quadratic += diff * diff;
            curve.slope[c] = -2 * denominator * diff;
        }
        if (sum_a != grid || sum_b != grid)
            return false;
        for (auto& coefficient : curve.slope)
            coefficient += linear;
    }
    return true;
}

Amount liability(const Ledger& book, const Curves& curves, Amount level, Mode mode) noexcept {
    const bool shared = mode == Mode::shared;
    Amount total = book.settled + (shared ? worst(book.pending[0]) : book.loose[0]);
    for (int j = 0; j < ages; ++j) {
        const auto& curve = curves[j];
        total += curve.quadratic * level * level;
        if (shared) {
            Charges trial{};
            for (int c = 0; c < classes; ++c)
                trial[c] = book.pending[j + 1][c] + level * curve.slope[c];
            total += worst(trial);
        } else {
            total += book.loose[j + 1] + level * worst(curve.slope);
        }
    }
    return total;
}

Result reject(Status status) noexcept {
    return {status, std::nullopt};
}

} // namespace

Result Reserve::advance(std::int64_t start, Input base, Input proposal,
                        std::optional<Label> label) noexcept {
    if (ppm_ < 0 || ppm_ > 1000000 || (mode_ != Mode::shared && mode_ != Mode::separate))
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

    Curves curves{};
    if (!prepare(base, proposal, curves))
        return reject(Status::invalid_forecast);

    // Build the entire transition in scratch space. Each advance moves the
    // window by one target. The oldest entry settles before making room.
    Ledger next{};
    next.next = start + 1;
    next.settled = state_.settled;
    if (label)
        next.settled += state_.pending[0][label->value];
    for (int j = 0; j < ages; ++j) {
        next.pending[j] = state_.pending[j + 1];
        next.loose[j] = state_.loose[j + 1];
    }
    const Amount limit = (scale / 1000000) * ppm_ * next.next;
    const auto upper = [&](int level) { return liability(next, curves, level, mode_); };
    if (upper(0) > limit)
        return reject(Status::invariant_failure);

    int lo = 0, hi = levels;
    while (lo < hi) {
        const int mid = (lo + hi + 1) / 2;
        if (upper(mid) <= limit)
            lo = mid;
        else
            hi = mid - 1;
    }
    next.reserved = upper(lo);
    if (next.reserved > limit || (lo < levels && upper(lo + 1) <= limit))
        return reject(Status::invariant_failure);

    for (int j = 0; j < ages; ++j) {
        const auto& curve = curves[j];
        const Amount q = curve.quadratic * lo * lo;
        if (mode_ == Mode::separate)
            next.loose[j + 1] += q + lo * worst(curve.slope);
        for (int c = 0; c < classes; ++c)
            next.pending[j + 1][c] += q + lo * curve.slope[c];
    }
    state_ = next;
    return {Status::ok, Decision{lo, next.settled, next.reserved, limit}};
}

} // namespace freeze_budget

extern "C" int reserve(const std::int64_t* base, const std::int64_t* target,
                       const std::int32_t* truth, int n, int ppm, int shared, std::int32_t* steps,
                       double* health) noexcept {
    using namespace freeze_budget;
    if (!base || !target || !truth || !steps || !health || n < 1 || n > max_starts || ppm < 0 ||
        ppm > 1000000 || (shared != 0 && shared != 1))
        return 1;
    Reserve account(ppm, shared ? Mode::shared : Mode::separate);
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
